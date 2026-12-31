"""Default isolated command environment and separately mounted final judges."""
import hashlib
import subprocess
from microforge.workspace import staged

PYTHON = "/usr/bin/python3"


def sandbox(work):
    return ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--ro-bind", "/bin", "/bin", "--ro-bind-try", "/lib", "/lib",
            "--ro-bind-try", "/lib64", "/lib64", "--dir", "/etc", "--ro-bind-try", "/etc/ld.so.cache", "/etc/ld.so.cache",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--dir", "/home",
            "--setenv", "HOME", "/home", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LC_ALL", "C.UTF-8",
            "--bind", str(work), "/work", "--chdir", "/work"]


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def judge(candidate, root, case, support, *, sandbox_factory=None):
    if sandbox_factory is None:
        sandbox_factory = sandbox
    results = {}
    for phase in ("verify", "accept", "regression"):
        argv = case.get(phase, [])
        if not argv:
            results[phase] = None
            continue
        command = []
        for arg in argv:
            if arg == "{python}":
                arg = PYTHON
            elif arg.startswith("{support}/"):
                name = "support/" + arg.removeprefix("{support}/")
                if name not in support:
                    raise ValueError(f"Undeclared support file: {name}")
                arg = "/judge/" + name.removeprefix("support/")
            command.append(arg)
        with staged(candidate) as work:
            mounts = ["--ro-bind", str(root / "support"), "/judge"] if support else []
            finished = subprocess.run(sandbox_factory(work) + mounts + ["--", "/usr/bin/timeout", "--kill-after=2", "60", *command],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=70)
        results[phase] = "passed" if finished.returncode == 0 else "timeout" if finished.returncode == 124 else "failed"
    return results
