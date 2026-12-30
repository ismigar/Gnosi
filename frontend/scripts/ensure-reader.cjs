const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { verifyReaderAssets } = require('../../desktop/scripts/verify-frontend-assets.cjs');

const root = path.resolve(__dirname, '../..');
const assets = path.join(root, 'frontend/public');
try {
  verifyReaderAssets(assets);
} catch (error) {
  // Validation and immutable release builds must never bootstrap dependencies.
  if (require('../../scripts/runtime/offline.cjs')()) {
    throw error;
  }
  execFileSync('bash', ['scripts/runtime/build-zotero-reader.sh'], { cwd: root, stdio: 'inherit' });
  verifyReaderAssets(assets);
}

// A cached vendor bundle can outlive changes to Gnosi's embedding code.
const fs = require('node:fs');
const template = path.join(root, 'frontend/src/features/reader/zotero/zotero-host.html');
const host = path.join(assets, 'zotero-reader/host.html');
if (!fs.readFileSync(host).equals(fs.readFileSync(template))) {
  fs.copyFileSync(template, host);
}
