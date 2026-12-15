const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { createUsage } = require('./usage');
const { loadMainRuntime } = require('./test-helpers/main-runtime.cjs');

const tick = () => new Promise(resolve => setImmediate(resolve));

function fixture(t) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'gnosi-usage-'));
  t.after(() => fs.rmSync(directory, { recursive: true, force: true }));
  const requests = [];
  const options = {
    directory, version: '4.0.0', platform: 'linux',
    now: () => new Date('2026-12-14T20:00:00Z'),
    dialog: { showMessageBoxSync: () => 1 },
    send: async (url, init) => {
      requests.push({ url, init, body: JSON.parse(init.body) });
      return { ok: true };
    },
  };
  return { directory, options, requests };
}

test('native menu only appears in packaged production', async () => {
  for (const [isPackaged, isDev] of [[false, false], [true, true], [true, false]]) {
    const runtime = loadMainRuntime({ initialize: false, isPackaged, isDev, locale: 'ca' });
    await runtime.readyCallbacks[0]();
    const item = runtime.menu.find(item => item.role === 'help').submenu
      .find(item => item.label === 'Estadístiques d’ús…');
    assert.equal(Boolean(item), isPackaged && !isDev);
  }
});

test('default, declined consent and invalid local state do not send', async t => {
  const { directory, options, requests } = fixture(t);
  fs.writeFileSync(path.join(directory, 'usage-consent-v1.json'), '{"consent":true,"id":"private"}');
  options.dialog.showMessageBoxSync = dialog => {
    assert.equal(dialog.defaultId, dialog.cancelId);
    assert.match(dialog.detail, /90/);
    return dialog.cancelId;
  };
  const usage = createUsage(options);
  for (const locale of ['ca-ES', 'es', 'fr', 'en']) usage.menu(locale).click();
  await usage.report();
  assert.equal(requests.length, 0);
});

test('consent, UTC deduplication, update, active use and revocation', async t => {
  const { directory, options, requests } = fixture(t);
  const usage = createUsage(options);
  usage.menu('ca').click();
  await usage.report();
  await tick();
  const [{ url, init, body }] = requests;
  assert.equal(url, 'https://gnosi-growth-dashboard.gnosi-ismigar-growth.workers.dev/api/usage/gnosi');
  assert.equal(init.redirect, 'error');
  assert.equal(init.credentials, 'omit');
  assert.match(body.id, /^[0-9a-f]{8}-.{4}-4.{3}-[89ab].{3}-.{12}$/);
  assert.deepEqual(body, { id: body.id, version: '4.0.0', kind: 'start', platform: 'linux' });
  await createUsage(options).report();
  assert.equal(requests.length, 1);
  options.version = '4.0.1';
  await createUsage(options).report();
  options.now = () => new Date('2026-12-15T00:00:00Z');
  const next = createUsage(options);
  await next.report();
  assert.deepEqual(requests.map(r => r.body.kind), ['start', 'update', 'active']);
  assert.ok(requests.every(r => r.body.id === body.id));
  next.menu('es').click();
  assert.deepEqual(fs.readdirSync(directory), []);
  await createUsage(options).report();
  assert.equal(requests.length, 3);
  next.menu('fr').click();
  await tick();
  assert.notEqual(requests.at(-1).body.id, body.id);
});

test('revoking aborts an outstanding request and prevents late state recreation', async t => {
  const { directory, options } = fixture(t);
  let signal;
  options.send = async (_, init) => {
    signal = init.signal;
    return { ok: true };
  };
  const usage = createUsage(options);
  usage.menu('en').click();
  usage.menu('en').click();
  assert.equal(signal.aborted, true);
  await tick();
  assert.deepEqual(fs.readdirSync(directory), []);
});

test('failed delivery is throttled and does not lose the enrollment event', async t => {
  const { options } = fixture(t);
  const kinds = [];
  let time = Date.now();
  options.now = () => new Date(time);
  options.send = async (_, init) => {
    kinds.push(JSON.parse(init.body).kind);
    return { ok: kinds.length > 1 };
  };
  const usage = createUsage(options);
  usage.menu('ca').click();
  await tick();
  await usage.report();
  assert.deepEqual(kinds, ['start']);
  time += 3600000;
  await usage.report();
  await usage.report();
  assert.deepEqual(kinds, ['start', 'start']);
});
