# CLAUDE.md

Guidance for Claude Code (and other agents via the `AGENTS.md` symlink) working in this repo.

## Project

QuoinAPI — FastAPI + SQLModel + PostgreSQL backend. Astral stack throughout: `uv`, `ruff`, `ty`.

<!-- template-only -->

Doubles as a working API and a Copier template (`copier.yml`, `scripts/copier_setup.py.jinja`).

<!-- /template-only -->

## Architecture in one screen

- `app/main.py` — app factory; lifecycle, middleware, exception handlers
- `app/api.py` — router registration; everything user-facing under `/api/v1/`
- `app/core/` — infrastructure: `config`, `logging`, `security` (JWT + `require_roles`), `exceptions` (`QuoinError` base), `exception_handlers`, `middlewares`, `telemetry`
- `app/db/` — `session.py` provides `get_session` dependency and `app.state.engine`; used by every repository
- `app/modules/<feature>/` — DDD modules; each has `models, schemas, repository, service, routes, exceptions, __init__`
- `tests/` — integration tests over a real DB; per-test SAVEPOINT rollback; fixtures in `tests/conftest.py`

Request flow: **route → `require_roles` → service → repository → SQLModel/asyncpg → Postgres**. Don't skip layers.

## Commands

`just` is the task runner; `.env` auto-loads. Run `just --list` for the full menu. The ones you'll reach for most:

- `just dev` — DB + OAuth + migrations + dev server
- `just db` — start Postgres only (`just test`/`just check` auto-start it)
- `just check` — format → lint → typecheck → arch → migration check → test
- `just migrate-gen "<msg>"` / `just migrate-up` / `just migrate-down`
- `just new <module>` — scaffold a DDD module skeleton
- `just token` — mint a signed JWT against the local mock OAuth
- `just sync-main` — after a merge: switch to `main`, pull, prune gone branches
- `just docb` — sync root docs into `docs/project/` and verify the
  docs build; **required before opening a PR**

Single test: `uv run pytest tests/modules/user/test_routes.py::test_create_user -v`.

## Universal conventions

These apply on every change. Workflow-specific rules live in skills and `docs/guides/`.

- **Run `just check` after every code change.** Format, lint, typecheck, arch, migration check, and tests must all pass before you end a turn.
- **100% type hints.** Use blanket `# type: ignore` — never `# type: ignore[arg-type]` or other MyPy-style tags. The project uses `ty` (Pyright), which rejects unrecognized tag names.
- **FastAPI exception handlers** registered via `app.add_exception_handler` must type the `exc` parameter as `Any` (Pyright requirement).
- **80-char line limit** for Python and Markdown. Tables and code blocks are exempt. The formatter wraps code at 80, but ruff's E501 only fires past 100 (`[tool.ruff.lint.pycodestyle]`). Still write to 80.
<!-- template-only -->
  That slack exists for generated projects, where Copier substitutes a longer settings prefix into prose — it is not headroom for you. Keep substituted tokens (`QUOIN_`, `quoin_`, `quoin-api`, `QuoinAPI`) to **one per line** in docstrings, comments, and docs prose; two on one line can pass here and blow the 100 limit once substituted.
