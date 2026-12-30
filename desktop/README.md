# Gnosi Desktop

Electron wraps the React frontend and a bundled FastAPI backend. The canonical
source is this repository; commands below run from its root, not from
`desktop/`. Native browser development remains available without Electron.

## First launch

The packaged application checks the owned backend's `vault_configured` health
field before opening its window. If no Vault is configured, a native folder
dialog lets the user select a container of existing Vaults, an existing single
Vault or a new empty container. Existing immediate child Vaults take precedence
over stray legacy scaffolding at the container root; `Principal` is selected when
present. An empty container selects its future `Principal` child without writing
anything during discovery. Canceling
exits cleanly. The unconfigured backend is stopped before restarting it with
the selected `DIGITAL_BRAIN_VAULT_PATH`.

After successful startup, the desktop saves the active folder path, its container
root and an opaque selection ID in
`GNOSI_DATA_DIR/desktop-vault.json`, outside the application bundle. Subsequent
launches reuse it unless an explicit Vault environment override is supplied.
An unavailable saved folder is never recreated automatically. The selection
does not rewrite the Vault's existing configuration or documents. Before the first
frontend request, preload applies each new selection ID once: it clears only the
old active-library identity, catalog and cookie. Preferences and subsequent
normal switches between libraries survive reopening. Request-time Vault
resolution never recreates unavailable registered directories.

Settings displays the full container path and reuses the native folder dialog.
Existing sibling Vaults are registered without reading their document contents;
removing a registration while retaining its files is remembered locally so it is
not silently re-added at the next launch. The native Help menu's documentation
command opens the localized user guide.

An installed macOS copy can recognize its matching mounted installer and offer
to eject it, optionally moving the DMG to the Trash after successful ejection.
Running directly from the mounted image never triggers that cleanup. The prompt
does not delete Vault data, unrelated images or the installed application.

## Toolchain

Use Node **22.22.2**, pnpm **11.19.0**, Python **3.11** and uv. The desktop pins
Electron **43.4.1**, electron-builder **26.15.3** and ASAR **4.3.0**.
Electron's embedded Node is separate from the workspace Node used for builds.
Windows packaging also requires Bash (for example from Git for Windows) on
the build process PATH, because the Python bundle script is a shell script.

```bash
pnpm install --frozen-lockfile
uv sync --frozen
pnpm --filter @gnosi/desktop install:runtime
```

The explicit last command installs the pinned Electron binary. Do not enable
all dependency install scripts to repair a missing binary. Normal Electron CLI
startup can also download a missing runtime; the isolated smoke launchers
instead stop with installation guidance. These setup commands may download
dependencies, but do not constitute platform acceptance.

## Development: choose one backend owner

For native browser development, `pnpm dev` starts both FastAPI on 5002 and Vite
on 5173. Electron development is different: it starts its own FastAPI child and
expects Vite to be running independently.

For Electron development on macOS/Linux, use two terminals after setup:

```bash
# Terminal 1: the HTTP origin accepted by Electron's development sender guard
VITE_DEV_HTTPS=false pnpm dev:frontend
```

```bash
# Terminal 2: supply the synchronized Python environment to the Electron child
uv run --frozen --no-sync pnpm desktop:dev
```

In PowerShell, set `$env:VITE_DEV_HTTPS = 'false'` before `pnpm dev:frontend`
instead of using the POSIX environment prefix. The second command is unchanged.

Do not also run `pnpm dev` or `pnpm dev:backend`: Electron does not adopt an
existing backend on 5002. Its development uvicorn child does not use reload.
Vite must serve `http://localhost:5173`; an HTTPS Word add-in session is a
different configuration and is not accepted as that trusted desktop origin.

Normal desktop startup uses the real existing profile. Close older Gnosi
instances and retain verified backups before an upgrade. Use the isolated
smoke commands below for synthetic QA, not the production entry point.

## Build local artifacts

Build the renderer first, then package on the actual target platform:

