#!/usr/bin/env bash
# Prepare the full local validation environment outside the read-only gate.
set -euo pipefail
if [[ ${1:-} != --checkout-root ]]; then
    cd "$(dirname "$0")/../.."
fi
node scripts/verify-toolchain.mjs
# pnpm checks lockfile and workspace state. Also catch a manually removed
# direct dependency when node_modules still contains valid state metadata.
node_ready() {
  pnpm_config_verify_deps_before_run=error pnpm exec node -e '
  const fs = require("node:fs");
  for (const dir of [".", "frontend", "desktop", "tests/e2e"]) {
    const pkg = JSON.parse(fs.readFileSync(dir + "/package.json"));
    for (const name of Object.keys({...pkg.dependencies, ...pkg.devDependencies})) {
      if (!fs.existsSync(dir + "/node_modules/" + name + "/package.json")) process.exit(1);
    }
  }' >/dev/null
}
if ! node_ready; then
    # The optimistic fast path can report success with missing symlinks.
    pnpm install --frozen-lockfile --config.optimistic-repeat-install=false
    node_ready
fi
if ! uv sync --frozen --inexact --group docs-ci --check; then
    uv sync --frozen --inexact --group docs-ci
fi
if [[ -f frontend/scripts/ensure-reader.cjs ]]; then
    node frontend/scripts/ensure-reader.cjs
else
    node -e "require('./desktop/scripts/verify-frontend-assets.cjs').verifyReaderAssets('frontend/public')" 2>/dev/null || {
        git submodule update --init --recursive -- frontend/vendor/zotero-reader
        bash scripts/runtime/build-zotero-reader.sh
    }
fi
if [[ -f tests/e2e/ensure-chromium.cjs ]]; then
    node tests/e2e/ensure-chromium.cjs
else
    PLAYWRIGHT_SKIP_BROWSER_GC=1 pnpm --filter @gnosi/e2e install:browsers
fi
if [[ $(uname -s) == Darwin ]]; then
    node <<'NODE'
const sparkle = require('./desktop/scripts/sparkle-build.cjs');
if (sparkle.sdk) {
  sparkle.sdk();
} else {
  // Older builds extract sign_update before compiling the native bridge.
  const fs = require('node:fs');
  const path = require('node:path');
  const { createHash } = require('node:crypto');
  const verified = file => fs.existsSync(file)
    && createHash('sha256').update(fs.readFileSync(file)).digest('hex') === sparkle.SHA256;
  const cached = path.join(require('node:os').homedir(), 'Library/Caches/Gnosi', path.basename(sparkle.archive));
  if (!fs.existsSync(sparkle.archive) && verified(cached)) {
    fs.mkdirSync(path.dirname(sparkle.archive), { recursive: true });
    fs.copyFileSync(cached, sparkle.archive, fs.constants.COPYFILE_EXCL);
  }
  const complete = () => verified(sparkle.archive)
    && ['bin/sign_update', 'gnosi-sparkle.dylib', 'Sparkle.framework/Sparkle', 'LICENSE'].every(name => {
      const file = path.join(sparkle.output, name);
      const stat = fs.statSync(file, { throwIfNoEntry: false });
      return stat?.isFile() && stat.size > 0 && (name !== 'bin/sign_update' || (stat.mode & 0o111));
    });
  if (!complete()) {
    sparkle.prepare({ download: true });
    if (!complete()) throw new Error('Incomplete legacy Sparkle build');
  }
}
NODE
fi