<!-- /template-only -->
- **Async-first** — every DB call, repository method, and service method is `async def`.
- **Google-style docstrings** on public functions and classes.
- **Keep code comments concise.** Explain the non-obvious *why* in a
  line or two; don't restate what the code already says. This applies
  to every file with comments — Python, workflow YAML, `justfile`,
  shell, TOML — not just Python. No history ("was a matrix", "used
  to"), no essays; put longer rationale in `docs/guides/`.
- **Keep changelog entries concise.** One or two lines per change:
  what changed and anything an adopter must do. No rationale or
  background — that belongs in `docs/guides/`, which can be long.
- **Docs coverage on every feature change.** When adding or changing any
  user-visible behaviour (new settings, new middleware, new endpoints,
  changed defaults), update the relevant guide in `docs/guides/` — or
  create one if none exists — and add/update the settings table in
  `docs/guides/configuration.md`. Run `just docb` to verify the build.
  Don't leave docs as a follow-up; do it in the same turn as the code.
- **The API reference is generated.** `docs/api/core.md` and the
  Models/Schemas/Repository/Service sections of `docs/api/user.md` are
  `::: app.core.<module>` blocks — fix the **module docstring**, not the
  Markdown. Module docstrings are published, so they are user-facing
  prose. Route sections stay hand-written.
- **Never raise `HTTPException`** in service or repository code. Raise a domain exception (`NotFoundError`, `ConflictError`, `BadRequestError`, `ForbiddenError`, `InternalServerError` from `app/core/exceptions`) and let the global handler translate it.
- **Never modify the schema by hand.** Update the SQLModel, then `just migrate-gen "<msg>"`, review the generated script, then `just migrate-up`.
- **All endpoints under `/api/v1/`.** The prefix is applied centrally in `app/api.py`; declare module routers as `APIRouter(prefix="/<module>", ...)`.
- **No emojis or icons in `justfile` echo commands** (terminal compatibility). Use `@` to suppress command echoing.
- **Conventional Commits** — `<type>(<scope>): <description>`; types: `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`. Feature branches off `main`, merge via PR.
<!-- template-only -->
- **Push only when asked.** Commit on the local feature branch, but never `git push` it or open a PR until the maintainer says so. Every push runs the GitHub Actions suite; `just check` is the local gate.
<!-- /template-only -->

## Automated quality gates

This repo enforces quality at five points — assume they exist when reasoning about what's safe to ship. All six Claude hooks live in `.claude/settings.json`:

- **Before every edit** — a `PreToolUse` hook (`.claude/hooks/block-sensitive.sh`) refuses Edit/Write, and Bash commands that look like writes, to files that must not be hand-edited: `.env` credential files (`.env.example` and `.env.test` are fine), `uv.lock`, applied `alembic/versions/` migrations, and the `docs/project/` pages `just docb` syncs. The Bash arm matches command text, so a command that merely names one of those paths next to an interpreter or redirect is refused too; reword the command rather than working around the guard.
- **After every edit** — a `PostToolUse` hook runs `ruff format` on an edited `.py` file. Re-read before an edit that targets lines it may have reformatted. `ruff format` also formats Python code blocks inside Markdown, so a `.md` sample gets reformatted too. Guard a block it must not touch with `<!-- fmt: off -->` / `<!-- fmt: on -->`.
- **End of every Claude turn** — a `Stop` hook runs `just format && just lint && just typecheck && just arch` whenever the working tree is dirty. Failures block the turn until fixed. Tests are deliberately excluded here (too slow per turn). Three further **advisory** `Stop` hooks warn without blocking: when `app/core/config.py` changed but `.env.example` / `docs/guides/configuration.md` didn't; when a `models.py` changed but no new `alembic/versions/` script was added; and when a changed `service.py` or `repository.py` references `HTTPException`.
- **`git commit`** — `prek` runs ruff format and ruff check on changed files, plus `ty` and `import-linter` over the whole project (configured in `prek.toml`).
- **`git push`** — `prek` runs the full pytest suite. **Postgres must be running** (`just db`) or the push aborts. Use `git push --no-verify` only in emergencies; it defeats the gate.

`just setup` installs both commit and pre-push hooks for new clones.

## Configuration

All env vars use the `QUOIN_` prefix. See `.env.example` for the full list; `.env.test` overrides apply automatically during `just test`. `QUOIN_ENV` selects the profile (`development` | `test` | `production`).

Docker gotchas:
- Postgres persistence volumes must map to `/var/lib/postgresql` (not `/data`) for Postgres 18.
- The Dockerfile runs as non-root user `appuser` (uid 1001).

<!-- template-only -->

**The edit guard also covers `copier.yml`** — the `PreToolUse` hook refuses it by name, including Bash commands that merely mention it.

**Testing the template locally** — `copier copy` against this repo resolves to the latest **tag** unless you pass `--vcs-ref=HEAD`, so a scaffold smoke test silently exercises the last release, not your work.

**Template-only content** — prose, a `just` recipe, or a line in a code block that only makes sense while maintaining the template is fenced in `<!-- template-only -->` / `<!-- /template-only -->` (or `# template-only` / `# /template-only` where HTML comments don't render). `strip_template_only()` in the setup script removes every fenced block during generation; an unclosed marker aborts it.

<!-- /template-only -->

## Where to look for more

- **Workflows** (creating a module, migrations, testing patterns, auth, releases) — see the skills in `.claude/skills/` and the long-form guides in `docs/guides/`.
- **Reference module to mirror** — `app/modules/user/`.
- **Architecture decisions** — `docs/architecture/decision-log.md`.
