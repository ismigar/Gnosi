const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const test = require('node:test');

test('browser preparation uses the local CLI only for execution and stops on install failure', t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi-browser-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(root, 'scripts/runtime'), { recursive: true });
  fs.mkdirSync(path.join(root, 'tests/e2e'), { recursive: true });
  fs.copyFileSync(path.resolve(__dirname, '../scripts/runtime/offline.cjs'), path.join(root, 'scripts/runtime/offline.cjs'));
  const cli = path.join(root, 'node_modules/@playwright/test/cli.js');
  fs.mkdirSync(path.dirname(cli), { recursive: true });
  fs.writeFileSync(cli, `
    console.log(process.argv.slice(2).join(' '));
    if (process.argv[2] === 'install' && process.env.FAIL_INSTALL) process.exit(1);
  `);
  fs.copyFileSync(path.resolve(__dirname, '../tests/e2e/ensure-chromium.cjs'), path.join(root, 'tests/e2e/run.cjs'));
  function run(args, overrides = {}) {
    return spawnSync(process.execPath, ['tests/e2e/run.cjs', ...args], {
      cwd: root, encoding: 'utf8', env: { ...process.env, GNOSI_VERIFY_ONLY: '0',
        npm_config_offline: 'false', pnpm_config_offline: 'false', PNPM_CONFIG_OFFLINE: 'false', ...overrides },
    });
  }
  const args = ['test', '--workers=1'];
  const normal = run(args);
  assert.equal(normal.status, 0, normal.stderr);
  assert.deepEqual(normal.stdout.trim().split(/\r?\n/), ['install chromium', 'test --workers=1']);
  assert.equal(run([...args, '--list']).stdout.trim(), 'test --workers=1 --list');
  assert.equal(run(args, { GNOSI_VERIFY_ONLY: '1' }).stdout.trim(), 'test --workers=1');
  const failed = run(args, { FAIL_INSTALL: '1' });
  assert.notEqual(failed.status, 0);
  assert.equal(failed.stdout.trim(), 'install chromium');
});
