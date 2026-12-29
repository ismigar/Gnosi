"""Daily macOS maintenance of generated Gnosi outputs. Read-only unless --apply."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import subprocess
import time

DAY = 86400
LOCK = "/private/tmp/gnosi-desktop-install.lock"


def plain(path: Path) -> bool:
    return path.is_absolute() and path.resolve() == path and path.stat().st_uid == os.getuid()


def directories(root: Path, pattern: str):
    if root.is_dir() and plain(root):
        for entry in root.iterdir():
            if re.fullmatch(pattern, entry.name) and entry.is_dir() and plain(entry):
                yield entry


def regular(path: Path) -> bool:
    return path.is_file() and plain(path)


def preview_outputs(sites: Path, now: float):
    """Never use receipt strings as deletion paths or mutate publication history."""
    for scope in directories(sites, "[a-f0-9]{64}"):
        database = scope / "operations.sqlite"
        if not regular(database):
            continue
        try:
            with contextlib.closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
                rows = {key: (site, expires) for key, site, expires in
                        db.execute("SELECT id,site_id,expires FROM previews")}
        except sqlite3.Error:
            continue
        for site in directories(scope, "[a-zA-Z0-9_-]{1,100}"):
            for root in directories(site / "previews", "[a-f0-9]{32}"):
                if not any((root / name).is_dir() for name in ("public", "work")):
                    continue
                # Interrupted workers may leave a local render without an SQL row.
                # Require the matching private service descriptor even for those.
                service = root / "service.json"
                if not regular(service) or service.stat().st_size > 2_000_000:
                    continue
                try:
                    config = json.loads(service.read_bytes())
                    if not isinstance(config, dict) or config.get("site_id") != site.name:
                        continue
                    if any(not isinstance(config.get(key), str) or
                           not (path := Path(config[key])).is_absolute() or path.name != name or
                           not path.parent.samefile(root)
                           for key, name in (("db_path", "state.sqlite"), ("spool_path", "captures"))):
                        continue
                except (ValueError, OSError):
                    continue
                age = DAY if root.name in rows else 3 * DAY
                site_id, expiry = rows.get(root.name, (site.name, service.stat().st_mtime))
                if site_id != site.name or not isinstance(expiry, (float, int)) or not 0 < expiry < now - age:
                    continue
                if root.stat().st_mtime >= now - age or service.stat().st_mtime >= now - age:
                    continue
                if regular(root / "public/index.html"):
                    yield root / "public", root, now - age
                if (root / "work").is_dir() and plain(root / "work") and not any((root / "work").iterdir()):
                    yield root / "work", root, now - age


def checkouts(repo: Path):
    """Use only the main checkout and its bidirectionally registered worktrees."""
    if not regular(repo / "desktop/build-python.sh") or not (repo / ".git").is_dir() or not plain(repo):
        return
    yield repo
    for registration in directories(repo / ".git/worktrees", "[^/]+"):
        pointer = registration / "gitdir"
        if not regular(pointer):
            continue
        gitfile = Path(os.fsdecode(pointer.read_bytes().strip()))
        if gitfile.name != ".git" or not gitfile.is_absolute() or not regular(gitfile):
            continue
        tree = gitfile.parent
        if not (tree.parent == repo / ".tmp/worktrees" or
                (tree.name == "Gnosi" and tree.parent.parent == Path.home() / ".codex/worktrees")):
            continue
        if gitfile.read_bytes().strip() == os.fsencode(f"gitdir: {registration}"):
            yield gitfile.parent


def disposable(tree: Path, bundle: Path) -> bool:
    # Never run build scripts or hooks from a checkout during maintenance.
    git = ["/usr/bin/git", "-c", "core.fsmonitor=false", "-C", str(tree)]
    name = str(bundle.relative_to(tree))
    ignored = subprocess.run([*git, "check-ignore", "-q", "--", name], timeout=10)
    return ignored.returncode == 0 and not subprocess.check_output(
        [*git, "ls-files", "-z", "--", name], timeout=10)


def build_outputs(repo: Path, now: float):
    for tree in checkouts(repo):
        for name in ("desktop/python-build/dist/cervell_backend", "desktop/dist-python"):
            bundle = tree / name
            if (regular(bundle / "cervell_backend") and (bundle / "_internal").is_dir()
                    and plain(bundle / "_internal")
                    and {entry.name for entry in bundle.iterdir()} == {"_internal", "cervell_backend"}):
                if disposable(tree, bundle):
                    yield bundle, tree, now - 3 * DAY
        frontend = tree / "frontend/dist"
        if regular(frontend / "index.html") and (frontend / "assets").is_dir() and plain(frontend / "assets"):
            if disposable(tree, frontend):
                yield frontend, tree, now - 3 * DAY


def activity() -> bytes:
    # Include open assets, process working directories and PHP's -t document root.
    files = subprocess.check_output(["/usr/sbin/lsof", "-nP", "-u", str(os.getuid()), "-Fn"], timeout=30)
    commands = subprocess.check_output(["/bin/ps", "-axww", "-o", "command="], timeout=15)
    return (files + b"\n" + commands).lower()


def old_tree(path: Path, cutoff: float) -> bool:
    def fail(error):
        raise error

    device = path.stat().st_dev
    for folder, dirs, files in os.walk(path, onerror=fail):
        for name in ["", *dirs, *files]:
            info = os.lstat(os.path.join(folder, name))
            if (info.st_uid != os.getuid() or info.st_dev != device or info.st_mtime >= cutoff
                    or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode))):
                return False
    return True


def remove(path: Path, expected: os.stat_result, cutoff: float) -> None:
    # Pin every ancestor without following links, including after the age scan.
    with contextlib.ExitStack() as stack:
        parent = None
        for part in path.parent.parts:
            parent = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, parent)
        # A writer can touch a nested file without changing the root mtime.
        if not plain(path) or not old_tree(path, cutoff):
            return
        current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if os.path.samestat(expected, current) and expected.st_mtime_ns == current.st_mtime_ns:
            if path.name == "work":
                os.rmdir(path.name, dir_fd=parent)
            else:
                shutil.rmtree(path.name, dir_fd=parent)


def maintain(sites: Path, repo: Path, apply: bool = False) -> list[Path]:
    now = time.time()
    active = activity()
    plan = []
    for path, owner, cutoff in (*preview_outputs(sites, now), *build_outputs(repo, now)):
        if not path.is_dir() or not plain(path) or os.fsencode(owner).lower() in active:
            continue
        identity = path.stat()
        if identity.st_mtime < cutoff and old_tree(path, cutoff):
            plan.append((path, owner, identity, cutoff))
    if apply and plan:
        active = activity()
        for path, owner, identity, cutoff in plan:
            if os.fsencode(owner).lower() in active:
                continue
            if owner == repo or path.name in ("dist", "dist-python", "cervell_backend"):
                if not disposable(owner, path):
                    continue
            remove(path, identity, cutoff)
    return [path for path, _, _, _ in plan]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    home = Path.home()
    with os.fdopen(os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        paths = maintain(home / "Library/Application Support/gnosi/sites", home / "Projectes/Gnosi", args.apply)
        print(json.dumps({"apply": args.apply, "eligible": [str(path) for path in paths]}))


if __name__ == "__main__":
    main()