```bash
pnpm build:frontend
pnpm package:desktop
```

The frontend's default asset base is `/`, shared with web hosting. The standard
`app://gnosi` protocol serves those root-relative assets and returns the SPA
entry for nested application routes. Do not set `VITE_BASE_PATH=./` for desktop:
that makes reloads resolve assets relative to the current route. Custom asset
prefixes are not router basenames. The config and protocol regression tests do
not replace actual platform installation and upgrade validation.

For explicit platform builds, use one matching command:

```bash
pnpm --filter @gnosi/desktop build:mac
pnpm --filter @gnosi/desktop build:linux
pnpm --filter @gnosi/desktop build:win
```

These commands each build Python once, then invoke electron-builder with
`--publish never`. The root `build:desktop` alias uses the same nonpublishing
generic build. They do not create a tag, upload a release or prove an update.

`desktop/build-python.sh` requires Python 3.11 exactly, selected through
`GNOSI_PYTHON_CMD` or `python3.11`. It consumes the frozen `uv.lock` and the
`desktop` dependency group in a unique temporary environment, validates
PyInstaller resources and the result, then runs the isolated packaged-backend
smoke. Do not install a second requirements tree or substitute global PyInstaller.

Generated outputs are `desktop/python-build/`, `desktop/dist-python/`
and `desktop/dist/`. Packaging replaces regenerable build outputs; keep
user data and recovery archives outside those paths.

| Configured target | Required host architecture | Artifacts |
| --- | --- | --- |
| macOS arm64 | macOS ARM64 | `Gnosi-<version>-arm64.dmg` and ZIP |
| macOS x64 | macOS X64 | `Gnosi-<version>-x64.dmg` and ZIP |
| Linux arm64 | Linux ARM64 | `Gnosi-<version>-arm64.AppImage` and DEB |
| Windows x64 | Windows X64 | `Gnosi-<version>-Setup.exe` |

Use a native backend for each target; a cross-architecture Electron shell does
not make the frozen Python executable portable. The workflow also preserves
blockmaps and `latest-mac.yml`, `latest-linux-arm64.yml` or `latest.yml`.
Configured targets are not evidence of successful installation or upgrade.

## Release preparation is not publication

For repeatable local collection, resumable publication and verified automatic
cleanup, use the [release session procedure](RELEASING.md). Its explicit
`publish` command is separate from immutable packaging and the candidate-only
workflow, and requires complete CI plus fresh/upgrade installation acceptance.

Release work uses three explicit modes. `desktop/release.sh prepare <version>`
requires a clean tree, synchronizes only the four reviewed version fields, marks
the catalog entry as unpublished (`prerelease` without `downloadUrl`) and renders
the changelog. It snapshots every owned input and restores all of them if a
later preparation check fails. Both locks must remain byte-identical.

Commit and review that preparation before running
`desktop/release.sh package <version>`. Packaging again requires a clean tree,
checks versions and unpublished metadata without writing them, installs only
from the frozen pnpm lock in offline mode and propagates frozen/offline mode to
the uv-backed platform build. Prewarm the locked pnpm/uv and Electron caches in
a separate provisioning step; packaging fails rather than resolving or
downloading a missing dependency. The build must leave both locks and the
tracked source tree unchanged.

The tagged source intentionally remains a release candidate. After the same
tag and all four grouped platform artifacts have been verified and the public
release URL actually exists, run
`desktop/release.sh promote <version> <verified-groups> <published-url>` from
that tagged commit. Promotion revalidates every artifact group and then changes
only the catalog and generated changelog to `stable`, adding the exact versioned
GitHub URL. Review and commit this post-publication metadata diff separately.
Immutable packaging never performs that promotion, creates a tag or publishes.

`release-version.js` is the shared release-version boundary for updater policy
and artifact validation. It uses the SemVer implementation locked with
`electron-updater`, accepts canonical build metadata, and rejects surrounding
whitespace, `v` prefixes and invalid or non-canonical versions. Do not add a
second parser in packaging or update code.

