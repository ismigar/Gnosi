const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { spawnSync } = require('node:child_process');
const test = require('node:test');

test('only initial trusted linked checkout runs isolated setup', { skip: process.platform === 'win32' }, t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi hook '));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const marker = path.join(root, 'runs');
  fs.writeFileSync(path.join(root, 'git'), `#!/bin/bash
case "$*" in
  *--git-common-dir) echo "$PWD/.git" ;;
  *--absolute-git-dir) echo "$PWD/.git$LINK" ;;
  "rev-parse HEAD") echo current ;;
  *refs/gnosi/setup-source) echo approved ;;
  *--local-env-vars) echo GIT_DIR ;;
  merge-base*) test "$TRUSTED" = yes ;;
  for-each-ref*) echo "$DAILY current" ;;
  reflog*) echo "$ENTRY" ;;
  *) exit 1 ;;
esac`, { mode: 0o755 });
  fs.mkdirSync(path.join(root, 'scripts/runtime'), { recursive: true });
  fs.writeFileSync(path.join(root, 'scripts/runtime/setup-worktree.sh'), `
    test -z "$UV_PROJECT_ENVIRONMENT$VIRTUAL_ENV$PYTHONPATH" || exit 9
    echo run >> runs
    exit "$RESULT"
  `);
  const hook = path.resolve(__dirname, '../scripts/runtime/post-checkout');
  const run = (env = {}, old = '0'.repeat(40), flag = '1') =>
    spawnSync('/bin/bash', [hook, old, 'current', flag], { cwd: root, encoding: 'utf8',
      env: { ...process.env, PATH: root + ':' + process.env.PATH, LINK: '/worktrees/mine',
        UV_PROJECT_ENVIRONMENT: 'parent', VIRTUAL_ENV: 'parent', PYTHONPATH: 'parent',
        GNOSI_VERIFY_ONLY: '0', GNOSI_SKIP_WORKTREE_SETUP: '0', TRUSTED: 'yes', RESULT: '0', ...env } });
  for (const result of [run({ LINK: '' }), run({ TRUSTED: 'no' }), run({ GNOSI_VERIFY_ONLY: '1' }),
    run({ GNOSI_SKIP_WORKTREE_SETUP: '1' }), run({}, '1'.repeat(40)), run({}, undefined, '0')]) {
    assert.equal(result.status, 0, result.stderr);
  }
  const daily = { TRUSTED: 'no', DAILY: 'refs/heads/daily/2026-12-14', ENTRY: 'current commit: local' };
  for (const override of [
    { DAILY: 'refs/remotes/origin/daily/2026-12-14' },
    { DAILY: 'refs/heads/daily/2026-12-14-topic' },
    { DAILY: 'refs/heads/daily/2026-12-14 refs/heads/topic' },
    { ENTRY: 'current branch: Created from refs/remotes/origin/pr' },
    { ENTRY: 'other commit: changed during checkout' },
    { ENTRY: '' },
  ]) {
    const skipped = run({ ...daily, ...override });
    assert.equal(skipped.status, 0, skipped.stderr);
  }
  assert.ok(!fs.existsSync(marker));
  const result = run();
  assert.equal(result.status, 0, result.stderr);
  assert.equal(fs.readFileSync(marker, 'utf8'), 'run\n');
  for (const entry of ['commit: local', 'merge feature: Fast-forward', 'commit (amend): local',
    'cherry-pick: topic', 'rebase (finish): refs/heads/daily/2026-12-14 onto main']) {
    const accepted = run({ ...daily, ENTRY: 'current ' + entry });
    assert.equal(accepted.status, 0, accepted.stderr);
  }
  assert.equal(fs.readFileSync(marker, 'utf8'), 'run\n'.repeat(6));
  const failure = run({ RESULT: '7' });
  assert.equal(failure.status, 7);
  assert.match(failure.stderr, /setup failed/);
});

