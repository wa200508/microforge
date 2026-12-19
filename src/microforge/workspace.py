"""Read-only snapshots, exact anchored edits and isolated verification."""
import difflib
import json
import os
import re
import signal
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

EXCLUDED = {".git", ".venv", "node_modules", "__pycache__", ".env", ".hg", ".svn"}
WORD = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
PYTHON_FRAME = re.compile(r'^\s*File "([^"]+)", line (\d+), in ([^\r\n]+)$', re.MULTILINE)
FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)


def safe_path(name):
    if (not isinstance(name, str) or not name or "\\" in name or ":" in name
            or any(ord(c) < 32 or c in '<>"|?*' for c in name)
            or any(part.casefold() in EXCLUDED or part.casefold().startswith(".env.") or part in ("", ".", "..")
                   or part.endswith((".", " ")) or PureWindowsPath(part).is_reserved()
                   for part in name.split("/"))):
        raise ValueError(f"Unsupported repository path {name!r}")
    return name


def snapshot(root, limit=32_000_000, max_files=10_000):
    if not root.is_dir():
        raise ValueError(f"Repository directory does not exist: {root}")
    result = {}
    size = 0
    for current, dirs, files in os.walk(root):
        base = Path(current)
        dirs[:] = sorted(d for d in dirs if d.casefold() not in EXCLUDED and not d.casefold().startswith(".env.")
                        and not (base / d).is_symlink())
        for name in sorted(files):
            file = base / name
            if name.casefold() in EXCLUDED or name.casefold().startswith(".env.") or file.is_symlink() or not file.is_file():
                continue
            path = safe_path(file.relative_to(root).as_posix())
            with file.open("rb") as handle:
                data = handle.read(limit - size + 1)
            size += len(data)
            if size > limit or len(result) >= max_files:
                raise ValueError("Repository exceeds snapshot budget")
            result[path] = (data, file.stat().st_mode & 0o777)
    return result


def source_context(files, task, budget, ranked, *, complete=None):
    hints = set(WORD.findall(task.lower()))
    candidates = []
    for name, (data, _) in files.items():
        if b"\x00" in data:
            continue
        try:
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        score = 0
        if ranked:
            score = 4 * len(hints.intersection(WORD.findall(name.lower())))
            score += len(hints.intersection(WORD.findall(content.lower())))
        candidates.append((-score, name, content))
    blocks = []
    remaining = budget
    for _, name, content in sorted(candidates):
        header = f"\n--- {name} ---\n"
        if remaining <= len(header):
            continue
        block = header + content[:remaining - len(header)]
        blocks.append(block)
        if complete is not None and len(block) == len(header) + len(content):
            complete.add(name)
        remaining -= len(block)
    return "".join(blocks)


def _json_candidates(reply):
    """Fenced blocks and balanced arrays/objects found inside a reply."""
    for match in FENCE.finditer(reply):
        yield match.group(1).strip()
    for opener, closer in (("[", "]"), ("{", "}")):
        start = reply.find(opener)
        while start != -1:
            depth = 0
            in_string = False
            escaped = False
            for index in range(start, len(reply)):
                char = reply[index]
                if escaped:
                    escaped = False
                elif in_string and char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = not in_string
                elif not in_string:
                    if char == opener:
                        depth += 1
                    elif char == closer:
                        depth -= 1
                        if depth == 0:
                            yield reply[start:index + 1]
                            break
            start = reply.find(opener, start + 1)


def parse_json(reply, permissive=False):
    reply = reply.strip()
    if reply.startswith("```") and reply.endswith("```"):
        stripped = reply.partition("\n")[2][:-3].strip()
        try:
            return json.loads(stripped)
        except (ValueError, TypeError):
            if not permissive:
                raise
    if permissive:
        for candidate in _json_candidates(reply):
            try:
                return json.loads(candidate)
            except (ValueError, TypeError):
                continue
    return json.loads(reply)


