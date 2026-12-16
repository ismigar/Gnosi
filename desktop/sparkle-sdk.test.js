const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { createHash } = require('node:crypto');
const test = require('node:test');
const { sdk } = require('./scripts/sparkle-build.cjs');

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi-sdk-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const bytes = Buffer.from('fixture');
  const checksum = createHash('sha256').update(bytes).digest('hex');
  const shared = path.join(root, 'cache', 'sdk');
  const local = path.join(root, 'first', 'sdk');
  return { bytes, options: { shared, local, checksum, offline: true } };
}

test('one verified download provisions separate offline checkouts and repairs corrupt copies', t => {
  const { bytes, options } = fixture(t);
  sdk({ ...options, offline: false, fetch: () => bytes });
  const local = path.join(options.local, '../../second/sdk');
  assert.deepEqual(sdk({ ...options, local }), bytes);
  fs.writeFileSync(options.shared, 'broken');
  assert.deepEqual(sdk(options), bytes);
  fs.writeFileSync(local, 'broken');
  sdk({ ...options, local });
  assert.deepEqual(fs.readFileSync(local), bytes);
});

test('missing offline SDK and corrupt downloads fail without publishing either copy', t => {
  const { options } = fixture(t);
  assert.throws(() => sdk(options), /offline/);
  assert.throws(() => sdk({ ...options, offline: false, fetch: () => Buffer.from('bad') }), /checksum/);
  assert.ok(!fs.existsSync(options.local) && !fs.existsSync(options.shared));
});
