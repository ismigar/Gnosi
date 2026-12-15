const { execFileSync } = require('node:child_process');

// Playwright resolves both Chromium and its separate headless shell from the
// locked package, respecting PLAYWRIGHT_BROWSERS_PATH and existing downloads.
const args = process.argv.slice(2);
const discovery = args.some(arg => ['--list', '--help', '-h', '--version'].includes(arg));
if (!discovery && !require('../../scripts/runtime/offline.cjs')()) {
  execFileSync(process.execPath, [require.resolve('@playwright/test/cli'), 'install', 'chromium'], {
    stdio: 'inherit', env: { ...process.env, PLAYWRIGHT_SKIP_BROWSER_GC: '1' },
  });
}

// Forward the original arguments to the installed Playwright CLI. With no
// arguments this is just a cache warm-up for setup and browser acceptance.
if (args[0] === 'test') require('@playwright/test/cli');
