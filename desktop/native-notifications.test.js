const assert = require('node:assert/strict');
const EventEmitter = require('node:events');
const test = require('node:test');

const {
  createNotificationBridge,
  createTrayController,
  parseSseBuffer,
} = require('./native-notifications');

class FakeNotification extends EventEmitter {
  constructor(options) {
    super();
    this.options = options;
    this.shown = false;
    FakeNotification.instances.push(this);
  }
  show() {
    this.shown = true;
  }
}
FakeNotification.isSupported = () => true;
FakeNotification.instances = [];

test('parseSseBuffer extracts complete events and keeps partial frames', () => {
  const events = [];
  const remainder = parseSseBuffer(
    'event: ready\ndata: {"ok":true}\n\nevent: notification\ndata: {"title":"Hi"}\n\nevent: partial\ndata: {"x":',
    evt => events.push(evt),
  );
  assert.deepEqual(events, [
    { name: 'ready', data: '{"ok":true}' },
    { name: 'notification', data: '{"title":"Hi"}' },
  ]);
  assert.equal(remainder, 'event: partial\ndata: {"x":');
});

test('notification bridge displays OS popup and deep-links on click', () => {
  FakeNotification.instances = [];
  let focused = 0;
  const navigated = [];
  let latestSettings = null;

  const bridge = createNotificationBridge({
    getBackendURL: () => 'http://127.0.0.1:5002',
    NotificationClass: FakeNotification,
    isAnyWindowFocused: () => false,
    focusOrOpenWindow: () => { focused += 1; },
    sendNavigateTarget: payload => navigated.push(payload),
    onSettingsUpdate: settings => { latestSettings = settings; },
  });

  bridge.handleSseFrame({
    name: 'ready',
    data: JSON.stringify({ settings: { tray_on_close: true } }),
  });
  assert.deepEqual(latestSettings, { tray_on_close: true });

  // deliver_os=false is ignored for OS popups
  assert.equal(bridge.showNativeNotification({ title: 'Log', message: 'Quiet', deliver_os: false }), false);
  assert.equal(FakeNotification.instances.length, 0);

  // deliver_os=true shows native notification and routes click
  assert.equal(bridge.showNativeNotification({
    id: 'n-1',
    category: 'calendar',
    title: 'Meeting in 10 min',
    message: 'Standup',
    deliver_os: true,
    silent: true,
    action_target: { view: 'calendar', event_id: 'ev-42' },
  }), true);
  assert.equal(FakeNotification.instances.length, 1);
  assert.equal(FakeNotification.instances[0].shown, true);
  assert.equal(FakeNotification.instances[0].options.silent, true);

  FakeNotification.instances[0].emit('click');
  assert.equal(focused, 1);
  assert.deepEqual(navigated, [
    { id: 'n-1', category: 'calendar', actionTarget: { view: 'calendar', event_id: 'ev-42' } },
  ]);
});

test('notification bridge suppresses only_when_unfocused popups when a window is focused', () => {
  FakeNotification.instances = [];
  const bridge = createNotificationBridge({
    getBackendURL: () => 'http://127.0.0.1:5002',
    NotificationClass: FakeNotification,
    isAnyWindowFocused: () => true,
    focusOrOpenWindow: () => {},
    sendNavigateTarget: () => {},
  });

  assert.equal(bridge.showNativeNotification({
    title: 'Agent done',
    message: 'Ready',
    deliver_os: true,
    only_when_unfocused: true,
  }), false);
  assert.equal(FakeNotification.instances.length, 0);
});

test('tray controller keeps Windows/Linux alive on close only when enabled', () => {
  let created = 0;
  let destroyed = 0;
  class FakeTray extends EventEmitter {
    constructor() {
      super();
      created += 1;
    }
    setToolTip() {}
    setContextMenu() {}
    destroy() { destroyed += 1; }
  }
  const winTray = createTrayController({
    platform: 'win32',
    TrayClass: FakeTray,
    MenuClass: { buildFromTemplate: items => items },
    nativeImageModule: { createFromPath: p => p },
    iconPath: '/tmp/icon.png',
    openOrFocusWindow: () => {},
    quitApp: () => {},
  });

  assert.equal(winTray.shouldKeepRunningOnWindowClose(), false);
  winTray.setEnabled(true);
  assert.equal(created, 1);
  assert.equal(winTray.shouldKeepRunningOnWindowClose(), true);
  winTray.setEnabled(false);
  assert.equal(destroyed, 1);
  assert.equal(winTray.shouldKeepRunningOnWindowClose(), false);
});

test('native notification failure uses macOS fallback once and passes text as arguments', () => {
  for (const [platform, expectedCalls] of [['darwin', 1], ['linux', 0], ['win32', 0]]) {
    FakeNotification.instances = [];
    const calls = [];
    const bridge = createNotificationBridge({
      getBackendURL: () => 'http://127.0.0.1:5002',
      NotificationClass: FakeNotification,
      isAnyWindowFocused: () => false,
      focusOrOpenWindow: () => assert.fail('failure must not focus the window'),
      sendNavigateTarget: () => assert.fail('failure must not navigate'),
      platform,
      runMacNotification: (args, callback) => { calls.push(args); callback(null); },
    });
    const body = 'Literal "quoted" body\nwith Unicode: à';
    assert.equal(bridge.showNativeNotification({
      title: 'Gnosi', message: body, deliver_os: true, silent: true,
    }), true);
    assert.equal(calls.length, 0);
    FakeNotification.instances[0].emit('failed');
    FakeNotification.instances[0].emit('failed');
    assert.equal(calls.length, expectedCalls);
    if (expectedCalls) {
      assert.equal(calls[0][0], '-e');
      assert.ok(!calls[0][1].includes(body));
      assert.deepEqual(calls[0].slice(2), ['--', 'Gnosi', body, 'silent']);
    }
  }
});
