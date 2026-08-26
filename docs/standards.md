# Project standards

Human-readable counterpart to `AGENTS.md` and `.cursor/rules/`. This repo is a
Python CLI and Docker recorder — not a Flask/React app.

## Architecture

| Path | Owns |
|------|------|
| `src/core/tiktok_api.py` | TikTok HTTP, room IDs, live checks, stream URLs |
| `src/core/tiktok_recorder.py` | Modes, download loop, convert |
| `src/core/chat_logger.py` | Optional live-comment file (`-chat-log`) |
| `src/http_utils/http_client.py` | Sessions, headers, proxy |
| `src/utils/` | CLI, `RecorderConfig`, logging, domain errors, FFmpeg |
| `src/upload/telegram.py` | Optional start/end notify and upload after convert |
| `src/main.py` | Process entry, cookies load, multiprocessing |

Split modules only on a nameable domain seam. Line count is a signal, never a
reason to create `part1` files.

Expected failures use classes in `src/utils/custom_exceptions.py`. Do not raise
bare `ValueError` for "user is not live" and then parse the message upstream.

## Python

- Ruff format + lint, line length 88. Do not add Black or Flake8.
- Specific `except` clauses; log or re-raise.
- Close streamed HTTP responses.
- Sanitize usernames before building output paths.
- Create `-output` before writing.

## Testing

- Hermetic pytest under `tests/`. Fake HTTP. No live TikTok calls.
- Markers: `unit`, `integration`, `network` (network is opt-in).
- `uv run pytest` and `uv run ruff check .` before a PR.

## Config and secrets

- Operator input is CLI flags or matching env vars (`TIKTOK_USER`, `MODE`, …)
  → `RecorderConfig`. CLI wins. Do not load `.env` in Python. Compose sets
  env in `docker-compose.yml`.
- `src/cookies.json` uses `sessionid_ss`. `src/telegram.json` holds Telegram API
  credentials. Empty templates may be committed; filled values must not.
- Docker: mount those files from the repo root (`cookies.json`). Do not bake
  session cookies into the image.

## Docker

Long-running watches need `MODE=automatic` (or `-mode automatic`). Manual mode
exits when the user is offline. Combined with `restart: unless-stopped`, that
is a restart loop — even if the process exits 0.

Handle SIGTERM so `docker compose stop` can finish the current file.

## Git and docs

- Branches: `feat/`, `fix/`, `docs/`, `chore/`. PRs via `gh`.
- Commits: `type(scope): description`.
- Behavior changes update `README.md` / `docs/GUIDE.md`.
- Bug fixes update `docs/known_issues.md`.
- Consistency audits append to `docs/consistency_backlog.md`.

## What we did not adopt from the standards pack

Flask/`app/` layering, React/Vitest, Black, Flake8, oxlint, pip-tools,
Renovate, Bandit/mypy ratchets, and a Settings UI. Those do not match this
project. Dependency locking stays with **uv** (`pyproject.toml` + `uv.lock`).