The optional **Build Release Candidate** workflow runs only after an explicit
manual dispatch; pushing a version tag never starts hosted Actions. It checks
tag/commit identity
before any project install and requires the tag version to match the root,
frontend, desktop and Python manifests. It then runs the shared CI before
building the four target groups. Its collector verifies
versions, manifest references and SHA-512 hashes before combining macOS update
metadata and generating indexes and notes. The final Actions artifact is named
`candidate-<tag>-<sha>-<attempt>` and retained for five days.

Marketplace generation is fail-closed: the CI signing key must correspond to
the bundled `gnosi-official` public key, and both plugin and Vault-template
indexes are always generated. Before upload, an independent verifier checks
detached index signatures, package signatures, SHA-256 hashes, exact announced
ZIP sets and nonempty release notes. The workflow remains read-only and does
not publish the candidate.

The workflow has read-only repository permissions. It does not publish or modify
GitHub releases or public updater channels. Candidate artifacts must not contain
credentials or user data and are not confidential storage.

The final zero-hosted-budget release path builds and verifies every platform
artifact on the maintainer's local machines, then publishes those exact artifacts
separately. Do not dispatch this optional hosted workflow unless its runner budget
has been approved explicitly.

Public distribution remains disabled until the complete native, Docker,
installer and real 2.x upgrade matrix is accepted and a separate publication
path is reviewed. A green build or a candidate artifact is not permission to
publish Gnosi 3.0.0. Existing public releases remain untouched.

## Free macOS updates with Sparkle

The generic desktop build and `build:mac` use
`electron-builder.macos-sparkle.cjs`. They compile Gnosi's small Objective-C
bridge against the pinned official Sparkle **2.9.4** SDK, then package ad-hoc
signed apps. No Apple Developer subscription is needed for this update route.
The existing Koffi runtime calls the bridge; no additional npm dependency or
third-party Electron bridge is installed.

On macOS, the signing test and builds automatically provision the SDK on
first use. Each checkout reuses the verified archive in `~/Library/Caches/Gnosi`.
The test extracts only the signer into a temporary directory. Missing or invalid
downloads fail the test. Set `GNOSI_SPARKLE_OFFLINE=1` to forbid downloads.
To prewarm the cache before offline release packaging:

```bash
pnpm --filter @gnosi/desktop install:sparkle
pnpm --filter @gnosi/desktop build:mac -- --arm64
```

Use `--x64` on the Intel builder, with its matching frozen Python backend. The
bridge is compiled for both CPU architectures. Sparkle builds require macOS 12
or later. The installed application's Info.plist contains its architecture's
GitHub Releases feed and the public key from `sparkle-config.json`.

The private Ed25519 key is stored in the macOS Keychain under the account
`gnosi-release-updates`. The `native-build/bin/generate_keys --account
 gnosi-release-updates -p` command prints only its public half. Preserve this key
in a secure backup: ad-hoc distributions cannot use Apple's identity to recover
from losing it. Never commit or send a private key through chat. On another
release builder, provision the same key through the supported Sparkle Keychain
import workflow. The optional CI uses the `GNOSI_SPARKLE_PRIVATE_KEY` secret,
passed directly to the signing tool through standard input. It never writes
that secret into the workspace or command arguments.

After ZIP creation, the build signs both the update archive and its architecture
feed (`appcast-arm64.xml` or `appcast-x64.xml`). It independently verifies the
feed against the checked-in public key and the archive's size and SHA-512 before
returning it as an artifact. The collector preserves these feeds and verifies
them again before candidate upload. Publish the exact feeds alongside the ZIPs
only as part of an approved release; the stable URL uses GitHub's latest public
release. Candidates are not announced automatically. SDK provisioning and
packaging never publish or dispatch hosted jobs.

