# Agent Instructions

Project: **tiktok-live-recorder** — CLI/Docker tool that records TikTok live streams.

## Core Standards

- Follow PEP 8. Format and lint with **Ruff** (line-length 88), not Black or Flake8.
- 4 spaces for Python indentation; type hints where practical.
- Group imports: standard library, third-party, then local.
- Docstrings for public functions and classes.
- Full standards: `docs/standards.md` and `.cursor/rules/`.

## Project Architecture

| Path | Role |
|------|------|
| `src/main.py` | CLI entry: args, cookies, spawn recorder process(es) |
| `src/check_updates.py` | Notify-only version check (never overwrites the install) |
| `src/core/tiktok_recorder.py` | Modes (manual / automatic / followers) and download loop |
| `src/core/tiktok_api.py` | TikTok/webcast room lookup, live check, stream URLs |
| `src/core/chat_logger.py` | Optional live-comment log (`-chat-log`, TikTokLive extra) |
| `src/http_utils/http_client.py` | HTTP sessions (curl_cffi for API, requests for streams) |
| `src/utils/` | Args, config dataclass, logging, exceptions, enums, FFmpeg |
| `src/upload/telegram.py` | Optional Telegram upload after convert |
| `src/entrypoint.sh` | Docker entry: `python main.py -no-update-check` |
| `tests/` | pytest, organized by feature (`cli/`, API, recorder) |

`TikTokAPI` owns HTTP. `TikTokRecorder` owns orchestration. Do not scrape rooms or parse stream JSON from the recorder.

## Consistency (build right the first time)

| Area | Rule |
|------|------|
| Errors | Domain classes in `utils/custom_exceptions.py` (`UserLiveError`, `LiveNotFound`, …). Do not raise bare `ValueError` for expected live-status failures. |
| Config | CLI flags or matching env vars → `RecorderConfig`. Constants/messages in `utils/enums.py`. |
| Secrets | `cookies.json` / `telegram.json` only — never commit real session values. Prefer env/path overrides over baking secrets into the image. |
| Output paths | Sanitize `user` before building filenames; create `-output` if missing. |
| Docker | Long-running watches use `MODE=automatic`. Manual mode exiting offline plus `restart: unless-stopped` is a crash loop. |
| HTTP | Close streamed responses. Apply proxy to the client that actually downloads. Scope cookies to `.tiktok.com`; do not send them to tikrec/Euler. Default timeouts on both sessions. |
| Module splits | Nameable domain seams only — never `part1` / line-count splits. |

## Configuration

- User input: CLI flags, or the matching environment variables (`TIKTOK_USER`, `MODE`, `OUTPUT`, `FFMPEG_RECORD`, …). CLI wins when both are set.
- Session cookies: `src/cookies.json` (key `sessionid_ss`). Mount a volume in Docker.
- Telegram: `src/telegram.json` (`api_id`, `api_hash`, `chat_id`). Only used when `-telegram` / `TELEGRAM` is set.
- Do not add a Flask-style Settings UI or load `.env` in recorder code. Compose sets env in `docker-compose.yml`; the app only reads `os.environ`.

## Git Workflow (agents)

- Before editing code: branch `feat/`, `fix/`, `docs/`, or `chore/` from latest `main`.
- Never commit on `main`; merge via pull request. Host CLI is `gh`.
- Commits only when the user explicitly asks: `type(scope): description`.
- Never commit filled `cookies.json`, `telegram.json`, or `*.session` files.

## Testing and Documentation

- Add or update tests under `tests/` for behavior changes. Mock HTTP — no live TikTok calls.
- Markers: `unit` (pure logic, no HTTP), `integration` (multi-module with fakes), `network` (opt-in real network).
- Update `docs/GUIDE.md` / `README.md` when CLI or Docker usage changes.
- Bug fixes add or update `docs/known_issues.md`.
- After a consistency audit: update `docs/consistency_backlog.md` and sync rules if a new pattern emerged.

## Adding features

1. API / parsing changes in `TikTokAPI` (or `HttpClient`).
2. Mode / download / shutdown changes in `TikTokRecorder`.
3. New CLI flags and matching env vars in `args_handler.py` + `RecorderConfig`.
4. Tests for the new seam; docs if the operator command or Compose env changes.

## Project subagents (`.cursor/agents/`)

| Agent | Use when |
|-------|----------|
| **consistency-auditor** | Periodic audit → backlog-formatted findings (read-only) |
