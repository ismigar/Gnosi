const { execFileSync } = require('node:child_process');

// pnpm 11 does not export command-line --config.offline to lifecycle
// scripts. On POSIX, check just the enclosing pnpm/shell launchers. Never
// record command lines. GNOSI_VERIFY_ONLY works without process inspection.
function offline() {
  const env = process.env;
  if (env.GNOSI_VERIFY_ONLY === '1' || [env.npm_config_offline, env.pnpm_config_offline,
    env.PNPM_CONFIG_OFFLINE].includes('true')) return true;
  if (!env.npm_config_user_agent?.startsWith('pnpm/') || process.platform === 'win32') return false;
  let pid = process.ppid;
  for (let hop = 0; hop < 6 && pid > 1; hop++) {
    let line;
    try {
      line = execFileSync('/bin/ps', ['-ww', '-p', String(pid), '-o', 'ppid=,command='],
        { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim();
    } catch { break; }
    const [parent, ...args] = line.split(/\s+/);
    pid = Number(parent);
    if (/(^|\/)(ba)?sh$/.test(args[0])) continue;
    if (args.includes('--test') && /(^|\/)node$/.test(args[0])) continue;
    if (!args.slice(0, 3).some(arg => /(^|\/)pnpm(\.[cm]?js)?$/.test(arg))) break;
    if (args.some(arg => /^--(config\.)?offline(=true)?$/.test(arg))) return true;
  }
  return false;
}

module.exports = offline;
