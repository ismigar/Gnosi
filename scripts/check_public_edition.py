#!/usr/bin/env python3
"""Check the staged public source, or each outgoing tree as a standalone pre-push hook."""
from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

# Filenames are checked even for binary and ignored-but-force-added files.
PRIVATE = re.compile(
    rb"(?:^|/)(?:(?:test_)?(?:bookshop|book_(?:amazon|catalogues|prices)|retail_credentials)(?:[./_]|$)|"
    rb"private_edition[.]md$|reconciled-build[.]json$|[.]env(?:$|[.](?!(?:example|template)$))|"
    rb"[^/]+[.](?:app/|p12$|pfx$))", re.I,
)
# Include standalone changes to routers, credential definitions and translations.
# Word boundaries keep the legacy bookshop_editions metadata field readable.
SIGNATURES = (
    r"(^|[^[:alnum:]_])bookshop([^[:alnum:]_]|$)|bookshop_(api|proofs)|"
    r"book_(amazon|catalogues|prices)|retail_credentials|"
    r"openwebninja_api_key|awin_(publisher_id|access_token)|amazon-ninja|casa-awin"
)


def git(*args: str, root: Path | None = None) -> bytes:
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=root)


def check_tree(commit: str | None, *, root: Path | None = None) -> None:
    listing = ["ls-tree", "-r", "-z", "--name-only", commit] if commit else ["ls-files", "-z", "--cached"]
    files = git(*listing, root=root)
    if not files:
        raise ValueError("Empty public source")
    for name in files.split(b"\0"):
        if PRIVATE.search(name):
            raise ValueError(f"Local-only file in {commit or 'index'}: {name!r}")
    scope = [commit] if commit else ["--cached"]
    result = subprocess.run(
        ["git", "--no-replace-objects", "grep", "-I", "-i", "-l", "-z", "-E", "-e", SIGNATURES,
         *scope, "--", "backend", "frontend", "openapi", "desktop", ":(exclude)**/*.dic"],
        stdout=subprocess.PIPE, cwd=root,
    )
    if result.returncode == 0:
        name = result.stdout.partition(b"\0")[0]
        raise ValueError(f"Local-only integration in {name!r}")
    if result.returncode != 1:
        raise ValueError("Cannot verify public contents")


def outgoing(lines: Iterable[str], remote: str) -> None:
    checked: set[str] = set()
    for line in lines:
        _, current, _, previous = line.split()
        if not current.strip("0"):  # Deletion transfers no source.
            continue
        tip = git("rev-parse", "--verify", "--end-of-options", current + "^{commit}").decode().strip()
        if tip not in checked:
            check_tree(tip)
            checked.add(tip)
        # A clean tip can conceal files added and removed in separate commits.
        exclude = ["^" + previous] if previous.strip("0") else ["--not", "--remotes=" + remote]
        for commit in git("rev-list", tip, *exclude).decode().splitlines():
            if commit not in checked:
                check_tree(commit)
                checked.add(commit)


def main() -> int:
    try:
        if Path(sys.argv[0]).name == "pre-push":
            outgoing(sys.stdin, sys.argv[1])
        elif len(sys.argv) == 1:
            check_tree(None)
        else:
            raise ValueError("Run without arguments at the repository root")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.stderr.write(f"Public edition check failed: {error}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