test('legacy retry repairs missing bridge or SDK but reuses a complete setup', { skip: process.platform === 'win32' }, t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi-retry-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  function write(name, content = '') {
    const file = path.join(root, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content, { mode: 0o755 });
  }
  write('bin/uname', '#!/bin/sh\necho Darwin');
  write('bin/pnpm', '#!/bin/sh\nexit 0');
  write('bin/uv', '#!/bin/sh\nexit 0');
  write('scripts/verify-toolchain.mjs');
  write('frontend/scripts/ensure-reader.cjs');
  write('tests/e2e/ensure-chromium.cjs');
  write('out/bin/sign_update', 'signer');
  write('out/Sparkle.framework/Sparkle', 'framework');
  write('out/LICENSE', 'license');
  write('sdk', 'archive');
  write('desktop/scripts/sparkle-build.cjs', `
    const fs = require('node:fs');
    exports.output = 'out';
    exports.archive = 'sdk';
    exports.SHA256 = require('node:crypto').createHash('sha256').update('archive').digest('hex');
    exports.prepare = () => {
      fs.appendFileSync('calls', 'x');
      fs.writeFileSync('sdk', 'archive');
      fs.writeFileSync('out/gnosi-sparkle.dylib', 'bridge');
    };`);
  const setup = path.resolve(__dirname, '../scripts/runtime/setup-worktree.sh');
  for (const [step, expected] of ['x', 'x', 'xx'].entries()) {
    if (step === 2) fs.unlinkSync(path.join(root, 'sdk'));
    const result = spawnSync('/bin/bash', [setup, '--checkout-root'], {
      cwd: root, encoding: 'utf8', env: { ...process.env, PATH: path.join(root, 'bin') + ':' + process.env.PATH },
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(fs.readFileSync(path.join(root, 'calls'), 'utf8'), expected);
  }
});

test('local branches require creation evidence for every pending parent', { skip: process.platform === 'win32' }, t => {
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi-local-tip-'));
  t.after(() => fs.rmSync(cwd, { recursive: true, force: true }));
  const env = { ...process.env, GIT_CONFIG_GLOBAL: '/dev/null', GIT_CONFIG_NOSYSTEM: '1',
    GNOSI_VERIFY_ONLY: '0', GNOSI_SKIP_WORKTREE_SETUP: '0' };
  const git = (...args) => {
    const result = spawnSync('git', args, { cwd, env, encoding: 'utf8' });
    assert.equal(result.status, 0, result.stderr);
    return result.stdout.trim();
  };
  git('init', '-q');
  git('config', 'user.name', 'test');
  git('config', 'user.email', 'test@example.invalid');
  git('commit', '--allow-empty', '-qm', 'base');
  const base = git('rev-parse', 'HEAD');
  git('update-ref', 'refs/gnosi/setup-source', base);
  fs.mkdirSync(path.join(cwd, 'scripts/runtime'), { recursive: true });
  fs.writeFileSync(path.join(cwd, 'scripts/runtime/setup-worktree.sh'), 'echo setup-ran');
  // Simulate only the linked-worktree path check. Use real Git history and reflogs.
  fs.writeFileSync(path.join(cwd, 'git'), `#!/bin/bash
if [[ $* == 'rev-parse --absolute-git-dir' ]]; then echo "$PWD/.git/worktrees/test"; exit; fi
PATH=$ORIGINAL_PATH exec git "$@"
`, { mode: 0o755 });
  function check(expected) {
    const hook = path.resolve(__dirname, '../scripts/runtime/post-checkout');
    const result = spawnSync('/bin/bash', [hook, '0'.repeat(40), git('rev-parse', 'HEAD'), '1'], {
      cwd, encoding: 'utf8', env: { ...env, ORIGINAL_PATH: env.PATH, PATH: cwd + ':' + env.PATH },
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(result.stdout.includes('setup-ran'), expected, result.stdout + result.stderr);
  }
  git('checkout', '-qb', 'experiments/unsent');
  git('commit', '--allow-empty', '-qm', 'one');
  git('commit', '--allow-empty', '-qm', 'two');
  check(true);
  git('commit', '--amend', '--allow-empty', '-qm', 'rewrite two');
  check(true);
  const external = git('commit-tree', 'HEAD^{tree}', '-p', base, '-m', 'external');
  git('update-ref', 'refs/remotes/vendor/topic', external);
  git('checkout', '-qb', 'feature/copied', external);
  check(false);
  git('commit', '--allow-empty', '-qm', 'local edit after external commit');
  check(false);
  git('checkout', '-q', 'experiments/unsent');
  git('merge', '--no-ff', '-qm', 'merge external', external);
  check(false);
});