Sparkle verifies signed feeds indefinitely and verifies update archives before
extracting them. Gnosi holds the download continuation until the Update button
is clicked, forwards byte progress, then holds the install continuation until
the Python backend stops. The verified update replaces the application and
relaunches it. Check failures, rejected archives and cancelled installations
remain retryable. The app does not fetch release notes inside Sparkle; the
Control Center version link opens the public website.

Run the isolated native acceptance checks on macOS after `build:sparkle`:

```bash
node desktop/scripts/smoke-sparkle.cjs
node desktop/scripts/smoke-sparkle.cjs --tamper
```

These checks use temporary Electron bundles, temporary profiles and ephemeral
keys served over loopback. They verify real replacement/relaunch, no download
before the click, and rejection of a modified archive. They do not replace
installed Gnosi or exercise its production data. Full Gnosi installation and
real 2.x upgrades on every supported OS remain part of release acceptance.
Existing installations need one manual update to introduce the Sparkle bridge;
subsequent compatible releases use it automatically. macOS may still require
user approval to open a downloaded app without Apple's notarization.

`build:mac:unsigned` retains the local package without Sparkle.
`build:mac:developer-id` retains the optional Apple-signed/notarized path, whose
preflight requires Developer ID credentials; it is not the default build.

## Updates

Production queries the existing public releases after successful startup and
rechecks every six hours while idle, without interrupting an update in progress.
Development disables update checks. `autoDownload` and `autoInstallOnAppQuit`
remain false. A compact button at the lower left announces an available update;
clicking it authorizes download, replacement and automatic restart. The button
shows the real downloaded percentage, then the restart state. The main process
owns this flow across windows and renderer reloads, suppresses duplicate actions,
and allows retry after a failed user download. The backend is stopped before
launching the installer; Windows uses silent installation and explicitly relaunches.

macOS uses Sparkle when its packaged bridge initializes. A missing bridge
retains the DMG fallback for ad-hoc installations (Developer ID installations
can still use Squirrel). Windows uses the existing NSIS updater with silent
replacement and relaunch. Linux AppImage replaces its installed file; DEB uses
the system package manager and may request administrator authorization. DEB
publishing metadata explicitly includes the DEB in the update channel. Unsupported
Linux package formats are not claimed to support this flow. Windows may show
SmartScreen warnings, and Smart App Control or managed-device policy may block
unsigned installers. No operating-system security protection is disabled.

Clicking the Control Center version opens the localized public history at
`https://ismigar.github.io/changelog[.ca|.es].html#v<version>` in the external browser.
Background checks and version changes never open release history. The Pages site
uses Gnosi's localized catalog and the published GitHub releases, with a static
snapshot when offline. Unpublished 3.0 candidates are not announced there.

## Architecture

### Renderer IPC boundary

`ipc-contract.d.ts` defines the data-only desktop API shared with the frontend.
The standalone CommonJS preload is checked with strict TypeScript/JSDoc; it does
not import local runtime modules, so it remains compatible with sandboxed
preloads. Run `pnpm --filter @gnosi/desktop typecheck:ipc` from the repository
root, and `pnpm test:desktop` for the transport and packaging contracts.

Each method owns one explicit IPC channel. Response decoders reject malformed
values; IPC failures remain rejected promises. Update callbacks receive only the
update state, and settings callbacks receive no arguments—never Electron event
objects or `event.sender`. Both subscription methods return an idempotent
disposer for that subscription. The existing channel-wide removal methods remain
available to older consumers. The renderer declaration still accepts partial
bridges for web-only operation and earlier desktop hosts.

The update contract includes `checking` and `not-available`; these background
states do not display an update prompt. The bridge tests use a fake host and never
download/install an update or fill an external form. Passing these tests does not
replace the real Electron and platform packaging acceptance matrix.

