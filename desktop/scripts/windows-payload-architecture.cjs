const fs = require('node:fs');
const path = require('node:path');

const AMD64 = 0x8664;
const NATIVE_FILE = /\.(dll|exe|node|pyd)$/i;

function readPeMachine(file) {
  const fd = fs.openSync(file, 'r');
  try {
    const dos = Buffer.alloc(64);
    if (fs.readSync(fd, dos, 0, dos.length, 0) !== dos.length || dos.readUInt16LE(0) !== 0x5a4d) {
      throw new Error('Invalid DOS/PE header');
    }
    const offset = dos.readUInt32LE(60);
    const pe = Buffer.alloc(6);
    if (offset < dos.length || fs.readSync(fd, pe, 0, pe.length, offset) !== pe.length ||
        pe.readUInt32LE(0) !== 0x4550) {
      throw new Error('Invalid PE signature');
    }
    return pe.readUInt16LE(4);
  } finally {
    fs.closeSync(fd);
  }
}

function verifyWindowsPayloadArchitecture(context) {
  if (context.electronPlatformName !== 'win32') return;
  const root = context.appOutDir;
  const app = path.join(root, context.packager.appInfo.productFilename + '.exe');
  const backend = path.join(root, 'resources', 'python');
  function verifyFile(file) {
    try {
      const machine = readPeMachine(file);
      if (machine !== AMD64) throw new Error('expected x64 (0x8664), got 0x' + machine.toString(16));
    } catch (error) {
      throw new Error('Invalid Windows native payload ' + path.relative(root, file) + ': ' + error.message, { cause: error });
    }
  }
  verifyFile(app);
  // Only Python payload files are scanned recursively. NSIS's separate
  // resources/elevate.exe helper is intentionally x86.
  function visit(directory) {
    for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
      const target = path.join(directory, entry.name);
      if (entry.isDirectory()) visit(target);
      else if (NATIVE_FILE.test(entry.name)) verifyFile(target);
    }
  }
  visit(backend);
}

module.exports = { verifyWindowsPayloadArchitecture };
