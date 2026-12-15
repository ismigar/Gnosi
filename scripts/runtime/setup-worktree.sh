#!/usr/bin/env bash
# Prepare the full local validation environment outside the read-only gate.
set -euo pipefail
cd "$(dirname "$0")/../.."
node scripts/verify-toolchain.mjs
pnpm install --frozen-lockfile
uv sync --frozen --inexact --group docs-ci
node frontend/scripts/ensure-reader.cjs
node tests/e2e/ensure-chromium.cjs
if [[ "$(uname -s)" == Darwin ]]; then
    node -e "require('./desktop/scripts/sparkle-build.cjs').sdk()"
fi
