"""Export and safely unpack private, self-contained MicroBench inputs."""
import json
import os
import shutil
import stat
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .workspace import safe_path


def private_open(path):
    return os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0),
                             0o600), "wb")


MAX_EXPANDED_BYTES = 512_000_000


def json_bytes(value):
    return (json.dumps(value, indent=2) + "\n").encode()


@contextmanager
def create_bundle(path):
    with TemporaryFile() as temp:
        with ZipFile(temp, "w", compression=ZIP_DEFLATED) as archive:
            yield archive
        temp.seek(0)
        with private_open(path) as handle:
            try:
                shutil.copyfileobj(temp, handle)
            except BaseException:
                handle.close()
                path.unlink()
                raise


def write_case(archive, index, files):
    root = f"snapshots/{index:04d}"
    archive.writestr(root + "/", b"")
    for name, (data, mode) in files.items():
        member = ZipInfo(f"{root}/{name}")
        member.create_system = 3
        member.external_attr = (stat.S_IFREG | mode) << 16
        archive.writestr(member, data, compress_type=ZIP_DEFLATED)
    return root


def finish_bundle(archive, cases, report, support=None):
    spec = {"version": 1, "cases": cases}
    if support:
        spec["support_files"] = list(support)
        for name, data in support.items():
            member = ZipInfo(name)
            member.create_system = 3
            member.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(member, data, compress_type=ZIP_DEFLATED)
    manifest = json_bytes(spec)
    replay_report = report | {
        "original_manifest_sha256": report["manifest_sha256"],
        "manifest_sha256": sha256(manifest).hexdigest(),
    }
    archive.writestr("manifest.json", manifest)
    archive.writestr("report.private.json", json_bytes(replay_report))


def unpack_bundle(path, destination):
    """Preserve regular-file permissions and refuse traversal or overwrite."""
    with ZipFile(path) as archive:
        entries = archive.infolist()
        if sum(entry.file_size for entry in entries) > MAX_EXPANDED_BYTES:
            raise ValueError("Expanded bundle exceeds size limit")
        paths = set()
        for entry in entries:
            name = safe_path(entry.filename.rstrip("/") if entry.is_dir() else entry.filename)
            mode = entry.external_attr >> 16
            if name.casefold() in paths or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR):
                raise ValueError(f"Invalid or duplicate bundle member: {name}")
            paths.add(name.casefold())
        destination.mkdir()
        for entry in entries:
            output = destination / entry.filename
            if entry.is_dir():
                output.mkdir(parents=True, exist_ok=True)
            else:
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, output.open("xb") as handle:
                    shutil.copyfileobj(source, handle)
                if os.name == "posix":
                    output.chmod((entry.external_attr >> 16) & 0o777)
