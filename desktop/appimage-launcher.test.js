const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');

const runTest = process.platform === 'win32' ? test.skip : test;
const launcher = path.join(__dirname, 'assets', 'linux', 'AppRun');

async function fixture(t, namespaceAvailable) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'gnosi-appimage-'));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  const bin = path.join(root, 'test-bin');
  const app = path.join(root, 'mounted AppImage');
  await Promise.all([fs.mkdir(bin), fs.mkdir(app)]);
  const executable = path.join(app, 'gnosi');
  await fs.copyFile(launcher, path.join(app, 'AppRun'));
  await fs.writeFile(executable, '#!/bin/sh\nprintf "%s\\n" "$@"\n', { mode: 0o755 });
  await fs.writeFile(path.join(bin, 'unshare'), [
    '#!/bin/sh',
    'test "$*" = "-Ur true" || exit 99',
    namespaceAvailable ? 'exit 0' : 'exit 1',
    '',
  ].join('\n'), { mode: 0o755 });
  return { app, run: argv => spawnSync('/bin/bash', [path.join(app, 'AppRun'), ...argv], {
    cwd: root,
    encoding: 'utf8',
    env: { APPDIR: app, HOME: root, PATH: [bin, '/usr/bin', '/bin'].join(path.delimiter) },
  }) };
}

runTest('portable AppRun forwards arguments without adding --no-sandbox when user namespaces work', async t => {
  const { run } = await fixture(t, true);
  const result = run(['--log-path=/tmp/test fixture', 'argument with spaces']);
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout, '--log-path=/tmp/test fixture\nargument with spaces\n');
});

runTest('portable AppRun fails closed without user namespaces and never runs Electron', async t => {
  const { run } = await fixture(t, false);
  const result = run(['launch-witness']);
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /Chromium sandbox is unavailable/);
  assert.equal(result.stdout, '');
});

runTest('portable AppRun refuses both spellings of the sandbox override', async t => {
  const { run } = await fixture(t, true);
  for (const arg of ['--no-sandbox', '--no-sandbox=true']) {
    const result = run([arg]);
    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /refusing to disable the Chromium sandbox/);
    assert.equal(result.stdout, '');
  }
});