def parse_edits(reply, original, permissive=False):
    edits = parse_json(reply, permissive=permissive)
    if not isinstance(edits, list) or not edits or len(edits) > 64:
        raise ValueError("Return a JSON array of 1 to 64 edits")
    changed = {}
    folded = {name.casefold(): name for name in original}
    for edit in edits:
        if not isinstance(edit, dict) or edit.keys() != {"path", "old", "new"}:
            raise ValueError("Each edit requires path, old and new")
        path = safe_path(edit["path"])
        key = path.casefold()
        if key in folded and folded[key] != path:
            raise ValueError(f"Path case conflict: {path}")
        folded[key] = path
        old, new = edit["old"], edit["new"]
        if not isinstance(new, str) or "\x00" in new:
            raise ValueError("Replacement must be UTF-8 text")
        if path not in original and path not in changed:
            if old is not None:
                raise ValueError(f"File does not exist: {path}")
            changed[path] = (new.encode(), 0o644)
            continue
        data, mode = (changed if path in changed else original)[path]
        if not isinstance(old, str) or (not old and data) or b"\x00" in data:
            raise ValueError(f"Existing text file requires a nonempty old anchor: {path}")
        content = data.decode("utf-8")
        if content.count(old) != 1 or content.find(old) != content.rfind(old):
            raise ValueError(f"Expected exactly one occurrence of the old anchor in {path}")
        changed[path] = (content.replace(old, new, 1).encode(), mode)
    changed = {path: entry for path, entry in changed.items() if original.get(path) != entry}
    if not changed:
        raise ValueError("Candidate makes no changes")
    folded_paths = {path.casefold() for path in original.keys() | changed.keys()}
    for path in changed:
        parents = Path(path).parents
        if any(parent.as_posix().casefold() in folded_paths for parent in parents):
            raise ValueError(f"Parent is already a file: {path}")
        if any(name.startswith(path.casefold() + "/") for name in folded_paths):
            raise ValueError(f"Path is already a directory: {path}")
    return changed


def git_path(path):
    encoded = path.encode("utf-8")
    if all(33 <= byte <= 126 and byte not in (34, 92) for byte in encoded):
        return path
    return '"' + "".join(
        chr(byte) if 32 <= byte <= 126 and byte not in (34, 92) else f"\\{byte:03o}"
        for byte in encoded
    ) + '"'


def lf_lines(data):
    pieces = data.decode().split("\n")
    return [line + "\n" for line in pieces[:-1]] + ([pieces[-1]] if pieces[-1] else [])


def patch_for(original, changed):
    lines = []
    for path, (after, _) in sorted(changed.items()):
        before = original.get(path, (b"", 0))[0]
        left, right = git_path(f"a/{path}"), git_path(f"b/{path}")
        lines.append(f"diff --git {left} {right}\n")
        if path not in original:
            lines.append("new file mode 100644\n")
        for line in difflib.unified_diff(
            lf_lines(before), lf_lines(after),
            fromfile=left if path in original else "/dev/null", tofile=right,
        ):
            lines.append(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n")
    return "".join(lines)


@dataclass(frozen=True)
class Check:
    status: str
    output: str
    returncode: int | None = None
    truncated: bool = False


@contextmanager
def staged(files):
    with tempfile.TemporaryDirectory(prefix="microforge-") as tmp:
        root = Path(tmp)
        for name, (data, mode) in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(mode)
        yield root


def check_command(root, argv, timeout, *, output_bytes=4000):
    with tempfile.TemporaryFile() as log:
        try:
            process = subprocess.Popen(argv, cwd=root, stdout=log, stderr=subprocess.STDOUT,
                                       stdin=subprocess.DEVNULL, start_new_session=os.name == "posix")
        except OSError as exc:
            return Check("error", str(exc))
        with process:
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                else:
                    process.kill()
                return Check("timeout", "Verification timed out")
        truncated = log.tell() > output_bytes
        log.seek(max(0, log.tell() - output_bytes))
        output = log.read(output_bytes).decode("utf-8", errors="replace")
    for alias in sorted({str(root), str(root.resolve())}, key=len, reverse=True):
        if os.name == "nt":
            pattern = r"[/\\]".join(re.escape(part) for part in alias.replace("\\", "/").split("/"))
            output = re.sub(pattern, "<repo>", output, flags=re.IGNORECASE)
        else:
            output = output.replace(alias, "<repo>")
    return Check("passed" if process.returncode == 0 else "failed", output, process.returncode, truncated)


def verify(files, argv, timeout):
    if not argv:
        return Check("unchecked", "")
    with staged(files) as root:
        result = check_command(root, argv, timeout)
        return Check(result.status, result.output)
