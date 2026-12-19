const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { verifyWindowsPayloadArchitecture } = require('./scripts/windows-payload-architecture.cjs');

function pe(machine) {
  const header = Buffer.alloc(70);
  header.writeUInt16LE(0x5a4d, 0);
  header.writeUInt32LE(64, 60);
  header.writeUInt32LE(0x4550, 64);
  header.writeUInt16LE(machine, 68);
  return header;
}

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi-pe-'));
  t.after(() => fs.rmSync(root, { force: true, recursive: true }));
  const backend = path.join(root, 'resources', 'python', '_internal');
  fs.mkdirSync(backend, { recursive: true });
  fs.writeFileSync(path.join(root, 'Gnosi.exe'), pe(0x8664));
  fs.writeFileSync(path.join(root, 'resources', 'python', 'cervell_backend.exe'), pe(0x8664));
  fs.writeFileSync(path.join(root, 'resources', 'elevate.exe'), pe(0x014c));
  fs.writeFileSync(path.join(backend, 'msvcp140.DLL'), pe(0x8664));
  fs.writeFileSync(path.join(backend, 'notice.txt'), 'not a native binary');
  return { backend, context: { electronPlatformName: 'win32', appOutDir: root,
    packager: { appInfo: { productFilename: 'Gnosi' } } } };
}

test('Windows x64 PE gate accepts the x64 backend and leaves the separate x86 NSIS helper alone', (t) => {
  const { context } = fixture(t);
  assert.doesNotThrow(() => verifyWindowsPayloadArchitecture(context));
});

test('Windows x64 PE gate rejects an ARM64 runtime DLL before installer generation', (t) => {
  const { backend, context } = fixture(t);
  fs.writeFileSync(path.join(backend, 'msvcp140.DLL'), pe(0xaa64));
  assert.throws(() => verifyWindowsPayloadArchitecture(context), /msvcp140\.DLL: expected x64 \(0x8664\), got 0xaa64/);
});

test('Windows x64 PE gate rejects truncated extension modules', (t) => {
  const { backend, context } = fixture(t);
  fs.writeFileSync(path.join(backend, 'invalid.pyd'), Buffer.alloc(2));
  assert.throws(() => verifyWindowsPayloadArchitecture(context), /invalid\.pyd: Invalid DOS\/PE header/);
});

test('Windows x64 PE gate leaves Linux and macOS alone', () => {
  for (const electronPlatformName of ['linux', 'darwin']) {
    assert.doesNotThrow(() => verifyWindowsPayloadArchitecture({ electronPlatformName }));
  }
});
