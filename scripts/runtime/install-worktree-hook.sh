#!/bin/bash
# One-time opt-in for this local clone. Never redirect or replace other hooks.
set -euo pipefail
cd "$(dirname "$0")/../.."
if git config --get core.hooksPath >/dev/null; then
    echo 'Custom core.hooksPath in use. Leave its hooks intact.' >&2
    exit 1
fi
hook="$(git rev-parse --path-format=absolute --git-common-dir)/hooks/post-checkout"
mkdir -p "$(dirname "$hook")"
if [[ -L $hook || -e $hook ]] && ! cmp -s scripts/runtime/post-checkout "$hook"; then
    echo "Refusing to overwrite $hook" >&2
    exit 1
fi
git diff --exit-code HEAD -- scripts/runtime/post-checkout scripts/runtime/setup-worktree.sh
git update-ref refs/gnosi/setup-source HEAD
if [[ ! -e $hook ]]; then
    tmp=$(mktemp "$hook.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    install -m 755 scripts/runtime/post-checkout "$tmp"
    ln "$tmp" "$hook"
fi
test -x "$hook"