All eight main-process IPC handlers validate the sender before reading data or
performing an action. Only the current top-level frame of a live, registered
main window is accepted: `http://localhost:5173` in development or `app://gnosi`
when packaged. Child frames, detached frames, other windows and lookalike origins
are rejected. Main windows retain sandboxing and cannot navigate or redirect
outside that origin; HTTP(S) links opened in a new window use the external
browser. The application protocol also rejects other authorities before touching
the backend or bundled assets. Form windows have no preload bridge and cannot
request privileged IPC actions.

The form filler accepts only a credential-free HTTPS start URL and pins its
exact origin before loading. Navigation and redirect guards are installed
before `loadURL`; any cleartext or cross-origin destination is blocked. The
actual final `webContents` URL is checked again immediately before each
synthetic profile injection, so a redirect cannot receive profile bytes.

Seven handlers are extracted into the checked contract module; the form-filler
handler remains in main.js. Sender validation across all eight does not mean
that the entire main process is strictly typed.

### Isolated native IPC smoke test

Run `pnpm --filter @gnosi/desktop test:ipc:smoke` in a graphical desktop session.
It executes the installed Electron runtime with the real preload and sender
guard, not the production application entry point. It uses fresh temporary
application/session directories, blocks remote requests, and never starts the
backend, updater or form filler. It verifies request responses, event payloads,
subscription disposal, Node isolation and rejection of an unregistered window.

The command also exercises the native no-replace adapter on opaque fixture
bytes before opening its browser session. To test the same fixture inside ASAR,
run `node desktop/scripts/smoke-ipc-asar.cjs /absolute/path/to/Electron` from the
repository root. This launcher requires an installed executable and never
downloads one or starts the production application.

The command exits within 30 seconds, closes its own windows, and prints the
temporary directory containing `report.json` and `trusted-window.png`. An
`Untrusted IPC sender` log is expected for the deliberately rejected window.
The displayed release-candidate version is fictitious test data, not an app
version bump. Check the runtime version in the report: a pass on Electron 28
does not certify Electron 43, production startup, data migration, packaging or
automatic updates. The production handlers are additionally exercised with
operational doubles by `pnpm test:desktop`.

### Profile preservation and recovery

