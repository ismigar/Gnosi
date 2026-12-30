# Contributing to Gnosi

Thanks for your interest in improving Gnosi! This guide covers how to get a development environment running, the conventions we follow, and how to get a change merged.

Gnosi is **free software under the AGPL-3.0-or-later**. By contributing, you agree that your contributions are licensed under the same terms (see [License](#license)).

## Ways to contribute

- **Report bugs** — open an issue with steps to reproduce, what you expected, and what happened. Include your OS, whether you run via Docker or locally, and the relevant logs.
- **Propose features** — open an issue describing the problem you're trying to solve before writing code. Gnosi is local-first and privacy-respecting; features that phone home or assume a central server are usually out of scope.
- **Improve docs** — fixes to the README, [ARCHITECTURE.md](ARCHITECTURE.md),
  [engineering portal](docs/engineering/index.md), or this guide are very welcome.
- **Send a pull request** — see [Commit & pull request process](#commit--pull-request-process) below.

## Repository layout

Gnosi is the repository root. The release workflow and desktop build consume this tree directly.

```
Gnosi/
├── backend/      # FastAPI app: api/ (routes), services/ (logic), models/, agent/, scheduler/
├── frontend/     # React + Vite SPA (BlockNote editor, Sigma.js graph)
├── pipeline/     # Python "skills" — analysis, integrations, idempotent scripts
├── desktop/      # Electron desktop wrapper and distribution assets
├── extensions/   # Connectors, office add-ins, web clipper and examples
├── scripts/      # Operational scripts
└── tests/e2e/    # Consolidated Playwright end-to-end tests
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for how the pieces fit together and where to add new things.

The detailed [engineering portal](docs/engineering/index.md) connects product
domains to source, API operations, relational models, configuration, and tests.
When a change alters one of those contracts, update the reviewed guide and run:

```bash
uv run python pipeline/skills/technical_documentation/scripts/generate.py
uv run python pipeline/skills/technical_documentation/scripts/generate.py --check
uv run python pipeline/skills/technical_documentation/scripts/validate.py
pnpm docs:build
```

## Development setup

### Prerequisites

- **Python 3.11** and **uv**
- **Node.js 22.22.2** and **pnpm 11.19.0**
- **(Optional) Docker** — an all-in-one alternative that bundles backend, frontend, and the Zotero translation-server.

### First-time setup (fresh clone)

Run `bash scripts/runtime/install-worktree-hook.sh` once per trusted local
clone to enable automatic setup on `git worktree add`. The shared Git
post-checkout hook runs synchronously on the initial linked checkout only.
It leaves custom hooks alone and skips ordinary switches and checkouts without
files. In addition to the history of origin/main and the approved installer,
it accepts the current tip of each local `daily/YYYY-MM-DD` after a local
commit, merge, cherry-pick or completed rebase recorded in its reflog.
Local development branches of any name also qualify before integration
when the checkout matches a local branch tip and Git records local creation
of every commit beyond those bases, including both sides of merges.
No push is needed. A fetched parent, unverified rewrite or expired reflog
can prevent automatic setup. Integrating code into the batch authorizes
running its setup scripts. Remote-only refs and creating a branch from a PR do not
grant this trust. An additional reviewed tip can be approved with
`git config --local --add gnosi.trustedSetupCommit "$(git rev-parse HEAD)"`.
Use `GNOSI_SKIP_WORKTREE_SETUP=1` for a source-only worktree. A failed
setup leaves the checkout in place. Correct the error and retry from there.

For manual setup or a retry, use
`bash scripts/runtime/setup-worktree.sh` (or `pnpm setup:worktree`).
It installs the locked workspace and Python dependencies including docs-ci,
prepares the reader, warms the Playwright Chromium cache and verifies the
Sparkle archive on macOS. Run this before the validation gate, which never
downloads these tools. No global installation is needed for them.

For ordinary development, frontend dev and build prepare missing PDF/EPUB
reader assets on demand. The POSIX build initializes only missing reader
submodules. Resolve checkout mismatches yourself and run
`bash scripts/runtime/build-zotero-reader.sh` again after updating the reader.
Set `GNOSI_VERIFY_ONLY=1` to prevent automatic reader, browser and Sparkle
downloads on every platform. pnpm 11 does not export command-line offline
flags to child scripts. Detection of those flags is best-effort on POSIX.

### Run natively (recommended)

**Backend** (FastAPI / uvicorn):

```bash
uv sync --frozen
pnpm install --frozen-lockfile
pnpm dev:backend
```

**Frontend** (Vite dev server — proxies `/api` to the backend):

```bash
pnpm dev:frontend
```

Then open `http://localhost:5173`.

### Run with Docker (optional)

First set `GNOSI_JWT_SECRET` in the process or an untracked local `.env`.
The bundle uses named data/vault volumes and requires authentication; see the
[Docker quick start](README.md#run-with-docker-optional) for existing host vaults.

```bash
pnpm docker:up
```

- Frontend → `http://localhost:5173`
- Backend API → `http://localhost:5002` (health check at `/api/health`)
- translation-server → internal only

Stop everything with `pnpm docker:down`.

## Coding conventions

### Language

**Write all code in English** — comments, docstrings, JSDoc, and developer logs
(`console.*`, `logger`). Gnosi is an open project and English is the shared language of the
codebase, so anyone who clones the repository can read it. **User-facing text, in contrast, is
never hard-coded**: every visible string goes through the i18n system (`react-i18next` —
`t('namespace.key', 'default')`) with the key added to all four locales
(`frontend/src/locales/{ca,en,es,fr}/translation.json`). Identifiers, stored/compared values,
test data, and language endonyms (Español/Català/Français) that happen to be in another <!-- @language-example -->
language are left as-is. In short: **code and logs in English; product content through i18n.**
See `docs/dev_memory/directives/i18n_and_english_standardization.md`.

### Python (backend, pipeline)

- `snake_case` for functions and variables, `PascalCase` for classes.
- Google-style docstrings.
- Import order: standard library → third-party → local.
- Log with `get_logger(__name__)` — never `print()`.
- There is no migration framework; additive columns are handled by an idempotent `ALTER TABLE` pass at startup. Make schema changes additive and idempotent.

### TypeScript / React (frontend)

- `camelCase` for variables, `PascalCase` for components, `UPPER_SNAKE_CASE` for constants.
- ESLint flat config (`frontend/eslint.config.js`). Run `pnpm lint:frontend` and fix warnings.
- Prefer strict, explicit types — avoid `any`.
- Top-level views go in `frontend/src/pages/`; reusable pieces in `frontend/src/components/`.
- Treat `openapi/openapi.json` as a generated backend contract and
  `frontend/src/generated/openapi.ts` as generated code. Never edit either by hand.
- Use `frontend/src/shared/api/` for HTTP, query caching, streaming, downloads,
  SSE and WebSockets. Production components must not import Axios or call the
  browser's `fetch` directly. The reviewed exception list lives in
  `frontend/api-boundaries.json`.
- Run `pnpm check:api-client` after changing a public route, schema or frontend
  network boundary. Regenerate intentional contract changes with
  `pnpm generate:api-client`, then review both generated diffs.

### Reusable scripts and tools

Mature, reusable tooling lives under `pipeline/skills/[name]/` with a `SKILL.md` describing it and a `scripts/` subfolder when executable helpers are needed. Experiments and one-offs stay in `pipeline/sandbox/` (gitignored). UI-managed secrets use the system credential store. Process variables take precedence over Gnosi's local `.env`; an optional shared file is read only when `GNOSI_SHARED_ENV_FILE` explicitly names it. Never hard-code credentials.

### Public edition

Develop public changes from the public branch in a separate checkout. Keep
personal modules, local build manifests and credentials outside the repository.
The public runtime check inspects the Git index before a PR and in CI. It also
runs in the release quality workflow. This check targets known file names and
integration routes. Review the full outgoing diff for other private material.

For protection before the first push, install a reviewed copy of
`scripts/check_public_edition.py` as the executable `pre-push` hook. Use
`git rev-parse --git-path hooks/pre-push` to locate the shared hook when
`core.hooksPath` is unset. Preserve existing hooks and refresh the copy when
the policy changes. The hook checks the outgoing tips and newly published
commits. A CI failure cannot undo an upload to a public branch.

### Gauntlet review for substantial changes

When developing with Codex, use [Gnosi Gauntlet](pipeline/skills/gnosi-gauntlet/SKILL.md)
for new features, recurring bugs, and changes to persistence, public contracts or
shared behavior. The repository instructions activate this workflow for those
tasks. You can also request it explicitly with `$gnosi-gauntlet`, for example:
“Use $gnosi-gauntlet to fix citation navigation after import.” Routine questions
and trivial edits retain the ordinary workflow.

Start Codex inside this repository or one of its source subdirectories. The
versioned [.agents entrypoint](.agents/skills/gnosi-gauntlet/SKILL.md) loads the
canonical pipeline procedure, so no personal installation is required. Its
classification is `developer`; it is not assigned to Gnosi's application agent.

The workflow fixes verifiable acceptance criteria, builds a candidate, and asks
a fresh, read-only subagent to inspect the actual change. Correct demonstrated
defects and repeat while quality improves. Two consecutive correction rounds
without progress stop the loop with a recorded blocker. Missing tools or checks
produce incomplete verification, never a passing verdict. Independent review
complements the existing tests and final pre-PR gate below. Default to one
builder and one integrated critique; intermediate reviews require an independently
risky boundary. Reuse unchanged check evidence with its input identity and scope,
and rerun affected checks after corrections. Do not repeat full validation per
piece or review round. Instruction-only workflow maintenance uses the skill
validator, link checks and behavioral exercises; it does not establish product
or PR acceptance. The full pre-PR gate remains required before opening a PR.

Keep the criteria, candidate identities, findings and check results in an ignored
local run record. Report useful defects, false positives and additional time in
the handoff; report token usage only when available. Maintainers changing the
skill should run its [synthetic behavioral exercises](pipeline/skills/gnosi-gauntlet/references/validation-scenarios.md).

## Testing & QA

A change is not done until it builds and the relevant tests pass. "Couldn't test it" is not a passing state.

Before opening a PR, prepare the frozen dependencies above, including the
documentation group with `uv sync --frozen --group docs-ci`, then run:

```bash
uv run --frozen --no-sync python scripts/ci/pre_pr.py --base-ref origin/main
```

This is the unified local gate. It checks the current working tree against a
locally available base ref, runs the existing full validation commands serially,
and stops at the first error. Review/stage new files first; missing dependencies,
merge conflicts and mismatched Python/Node architectures fail early. Use `--list`
to inspect the plan or `--quick` for a partial static/contract check while editing.
Full mode updates the engineering catalogs: review/stage their changes and rerun
the documentation gate until there is no further diff. The `check:pre-pr` package
alias is available after installation; the direct command above avoids pnpm's
outer automatic dependency check. See the
[test strategy](docs/engineering/testing/test-strategy.md#unified-pre-pr-validation)
for scope and isolation. A local pass never replaces the five required GitHub
checks, native startup, Docker persistence or release acceptance.

**Frontend** — from the repository root:

```bash
pnpm check:api-client
pnpm --filter @gnosi/frontend typecheck
pnpm test:frontend
pnpm build:frontend
pnpm lint:frontend
```

**Backend** — run the test suite with pytest (with your venv active):

```bash
uv run pytest
```

**End-to-end** — Playwright tests live in `tests/e2e/`. The test commands
prepare Chromium on demand. Use `pnpm test:e2e:install` to prewarm it.
Run against the running app:

```bash
pnpm test:e2e
pnpm test:e2e:smoke
```

For UI changes, verify in a browser before marking the work done — confirm the golden path and obvious edge cases, and watch for regressions elsewhere.

## Commit & pull request process

### Commits

We use [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): summary`. Common types are `feat`, `fix`, `docs`, `refactor`, `test`, and `chore`. Keep each commit focused and the summary in the imperative mood.

### Pull requests

1. Branch off `main`. Keep PRs focused and independent — one logical change per PR, not stacked unless necessary.
2. Make sure the build is green and the relevant tests pass (see [Testing & QA](#testing--qa)).
3. Open the PR with a clear description: what changed, why, and how you tested it. Reference any related issue.
4. Don't commit secrets, large binaries, or the local SQLite management database. Never place that database on cloud-synced storage.
5. A maintainer will review. Address feedback with follow-up commits rather than force-pushing over the discussion where possible.

## License

By contributing to Gnosi, you agree that your contributions will be licensed under the **GNU Affero General Public License v3.0 or later** (AGPL-3.0-or-later), the same license as the project. See [LICENSE](LICENSE) for the full text.
