"""Verify V7 package identity and back up SQLite without stopping its writers."""

import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from time import monotonic

TEXT = {".py", ".html", ".js", ".mjs", ".css", ".webmanifest"}
RUNTIME = ("alodbebtc", "etre")


def digest(data, path):
    if Path(path).suffix in TEXT:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def enumerate_runtime(root):
    for component in RUNTIME:
        for path in (root / component).rglob("*"):
            relative = path.relative_to(root)
            if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
                raise ValueError(f"Release contains a link: {relative}")
            if "__pycache__" not in relative.parts and path.is_file():
                yield relative.as_posix(), digest(path.read_bytes(), path)


def verify_tree(release, manifest, which):
    index = json.loads(manifest.read_text(encoding="utf-8"))
    actual = dict(enumerate_runtime(release))
    if which == "base" and actual in (index.get("previous_v7"), index.get("previous_navy")):
        return
    reference = index[which]
    differing = sorted(name for name in actual.keys() | reference.keys()
                       if actual.get(name) != reference.get(name))
    if differing:
        raise ValueError(f"Release differs from verified {which}: {', '.join(differing[:15])}")


def write_package_sums(archive):
    sums = [f"{hashlib.sha256(archive.read(name)).hexdigest()}  {name.removeprefix('ALODBEBTC/')}"
            for name in sorted(archive.namelist())]
    archive.writestr("ALODBEBTC/SHA256SUMS.txt", "\n".join(sums) + "\n")


def backup(source, destination):
    if not source.is_file() or destination.exists():
        raise ValueError("Source ledger must exist and backup destination must be new")
    fd, temporary = tempfile.mkstemp(dir=destination.parent)
    os.close(fd)
    try:
        deadline = monotonic() + 120

        def check_deadline(_status, _remaining, _total):
            if monotonic() > deadline:
                raise TimeoutError("SQLite online backup exceeded its deadline")

        with (closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as current,
              closing(sqlite3.connect(temporary)) as target):
            current.execute("PRAGMA query_only=ON")
            current.backup(target, pages=128, sleep=.05, progress=check_deadline)
            target.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("SQLite backup integrity check failed")
        with Path(temporary).open("rb+") as stream:
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    tree = modes.add_parser("tree")
    tree.add_argument("release", type=Path)
    tree.add_argument("manifest", type=Path)
    tree.add_argument("which", choices=("base", "v7"))
    copy = modes.add_parser("backup")
    copy.add_argument("source", type=Path)
    copy.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "tree":
            verify_tree(args.release, args.manifest, args.which)
        else:
            backup(args.source, args.destination)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