Chromium 150 only migrates cookie schema 23 → 24; it deletes/recreates older
cookie databases, including schema 19 used by Electron 28. Before opening
Chromium, Gnosi therefore validates all default and persistent-partition stores
and structurally converts known schemas 19–22 to 23. Chromium then performs its
supported 23 → 24 step. Unknown, corrupt, unresolved or custom encrypted stores
stop startup. Standard Gnosi bundles have Chromium cookie encryption disabled;
an encrypted store needs its original encryption-enabled runtime, not guessed
keys or a plaintext fallback. Do not delete `Cookies`, stamp its version metadata,
or launch a newer runtime directly against an unconverted old profile.
See the upstream [cookie migration cases](https://github.com/chromium/chromium/blob/150.0.7871.224/net/extras/sqlite/sqlite_persistent_cookie_store.cc#L1062-L1145)
and [older-schema reset](https://github.com/chromium/chromium/blob/150.0.7871.224/net/extras/sqlite/sqlite_persistent_store_backend_base.cc#L196-L208).

The conversion uses a staging copy of **only the cookie database**, checks its
full integrity, schema, record count and byte-aware projected record digest, then
activates it through atomic no-replace moves. The exact original file is retained
at `.Cookies.gnosi-cookie-recovery/original.sqlite`, beside `Cookies`, with private
intent/prepared/completed journals. No complete profile copy is made. Obsolete
SameParty data stays in that original archive; the active schema follows
Chromium's field removal. Key-normalization collisions abort instead of replacing
a cookie. Interrupted staging attempts are retained for diagnosis; only verified
states resume automatically. Keep recovery files until the upgrade is accepted.

The explicit `rollbackCookieStore` recovery helper requires all clients stopped
and a completed forward migration. It preserves the current/newer cookies as
`rollback.current.sqlite`, restores a verified copy of the original through its
own durable journals, and prevents automatic remigration by Electron 43. Finish
an interrupted rollback with the same helper, then use the previous Gnosi version.
Do not remove rollback journals to force a retry or overwrite newer cookies.
Pending forward activation must first be resumed to verified completion.

Close every older Gnosi instance before upgrading. Startup obtains a
single-instance lock before opening the backend, updater or browser session.
The pnpm package rename does not change the legacy `gnosi` runtime profile name;
explicit profile/session paths are retained. Packaged data overrides are selected
in order: `GNOSI_DATA_DIR`, `GNOSI_LOCAL_DATA`, `LOCAL_DATA_DIR`, then the existing
Electron user-data path. This compatibility fallback does not relocate an older
installation to a new platform default.

Electron 32 introduced cleanup of the obsolete `databases` directory under the
Chromium profile. Before opening a session, Gnosi saves that directory as opaque
data under `.<profile-name>.gnosi-electron-recovery/databases.saved`, beside the
profile. Cookies, localStorage, IndexedDB and Gnosi application-data siblings stay
in place. Separate user-data and session-data profiles are both checked. No whole
profile copy or SQLite rewrite is performed by this protection.

The recovery directory is created privately, with an exclusive intent journal
and a completion journal. An atomic operating-system **no-replace** rename keeps
the directory identity and contents; an existing destination is never replaced,
even if it appears during the operation. The narrow native adapter uses Koffi's
pinned, prebuilt Node-API modules. Its source-build hook is disabled. Linux
desktop builds require glibc and a filesystem supporting `RENAME_NOREPLACE`;
unsupported primitives fail closed without a copy/delete fallback.

On a conflict, malformed journal, missing native module, overlapping configured
data path or I/O failure, startup shows an error and exits before opening the
backend or renderer. Leave the profile and recovery directory intact. A complete
intent journal plus the matching original or saved directory can resume on the
next start. For ambiguous or truncated journals, stop all clients and inspect both
locations before recovery; do not delete a journal or overwrite either directory
to force startup. Never restore `databases.saved` under the vulnerable `databases`
name while running newer Electron. Keep the saved tree for explicit recovery;
Gnosi does not remove it automatically. This preserves legacy bytes, not the
removed Chromium WebSQL feature itself.

For an isolated persistence check, run
`pnpm --filter @gnosi/desktop test:profile:smoke` before replacing Electron 28.
After upgrading, pass the previous and target Electron executable paths as the
two arguments to that command. It runs old → target → target against a fresh
temporary profile, checking a synthetic mail draft, chat, three cookies and application
data sentinel, and saves reports/screenshots. The seed runtime must be older than
Electron 32. Test-only mock keychain settings prevent access to real credentials;
this check does not certify production OS-secret-store migration, real database
integrity, other platforms or packaged release acceptance.

Add `--asar` after the two executable paths to run the target probe from an ASAR4
archive containing the real profile helpers and host-native prebuild. This is an
isolated packaging-boundary fixture, not a full installer or backend bundle.
Missing local runtimes fail with installation guidance, without downloading.
The migration check compares cookie values, domain/host-only scope, path,
HttpOnly/Secure/SameSite flags and expiration across both target starts. A failure
at the safety gate is not a successful migration. Passing this fixture does not
replace the native installer, real data or four-platform release matrix.


## Source and generated resources

- `desktop/main.js`: main process, protocol and remaining form-filler handler.
- `desktop/preload.js`, `ipc-contract.d.ts`, `ipc-security.js` and
  `ipc-handlers.js`: renderer bridge, contracts and sender validation.
- `desktop/backend-process.js` and `backend-launch.js`: owned startup/readiness
  and packaged executable/data selection.
- `desktop/profile-startup.js`, profile/cookie helpers: preservation and recovery.
- `desktop/electron-builder.yml`, `build-python.sh` and `scripts/`:
  packaging configuration and resource/acceptance checks.
- `desktop/assets/`: reviewed distribution resources; generated installers do
  not belong here.
- `frontend/public/favicon.svg`: canonical application mark. The icon generator
  derives desktop resources; do not edit a packaged app to change branding.

The frozen backend bundles its locked runtime dependencies and reviewed
resources. End users do not need system Python, but provider credentials,
data access and platform-specific facilities still require their own setup.
Bundling dependencies is not a guarantee that every integration works offline.

## Troubleshooting and acceptance

| Symptom | Check | Preserve |
| --- | --- | --- |
| Blank development window | Vite HTTP localhost:5173, Python environment, backend startup diagnostics | Existing profile and data; do not start a competing backend |
| Startup protection error | Reported profile/recovery paths and journal state with all clients stopped | Original and recovery files; never delete journals to force startup |
| Missing packaged backend | PyInstaller output and final resource validation | Previous installer and verified backup; no system-Python fallback |
| Update failure | Actual release tag, architecture, manifest hashes and installation policy | Current installation/profile until recovery is verified |
| Python build fails | Python 3.11, uv lock, interpreter ABI and build logs | Existing good package; do not use Python 3.10 or an arbitrary newer version |

Main-process diagnostics use the launching process output; packaged-backend
output is forwarded there. Updater diagnostics use electron-log. Locate the
actual log for the running profile rather than assuming historical
`Cervell Digital` log directories.

From the repository root, run `pnpm test:desktop` and
`pnpm --filter @gnosi/desktop typecheck:ipc`, plus the isolated probes above
in a supported graphical environment. Review their reports/screenshots and
exit status. Do not confuse mock-host/source checks with a tested installer.

The [engineering desktop guide](https://gnosi.temenosismael.org/Gnosi/engineering/domains/desktop-clients/)
documents runtime boundaries, companion clients and the acceptance matrix.
Every supported platform still requires actual installation, first launch,
profile/data preservation, update and recovery evidence. Docker runtime and
authenticated browser acceptance are separate requirements.


## macOS installation and first launch (free distribution)

Open the DMG, drag Gnosi to Applications, then eject the Gnosi disk in Finder.
The Gnosi disk icon on the desktop is the mounted installer volume and disappears
when ejected; the macOS installer does not create a desktop shortcut. Start the
installed app from Applications. The installer has a 540 × 320 window with the
app and Applications icons on a plain background.

The free build is ad-hoc signed and is not notarized by Apple. Sparkle signatures
verify updates but do not establish Gatekeeper trust. macOS can therefore require
explicit approval on first launch. For the specific unidentified-developer or
unverified-app warning, use System Settings → Privacy & Security → Open Anyway
for the downloaded Gnosi app after attempting to open it. Do not apply this to a
warning identifying malware or a damaged bundle; report the exact warning instead.
No global security setting or quarantine removal is required by these instructions.
See [Apple's guidance](https://support.apple.com/en-us/102445).

The installed app chooses a private loopback port and passes it to its owned
Python child. An existing native backend on 5002 remains untouched. Readiness
still requires the child's identity, and HTTP proxying and WebSocket discovery
use the selected port. The acceptance smoke deliberately supplies a conflicting
configured port to test this same parent-to-child contract.

Icons are rasterized from the font-independent paths in
`frontend/public/favicon.svg` directly into `desktop/assets/`; the generator
never reconstructs the glyph using a platform font.


## Local component installation retention

Local development installations that replace bundled components must finish with
`desktop/scripts/local_install_retention.py`; this is separate from the released
DMG/Sparkle updater. A successful install keeps one compressed rollback archive. The declared component set can include the frontend, Python backend, native file helper, Web Publishing extension and desktop shell. Original signature metadata remains inventory-bound even when the desktop shell is preserved.
The helper verifies its SHA-256 and the complete original archive inventory before
retiring recognized redundant installation payloads. It never deletes the installed
app, application profiles, Vaults, databases, source, logs or verification evidence.

The installer must retain `backup-result.json`, `original-inventory.json` and
`installation-result.json` in its direct `<run>/install/` directory. Complete the
real native startup/signature/component verification, then write
`install/native-verification.json` bound to that installed source and manifest:

```json
{
  "status": "passed",
  "source_commit": "<installed source commit>",
  "app": "<absolute installed application path>",
  "manifest_sha256": "<SHA-256 of the current reconciled-build.json bytes>",
  "installation_manifest_sha256": "<manifest_sha256 from installation-result.json>",
  "signature_verified": true,
  "components_verified": true,
  "native_startup_verified": true
}
```

These fields record actual checks; do not infer native success from a build or
HTTP response alone. Preserve the original installation receipt. A changed source,
manifest, corrupt archive, missing native receipt or busy installation lock stops
finalization. Failed/incomplete or unknown historical installations are preserved
and reported rather than assumed disposable.

Run the finalizer from the repository root after the native checks. Supply the
same explicit Gauntlet root, run and application used by the installer. Preview:

```bash
python3 desktop/scripts/local_install_retention.py finalize \
  --root /absolute/repository/.tmp/gauntlet \
  --run /absolute/repository/.tmp/gauntlet/current-run \
  --app /Applications/Gnosi.app
```

Review the reported paths, then repeat with `--apply`. Repeated finalization is
safe. Deletion is restricted to recognized successful older compressed backups
and recognized derived `stage`, `rollback-components` and `rollback-signature`
directories. Retain incomplete recovery material until its installation outcome
has been resolved. The shared lock is `/private/tmp/gnosi-desktop-install.lock`.
Candidates are moved atomically into a private installer quarantine before the
final content checks and deletion. A replacement at an original path is preserved.
Unexpected or interrupted quarantine contents are retained for investigation;
never sweep these directories blindly. All installers must honor the shared lock;
this helper is not a security boundary against arbitrary code running as the same
user. Do not run an independent recursive cache or backup purge around this procedure.

A previous branch can fall outside the manifest ancestry. Ordinary finalization
also recognizes an earlier applied retention receipt for the same archive path
and SHA-256, with native success for the same application. Newer backups remain
protected. Keep using the normal dry run and review before applying.

For reviewed historical leftovers only, supply `--superseded review.json`
to both invocations. This replaces ordinary older-run discovery with an explicit
list. The JSON object contains `retain` (current rollback SHA-256) and `archives`
(mapping from Gauntlet-root-relative archive path to `sha256` and `kind`).
Use `backup` for a recorded archive or `alternate` for a second receipt named
`unverified-backup-result.json`. Both require complete content verification.
A pre-swap backup without installation results additionally requires
`successor`, a later natively verified run starting from the identical inventory
whose predecessor belongs to the installed history. For a truncated earlier
`*-rollback.tar.gz`, `fragment` requires a subsequent successful replacement
receipt and a matching inventory for all complete members before gzip EOF.
Inspect the fragment and pin its digest independently. Never infer a successful
installation from a fragment. Migration preserves the original finalization
receipt and writes a separate review-bound record. Re-inventory after use.

## Local macOS temporary files

PyInstaller's intermediate collection lives inside the build's disposable
environment. The verified bundle in `desktop/dist-python` remains available to
Electron after the build.

For a developer Mac with the checkout at `~/Projectes/Gnosi`, run
`python3.11 -I desktop/scripts/local_temp_retention.py` for a dry run. The same
command with `--apply` can run daily as a user LaunchAgent from an independent
copy of the script. It takes the installer lock and checks local process activity
before deletion. It leaves registered preview records, logs, captures, release
history, install stages, rollback archives and packaged installers in place.

Only inactive generated web output (public and empty work directories) is
eligible one day after preview expiry. Interrupted previews need a matching
service descriptor and three days of inactivity. Old backend and frontend
build outputs must be Git-ignored, untracked and inactive for three days.
Only the main checkout and its registered worktrees in `.tmp/worktrees`
or `~/.codex/worktrees/*/Gnosi` participate. Rebuild before packaging again.
The separate installation retention procedure above still applies.
