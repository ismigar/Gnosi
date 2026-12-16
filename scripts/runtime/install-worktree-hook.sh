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
# Only migrate the byte-identical shipped hooks, never a customization.
v1=d82f1c5ae4c0d7833b119c1ec942f5816c227958
v2=b1cc9dccf5907b5f2bbf3356294be970b0f20b92
upgrade=false
previous=
if [[ ! -L $hook && -f $hook ]]; then
    previous=$(git hash-object --no-filters "$hook")
fi
if [[ $previous == "$v1" || $previous == "$v2" ]]; then
    upgrade=true
elif [[ -L $hook ]] || { [[ -e $hook ]] && ! cmp -s scripts/runtime/post-checkout "$hook"; }; then
    echo "Refusing to overwrite $hook" >&2
    exit 1
fi
git diff --exit-code HEAD -- scripts/runtime/post-checkout scripts/runtime/setup-worktree.sh
if [[ $upgrade == false ]]; then
    git update-ref refs/gnosi/setup-source HEAD
else
    git rev-parse --verify refs/gnosi/setup-source >/dev/null
fi
if [[ ! -e $hook || $upgrade == true ]]; then
    tmp=$(mktemp "$hook.XXXXXX")
    trap 'rm -f "$tmp"' EXIT
    install -m 755 scripts/runtime/post-checkout "$tmp"
    if [[ $upgrade == true ]]; then
        [[ ! -L $hook && $(git hash-object --no-filters "$hook") == "$previous" ]]
        mv "$tmp" "$hook"
    else
        ln "$tmp" "$hook"
    fi
fi
test -x "$hook"
