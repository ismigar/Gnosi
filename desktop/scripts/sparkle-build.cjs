const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const { execFileSync } = require('node:child_process');

const VERSION = '2.9.4';
const SHA256 = 'ce89daf967db1e1893ed3ebd67575ed82d3902563e3191ca92aaec9164fbdef9';
const root = path.resolve(__dirname, '..');
const output = path.join(root, 'native-build');
const archive = path.join(root, '.sparkle-sdk', `Sparkle-${VERSION}.tar.xz`);

const cache = path.join(require('node:os').homedir(), 'Library', 'Caches', 'Gnosi', path.basename(archive));

function publish(file, bytes) {
  const dir = path.dirname(file);
  fs.mkdirSync(dir, { recursive: true });
  const tmp = fs.mkdtempSync(path.join(dir, '.sparkle-'));
  try {
    const staged = path.join(tmp, 'sdk');
    fs.writeFileSync(staged, bytes);
    fs.renameSync(staged, file);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

function sdk({ local = archive, shared = cache, checksum = SHA256, fetch = downloadSDK,
  offline = process.env.GNOSI_SPARKLE_OFFLINE === '1' || require('../../scripts/runtime/offline.cjs')() } = {}) {
  const valid = bytes => createHash('sha256').update(bytes).digest('hex') === checksum;
  const cached = fs.existsSync(shared) && fs.readFileSync(shared);
  const own = fs.existsSync(local) && fs.readFileSync(local);
  if (cached && valid(cached)) {
    if (!own || !valid(own)) publish(local, cached);
    return cached;
  }
  let bytes = own;
  if (!bytes || !valid(bytes)) {
    if (offline) throw new Error('No verified Sparkle SDK available offline. Run install:sparkle online.');
    bytes = fetch();
    if (!valid(bytes)) throw new Error('Sparkle SDK checksum mismatch.');
    publish(local, bytes);
  }
  publish(shared, bytes);
  return bytes;
}

function downloadSDK() {
  return execFileSync('/usr/bin/curl', ['--fail', '--location', '--silent', '--show-error',
    '--proto', '=https', '--max-time', '120', '--retry', '2',
    `https://github.com/sparkle-project/Sparkle/releases/download/${VERSION}/Sparkle-${VERSION}.tar.xz`],
    { maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'inherit'] });
}

function extractSDK(directory, members = []) {
  if (process.platform !== 'darwin') throw new Error('Build the Sparkle bridge on macOS.');
  const input = sdk();
  fs.mkdirSync(directory, { recursive: true });
  execFileSync('/usr/bin/tar', ['-xf', '-', '-C', directory, ...members],
    { input, stdio: ['pipe', 'inherit', 'inherit'] });
}

function prepare() {
  extractSDK(output);
  execFileSync('/usr/bin/xcrun', ['clang', '-dynamiclib', '-fobjc-arc', '-fblocks', '-Wall', '-Werror',
    '-Wno-unused-parameter', '-mmacosx-version-min=12.0', '-arch', 'arm64', '-arch', 'x86_64',
    '-framework', 'Foundation', '-framework', 'AppKit', '-framework', 'Sparkle', '-F', output,
    '-Wl,-rpath,@loader_path/../Frameworks', '-install_name', '@rpath/gnosi-sparkle.dylib',
    path.join(root, 'native/sparkle-bridge.m'), '-o', path.join(output, 'gnosi-sparkle.dylib')], { stdio: 'inherit' });
  return output;
}

function publicKey() {
  const { publicKey } = require('../sparkle-config.json');
  if (typeof publicKey !== 'string' || !/^[A-Za-z0-9+/]{43}=$/.test(publicKey)
    || Buffer.from(publicKey, 'base64').length !== 32) throw new Error('Configure the genuine Sparkle public signing key before packaging.');
  return publicKey;
}

function beforePack(context) {
  publicKey();
  const arch = { 1: 'x64', 3: 'arm64' }[context.arch];
  if (!arch) throw new Error('Build one supported macOS architecture at a time.');
  context.packager.platformSpecificBuildOptions.extendInfo.SUFeedURL =
    `https://github.com/ismigar/Gnosi/releases/latest/download/appcast-${arch}.xml`;
  prepare();
}
module.exports = { sdk, extractSDK, prepare, publicKey, VERSION, SHA256, output, archive, default: beforePack };
if (require.main === module) {
  try { prepare(); }
  catch (error) { console.error(error.message); process.exitCode = 1; }
}
