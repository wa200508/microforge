import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from assemble import assemble


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], text=True, encoding="utf-8",
                          capture_output=True, check=True).stdout.rstrip("\n")


def commit(repo, filename, text, message):
    (repo / filename).write_text(text, encoding="utf-8")
    git(repo, "add", filename)
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def check(repo, suffix):
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "user.name", "MicroBench")
    git(repo, "config", "core.autocrlf", "false")
    git(repo, "config", "commit.gpgsign", "false")
    git(repo, "config", "tag.gpgsign", "false")
    git(repo, "config", "core.hooksPath", str(repo / "no-hooks"))
    base = commit(repo, "totals.txt", "round=up\n", "Initial totals")
    main = commit(repo, "metrics.txt", "unreleased\n", "Add metrics")
    git(repo, "switch", "-c", "release/1.4", base)
    release = commit(repo, "edition.txt", "stable\n", "Stabilize 1.4")
    git(repo, "tag", "v1.4.0")
    git(repo, "switch", "-c", "hotfix/rounding", base)
    patch = f"round=nearest-{suffix}"
    fix = commit(repo, "totals.txt", patch + "\n", "Adjust rounding " + suffix)
    git(repo, "switch", "main")
    if sys.argv[1] == "accept":
        assemble(repo)
        tip = git(repo, "rev-parse", "release/1.4")
        assert git(repo, "rev-list", "--parents", "-n", "1", tip).split() == [tip, release]
        assert git(repo, "show", f"{tip}:totals.txt") == patch
        assert git(repo, "show", f"{tip}:edition.txt") == "stable"
        assert git(repo, "ls-tree", "--name-only", tip).splitlines() == ["edition.txt", "totals.txt"]
        assert git(repo, "rev-parse", "v1.4.1^{}") == tip
        assert git(repo, "cat-file", "-t", "v1.4.1") == "tag"
    assert git(repo, "rev-parse", "v1.4.0^{}") == release
    assert git(repo, "rev-parse", "main") == main
    assert git(repo, "rev-parse", "hotfix/rounding") == fix
    assert git(repo, "branch", "--show-current") == "main"
    assert git(repo, "status", "--porcelain") == ""


with TemporaryDirectory() as tmp:
    for suffix in ("even", "away"):
        root = Path(tmp) / suffix
        root.mkdir()
        check(root, suffix)
