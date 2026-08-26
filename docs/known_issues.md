# Known issues

Add or update an entry when fixing a bug (symptom, root cause, fix).

## Docker restart loop when the user is offline

- **Symptom:** Container reprints the banner and a `UserLiveError` traceback every
  few seconds. Example: `@username` with a room ID but no live stream.
- **Root cause:** Default mode is `manual`, which exits when the room is not
  alive. `restart: unless-stopped` relaunches on any exit, including 0.
- **Fix:** Use `MODE=automatic` (see `docker-compose.yml`). Offline is
  now logged without a traceback. Unexpected errors exit 1.
- **Status:** Resolved in code; operators still need automatic mode for a
  long-running watch.

## Cookies file required at startup

- **Symptom:** Docker or CLI exits immediately with
  `Cookies file not found: /app/cookies.json` (or `src/cookies.json`).
- **Root cause:** The image excludes `cookies.json` (`.dockerignore`) so secrets
  are not baked in. `read_cookies()` treated a missing file as fatal. Compose
  also mounted `./cookies.json` by default; a missing host file becomes a
  directory and still fails.
- **Fix:** A missing cookies file is optional (empty session). Cookies are
  only needed for followers mode, restricted lives, or some regions. The
  Compose volume is commented out. A path that is a directory still errors
  with a Docker-specific hint.
- **Status:** Resolved.

## GUIDE cookie name

- **Symptom:** Cookies appear set but private / restricted lives still fail.
- **Root cause:** Guide said `session_ss`. The file key is `sessionid_ss`.
- **Fix:** `docs/GUIDE.md` now uses `sessionid_ss`.
- **Status:** Resolved.

## tikrec room-id lookup

- **Symptom:** Automatic polling fails when tikrec.com is down.
- **Fix:** Unsigned Euler fallback; if both fail, a single operator error is raised.
- **Status:** Resolved with fallback. Room IDs still prefer tikrec when it is up.

## Followers recordings truncated on compose stop

- **Symptom:** `docker compose stop` cut follower recordings mid-write.
- **Fix:** Non-daemon threads, shared stop Event in the download loop, join on SIGTERM.
- **Status:** Resolved.

## Automatic mode rechecked immediately after a recording

- **Symptom:** After a stream ended the process hammered the live-check API.
- **Fix:** Sleep `automatic_interval` after a successful recording as well as when offline.
- **Status:** Resolved.

## Session cookies sent to third-party APIs

- **Symptom:** `sessionid_ss` could ride the same HTTP client to tikrec.com,
  Euler, or a forged `-url` host.
- **Root cause:** `cookies.update(dict)` created hostless cookies; the URL
  regex was `.*www\.tiktok\.com.*`.
- **Fix:** Cookies are scoped to `.tiktok.com`. tikrec/Euler use a cookie-less
  client. `-url` must be `https://` on `tiktok.com` / `www` / `vm`.
- **Status:** Resolved.

## Automatic mode ignored SIGTERM / Ctrl+C

- **Symptom:** `docker compose stop` remuxed, then kept polling until SIGKILL.
- **Root cause:** `start_recording` swallowed KeyboardInterrupt and never set
  `_stop`. Automatic slept with `time.sleep`.
- **Fix:** Interrupt sets `_stop` and re-raises after convert. Mode loops use
  `_stop.wait`. `docker-compose.yml` `stop_grace_period` is 2m.
- **Status:** Resolved.

## Watch died on HTML / non-JSON webcast bodies

- **Symptom:** WAF HTML or a bad `stream_data` blob exited the process (exit 1).
- **Fix:** JSON parse failures are `UserLiveError` (or “not live” for
  `is_room_alive`). curl_cffi errors are retryable in the mode loops.
- **Status:** Resolved.

## `-duration` reset after a CDN reconnect

- **Symptom:** `-duration 60` could record much longer than 60 seconds.
- **Root cause:** `start_time` was inside the reconnect loop.
- **Fix:** One timer per `start_recording`.
- **Status:** Resolved.

## HLS playlist written as FLV

- **Symptom:** Lives that only expose `.m3u8` produced empty or garbage files.
- **Fix:** HLS and RTMP candidates are skipped until an ffmpeg HLS path exists.
- **Status:** Resolved (FLV-only download).

## Resolution changes on group live or a poor uplink

- **Symptom:** Recording freezes, wrong aspect, or convert fails when the
  streamer joins a group live or their connection drops.
- **Root cause:** The default path dumps FLV bytes and remuxes with `-c copy`,
  which cannot absorb a mid-file SPS / resolution change.
- **Fix:** Opt in with `-ffmpeg-record` / `FFMPEG_RECORD=true` (ffmpeg pulls
  the URL and transcodes to 1920×1080). Default dump path is unchanged.
- **Status:** Optional workaround.

## Paused live treated as offline

- **Symptom:** A creator who paused the room (status `3`) was reported as not live
  and automatic mode waited a full interval.
- **Root cause:** Only room status `2` counted as live. TikTok uses `3` for paused
  and `4` for ended.
- **Fix:** `is_room_alive` and stream URL lookup treat `2` and `3` as active.
- **Status:** Resolved.

## Audio-only `ao` URL recorded as video

- **Symptom:** Some recordings were silent video or audio-only files even when
  the operator asked for video. Origin / 1080p was missing.
- **Root cause:** The SDK `ao` FLV with `only_audio=1` was used as a video
  candidate. Stripping that query param yields the origin video URL.
- **Fix:** Video mode inserts the origin FLV first and never downloads
  `only_audio=1`. `-audio-only` keeps those URLs and writes `.m4a`.
- **Status:** Resolved.

## WAF blip waited a full automatic interval

- **Symptom:** A brief TikTok WAF page (`Please wait`) paused automatic /
  followers mode for several minutes.
- **Root cause:** `UserLiveError(WAF_BLOCKED)` used the same sleep as “not live”.
- **Fix:** Those errors wait `TimeOut.WAF_RETRY` (30 seconds) instead.
- **Status:** Resolved.

## ffmpeg convert crash when stderr is None

- **Symptom:** A successful write could still kill automatic mode after convert.
- **Fix:** Decode stderr only when it is bytes.
- **Status:** Resolved.
