# Consistency backlog

Status: **Open** · **Substantially resolved** · **Resolved** (strikethrough).

Next ID: **C-044**

## Seed — 2026-08-24 (initial import from standards adoption)

**Branch / base:** `fix/review-reliability`
**Verification:** 71 pytest passed, ruff clean (2026-08-25)

| Status | IDs | Notes |
|--------|-----|-------|
| Resolved | C-001–C-043 | Reliability slice + post-closeout review |

### Resolved HIGH / MEDIUM / LOW

All items C-001–C-030 are resolved. See the 2026-08-25 audit rounds below for history.

---

# Consistency Audit — 2026-08-25 (closeout)

**Branch / base:** `fix/review-reliability`
**Verification:** 54 pytest passed, ruff clean

## Summary

| Status | IDs | Notes |
|--------|-----|-------|
| Resolved | C-001–C-030 | Including C-027 stop Event, markers, tikrec fallback tests, region enum, docs |

## Claimed-fix status (C-013, C-016–C-030)

| ID | Status |
|----|--------|
| C-013 | Resolved — Euler fallback + combined operator error |
| C-016 | Resolved — non-daemon threads + join |
| C-017 | Resolved — session msToken, no frozen fingerprint |
| C-018 | Resolved — `TikTokApiId` |
| C-019 | Resolved — one `HttpClient` |
| C-020 | Resolved — sleep after successful recording |
| C-021 | Resolved — `_is_safe_signed_path` |
| C-022 | Resolved — GUIDE cookies volume / `COOKIES_PATH` |
| C-023 | Resolved — split test modules + markers |
| C-024 | Resolved — dead code removed |
| C-025 | Resolved — one exclusivity check |
| C-026 | Resolved — no stream URL logged |
| C-027 | Resolved — shared `_stop` Event in the download loop |
| C-028 | Resolved — tikrec fallback tests |
| C-029 | Resolved — `TikTokApiQuery.REGION` |
| C-030 | Resolved — `known_issues.md` + `AGENTS.md` |

## HIGH / MEDIUM / LOW

None open.

## Already compliant

- Domain errors; offline is not a traceback
- Telegram after convert; SIGTERM + stop Event
- `mkdir` + sanitize; stream `close()`; proxy on both sessions
- Ruff 88; hermetic tests (54); compose/README automatic mode
- Update check notifies only

## Rules / skills / agents sync

- [x] Followers stop Event added to `.cursor/rules/python-quality.mdc`
- [x] `AGENTS.md` lists `src/check_updates.py`

---

# Consistency Audit — 2026-08-25 (post-closeout review)

**Branch / base:** `fix/review-reliability`
**Verification:** C-001–C-030 still hold on file:line inspection. New IDs only.

## Summary

| Status | IDs | Notes |
|--------|-----|-------|
| Resolved | C-001–C-030 | Not reopened |
| Resolved | C-031–C-043 | Secrets, stop, watch resilience, recording correctness |

## HIGH

| ID | Status | Finding | Where |
|----|--------|---------|-------|
| C-031 | Resolved | Hostless cookies leak `sessionid_ss` to tikrec, Euler, and any `-url` host that matches the loose regex | `http_client.py`, `enums.py` |
| C-032 | Resolved | Automatic mode swallows KeyboardInterrupt / SIGTERM, remuxes, then sleeps and polls again. `_stop` is never set on that path | `tiktok_recorder.py` |
| C-033 | Resolved | Uncaught HTML/JSON/`curl_cffi` errors escape the mode loops and exit 1 | `tiktok_api.py`; `tiktok_recorder.py` |

## MEDIUM

| ID | Status | Finding | Where |
|----|--------|---------|-------|
| C-034 | Resolved | `"This account is private" in data` tests dict keys, not values | `tiktok_api.py` |
| C-035 | Resolved | `-duration` timer resets on every CDN reconnect (`start_time` inside the loop) | `tiktok_recorder.py` |
| C-036 | Resolved | HLS / m3u8 candidates are written as raw FLV bytes | `tiktok_api.py` |
| C-037 | Resolved | No timeout on TikTok or stream GET (only proxy probe and update check) | `http_client.py` |
| C-038 | Resolved | Image runs as root; no `.dockerignore` for cookies; compose stop grace is 10s | `Dockerfile`; `docker-compose.example.yml` |
| C-039 | Resolved | Telegram: `chat_id` not required; one Telethon session on many threads; Docker first-run auth is interactive | `utils.py`; `telegram.py` |
| C-040 | Resolved | Proxy URL (with credentials) and `str(ex)` (often the request URL) can land in logs | `http_client.py`; `tiktok_recorder.py` |
| C-041 | Resolved | Followers setup errors (`TikTokRecorderError` for empty list / HTTP failure) are not caught by the outer loop | `tiktok_api.py`; `tiktok_recorder.py` |
| C-042 | Resolved | `convert_flv_to_mp4` raises `AttributeError` if `ffmpeg.Error.stderr` is `None` | `video_management.py` |

## LOW

| ID | Status | Finding |
|----|--------|---------|
| C-043 | Resolved | `enums_temp.py` written to cwd; `is_termux()` is `distro.like() == ""`; `-duration 0` unlimited / `-1` stops after first chunk; 301 without `@user/live` → invalid URL; `q["sdk_key"]` KeyError; multi-user parent ignores child exit codes; log file is cwd not `-output` |

## Suggested fix chunks

1. Secrets / HTTP — C-031, C-040, C-037
2. Stop / Docker — C-032, C-038
3. Watch resilience — C-033, C-041, C-042
4. Recording correctness — C-034, C-035, C-036
5. Telegram — C-039
