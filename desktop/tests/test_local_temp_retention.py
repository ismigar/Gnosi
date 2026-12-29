"""Run macOS maintenance against synthetic sites and Git worktrees only."""
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS local maintenance")
spec = importlib.util.spec_from_file_location(
    "local_temp_retention", Path(__file__).parents[1] / "scripts/local_temp_retention.py")
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)
OLD = time.time() - 10 * retention.DAY


def write(path, content="data"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def age(root):
    for path in [root, *root.rglob("*")]:
        os.utime(path, (OLD, OLD), follow_symlinks=False)


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(retention, "activity", lambda: b"")
    return tmp_path.resolve() / "sites", tmp_path.resolve() / "repo"


def preview(sites, n, expires=OLD):
    scope = sites / ("a" * 64)
    root = scope / "site" / "previews" / f"{n:032x}"
    write(root / "public/index.html")
    write(root / "service.json", json.dumps({
        "db_path": str(root / "state.sqlite"), "spool_path": str(root / "captures"), "site_id": "site"}))
    write(root / "captures/test")
    (root / "work").mkdir()
    with sqlite3.connect(scope / "operations.sqlite") as db:
        db.execute("CREATE TABLE IF NOT EXISTS previews(id PRIMARY KEY,site_id,expires)")
        if expires is not None:
            db.execute("INSERT INTO previews VALUES(?,?,?)", (root.name, "site", expires))
    age(root)
    return root


def test_repeated_cleanup_keeps_state_releases_and_live_reviews(local, monkeypatch):
    sites, repo = local
    stale = preview(sites, 1)
    orphan = preview(sites, 2, None)
    recent = preview(sites, 3, time.time() - 60)
    valid = preview(sites, 4, time.time() + 600)
    live = preview(sites, 5)
    malformed = preview(sites, 6)
    write(malformed / "service.json", "bad")
    age(malformed)
    release = write(stale.parents[1] / "releases/one/public/index.html")
    write(orphan / "work/keep")
    age(orphan)
    monkeypatch.setattr(retention, "activity", lambda: os.fsencode(live).lower())
    expected = {stale / "public", stale / "work", orphan / "public"}
    assert set(retention.maintain(sites, repo)) == expected
    assert all(p.exists() for p in expected)
    retention.maintain(sites, repo, True)
    assert not any(p.exists() for p in expected)
    assert retention.maintain(sites, repo, True) == []
    assert release.exists() and (stale / "captures/test").exists() and (orphan / "work/keep").exists()
    assert all((root / "public/index.html").exists() for root in (valid, recent, live, malformed))
    with sqlite3.connect(stale.parents[2] / "operations.sqlite") as db:
        assert db.execute("SELECT COUNT(*) FROM previews").fetchone()[0] == 5


def test_symlinks_and_new_activity_are_preserved(local, monkeypatch):
    sites, repo = local
    root = preview(sites, 1)
    outside = root.parents[1] / "releases"
    (root / "public").rename(outside)
    (root / "public").symlink_to(outside)
    age(root)
    other = preview(sites, 2)
    snapshots = iter([b"", os.fsencode(other).lower()])
    monkeypatch.setattr(retention, "activity", lambda: next(snapshots))
    retention.maintain(sites, repo, True)
    assert (outside / "index.html").exists() and (other / "public/index.html").exists()


def test_old_registered_builds_only(local):
    sites, repo = local
    write(repo / "desktop/build-python.sh")
    write(repo / ".gitignore", "dist-python/\ndist/\n")
    git = ["/usr/bin/git", "-C", str(repo)]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "-c", "user.name=Test", "-c", "user.email=test@example.org",
                    "commit", "-qm", "test"], check=True)
    tree = repo / ".tmp/worktrees/example"
    subprocess.run([*git, "worktree", "add", "--detach", str(tree)], check=True)
    for checkout in [tree, repo, repo / ".tmp/worktrees/unregistered"]:
        bundle = checkout / "desktop/dist-python"
        write(bundle / "cervell_backend")
        write(bundle / "_internal/lib")
        age(bundle)
    write(repo / "desktop/dist-python/_internal/new")
    tracked = write(tree / "frontend/dist/index.html")
    write(tree / "frontend/dist/assets/one")
    subprocess.run(["/usr/bin/git", "-C", str(tree), "add", "-f", str(tracked)], check=True)
    age(tracked.parent)
    archive = write(tree / "desktop/dist/package.zip")
    age(archive)
    assert retention.maintain(sites, repo, True) == [tree / "desktop/dist-python"]
    assert not (tree / "desktop/dist-python").exists()
    assert archive.exists() and tracked.exists() and (repo / "desktop/dist-python").exists()
    assert (repo / ".tmp/worktrees/unregistered/desktop/dist-python").exists()


@pytest.mark.parametrize("event", ["packaging", "rewrite"])
def test_main_build_activity_during_plan(local, monkeypatch, event):
    sites, repo = local
    write(repo / "desktop/build-python.sh")
    write(repo / ".gitignore", "dist/\n")
    subprocess.run(["/usr/bin/git", "init", "-q", str(repo)], check=True)
    dist = repo / "frontend/dist"
    write(dist / "index.html")
    asset = write(dist / "assets/test")
    age(dist)
    assert retention.maintain(sites, repo) == [dist]
    calls = []

    def activity():
        calls.append(True)
        if len(calls) == 2:
            if event == "packaging":
                return os.fsencode(repo / "desktop").lower() + b"\nelectron-builder --mac --publish never"
            asset.write_text("updated")
        return b""

    monkeypatch.setattr(retention, "activity", activity)
    retention.maintain(sites, repo, True)
    assert asset.exists()
