"""Public checkout and push tests with no network or developer repositories."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_public_edition.py"


def git(root: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=root, capture_output=True, text=True, check=ok,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "source"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "core.hooksPath", ".git/hooks")
    hook = root / ".git/hooks/pre-push"
    hook.parent.mkdir(exist_ok=True)
    shutil.copyfile(SCRIPT, hook)
    hook.chmod(0o700)
    git(tmp_path, "init", "-q", "--bare", "remote.git")
    git(root, "remote", "add", "origin", str(tmp_path / "remote.git"))
    (root / "scripts/runtime").mkdir(parents=True)
    (root / "scripts/runtime/boot.py").write_text("# public")
    (root / "backend").mkdir()
    (root / "backend/app.py").write_text('legacy = "bookshop_editions"\n')
    git(root, "add", ".")
    git(root, "commit", "-qm", "Legacy metadata reader")
    git(root, "push", "-q", "origin", "main")
    return root


@pytest.mark.parametrize("filename", ["backend/bookshop/api.py", "frontend/.env.local",
                                      "PRIVATE_EDITION.md", "assets/key.p12", "Gnosi.app/code"])
def test_staged_only_private_file_is_rejected(repo: Path, filename: str) -> None:
    target = repo / filename
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_bytes(b"\0fixture")
    git(repo, "add", "-f", filename)
    target.unlink()
    result = subprocess.run(
        [sys.executable, str(SCRIPT.with_name("check_public_runtime.py")), "--repository", str(repo)],
        cwd=repo, capture_output=True, text=True,
    )
    assert result.returncode == 1 and filename in result.stderr


def test_reject_removed_integration_in_new_history_and_tag(repo: Path) -> None:
    file = repo / "backend/app.py"
    original = file.read_text()
    file.write_text('url = "/api/vault/literature/bookshop/search"\n')
    git(repo, "commit", "-qam", "Local route")
    git(repo, "tag", "local")
    file.write_text(original)
    git(repo, "commit", "-qam", "Remove local route")
    for ref in ("main", "HEAD:refs/heads/topic", "refs/tags/local"):
        pushed = git(repo, "push", "-q", "origin", ref, ok=False)
        assert pushed.returncode and "Local-only integration" in pushed.stderr
    assert git(repo, "rev-parse", "origin/main").stdout == git(repo, "rev-parse", "HEAD~2").stdout


def test_publish_clean_branch_and_allow_deletion(repo: Path) -> None:
    (repo / "frontend.md").write_text("Research")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "Public changes")
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/topic")
    git(repo, "push", "-q", "origin", ":refs/heads/topic")

@pytest.mark.parametrize(("filename", "content"), [
    ("backend/domains/literature/book_amazon.py", "# isolated provider"),
    ("backend/domains/literature/book_prices.py", "# isolated price lookup"),
    ("backend/security/retail_credentials.py", "# separate store credentials"),
    ("backend/tests/test_book_prices.py", "# matching contract"),
    ("backend/tests/test_book_catalogues.py", "# separate provider test"),
    ("backend/api/config.py", "from backend.security.retail_credentials import credential_slot"),
    ("frontend/src/settings.ts", 'const key = "openwebninja_api_key"'),
    ("backend/api/slots.py", 'name = "awin_publisher_id"'),
    ("frontend/src/locale.json", '{"bookshop":{"title":"Store"}}'),
])
def test_isolated_module_or_shared_integration_cannot_transfer(repo: Path, filename: str, content: str) -> None:
    target = repo / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    git(repo, "add", filename)
    check = subprocess.run(
        [sys.executable, str(SCRIPT.with_name("check_public_runtime.py")), "--repository", str(repo)],
        cwd=repo, capture_output=True, text=True,
    )
    assert check.returncode == 1 and filename in check.stderr
    git(repo, "commit", "-qm", "Partial local feature")
    pushed = git(repo, "push", "-q", "origin", "main", ok=False)
    assert pushed.returncode and filename in pushed.stderr


def test_merge_published_history_but_check_each_new_commit(repo: Path) -> None:
    git(repo, "switch", "-qc", "daily")
    git(repo, "push", "-q", "origin", "daily")
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/guarded")
    baseline = git(repo, "rev-parse", "HEAD").stdout.strip()
    # Simulate another contributor's main branch before the public policy.
    upstream = repo.parent / "upstream"
    git(repo, "clone", "-q", "-b", "main", str(repo.parent / "remote.git"), str(upstream))
    (upstream / "frontend").mkdir()
    (upstream / "frontend/style.css").write_text(".bookshop button {}")
    git(upstream, "add", ".")
    git(upstream, "commit", "-qm", "Old style")
    git(upstream, "push", "-q", "origin", "main")
    git(repo, "fetch", "-q", "origin")
    git(repo, "merge", "--no-ff", "--no-commit", "origin/main")
    git(repo, "restore", "--source=HEAD", "--staged", "--worktree", "frontend/style.css")
    git(repo, "commit", "-qm", "Merge without obsolete style")
    git(repo, "push", "-q", "origin", "daily")
    file = repo / "backend/app.py"
    original = file.read_text()
    file.write_text('url = "/bookshop/search"')
    git(repo, "commit", "-qam", "Private intermediate")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    file.write_text(original)
    git(repo, "commit", "-qam", "Clean tip")
    pushed = git(repo, "push", "-q", "origin", "HEAD:refs/heads/guarded", ok=False)
    assert pushed.returncode and "Local-only integration" in pushed.stderr
    assert git(repo, "ls-remote", "origin", "refs/heads/guarded").stdout.split()[0] == baseline
    fresh = git(repo, "push", "-q", "origin", "HEAD:refs/heads/fresh", ok=False)
    assert fresh.returncode and "Local-only integration" in fresh.stderr
    assert not git(repo, "ls-remote", "origin", "refs/heads/fresh").stdout
