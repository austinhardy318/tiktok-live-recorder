<div align="center">

# TikTok Live Recorder 🎥

CLI and Docker tool that records TikTok live streams.

[![Licence](https://img.shields.io/github/license/Ileriayo/markdown-badges?style=for-the-badge)](./LICENSE)

Fork of [Michele0303/tiktok-live-recorder](https://github.com/Michele0303/tiktok-live-recorder) with reliability fixes, Docker env/compose config, and optional ffmpeg live capture.

</div>

## Table of Contents

- [Installation](#installation)
- [Docker](#docker)
- [Usage](#command-line-usage)
- [Guide](#guide)

## Installation

**Prerequisites:** [Git](https://git-scm.com), [Python 3.11+](https://www.python.org/downloads/), [FFmpeg](https://ffmpeg.org/download.html), [uv](https://docs.astral.sh/uv/)

Clone this fork (not the upstream repo):

```bash
git clone https://github.com/austinhardy318/tiktok-live-recorder
cd tiktok-live-recorder
uv venv
uv sync
uv run python src/main.py -h
```

<details>
<summary>Windows 💻</summary>

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
git clone https://github.com/austinhardy318/tiktok-live-recorder
cd tiktok-live-recorder
uv venv
uv sync
uv run python src/main.py -h
```

</details>

<details>
<summary>Linux 🐧</summary>

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/austinhardy318/tiktok-live-recorder
cd tiktok-live-recorder
uv venv
uv sync
uv run python src/main.py -h
```

</details>

<details>
<summary>macOS 🍎</summary>

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
brew install ffmpeg
git clone https://github.com/austinhardy318/tiktok-live-recorder
cd tiktok-live-recorder
uv venv
uv sync
uv run python src/main.py -h
```

</details>

<details>
<summary>Android — Termux 📱</summary>

Install Termux from [F-Droid](https://f-droid.org/packages/com.termux/) (avoid the Play Store version).

```bash
pkg update && pkg upgrade
pkg install git ffmpeg uv tur-repo
pkg uninstall python
pkg install python3.11
git clone https://github.com/austinhardy318/tiktok-live-recorder
cd tiktok-live-recorder
uv venv
uv sync
uv run python src/main.py -h
```

</details>

## Docker

Images are published to GitHub Container Registry on push (`latest` on `main`, plus branch and short-SHA tags):

`ghcr.io/austinhardy318/tiktok-live-recorder`

If the package is private after the first build, set it to public under the repo **Packages** tab (or `docker login ghcr.io`).

```bash
docker pull ghcr.io/austinhardy318/tiktok-live-recorder:latest
```

To build locally instead:

```bash
docker build -t tiktok-live-recorder .
```

One-shot (records only if the user is live right now):

```bash
docker run --rm \
  -v ./output:/output \
  -v ./cookies.json:/app/cookies.json:ro \
  --user "$(id -u):$(id -g)" \
  -e TIKTOK_USER=<username> \
  ghcr.io/austinhardy318/tiktok-live-recorder:latest
```

Long-running watch (use this with `restart: unless-stopped`):

```bash
docker run \
  -v ./output:/output \
  -v ./cookies.json:/app/cookies.json:ro \
  --user "$(id -u):$(id -g)" \
  --stop-timeout 120 \
  -e TIKTOK_USER=<username> \
  -e MODE=automatic \
  -e AUTOMATIC_INTERVAL=5 \
  ghcr.io/austinhardy318/tiktok-live-recorder:latest
```

CLI flags still work and override env vars. The image defaults `OUTPUT` to `/output`.

### Docker Compose

1. Copy the cookie template and add your `sessionid_ss` value (do not commit the filled file):

   ```bash
   cp src/cookies.json cookies.json
   ```

2. Set `TIKTOK_USER` (and any other options) in [`docker-compose.yml`](docker-compose.yml).
3. Start a watch (`MODE` is already `automatic`):

   ```bash
   docker compose up -d
   ```

Manual mode exits when the user is offline — a restart policy will loop. Automatic mode waits and retries.

The image runs as uid 1000. Compose sets `user: "${UID:-1000}:${GID:-1000}"` and `stop_grace_period: 2m` so a compose stop can finish the current file.

**Cookies:** mount `./cookies.json` at `/app/cookies.json`, or set `COOKIES_PATH`. The JSON key is `sessionid_ss` (see [GUIDE](docs/GUIDE.md#how-to-set-cookies)).

**Telegram:** set `TELEGRAM=true`, uncomment the `telegram.json` and `*.session` volume lines, and set `TELEGRAM_CONFIG_PATH` if the file is not at `/app/telegram.json`. `chat_id` is required. Complete Telethon login once on a TTY. Docker cannot do first-run login.

**Group lives / resolution changes:** set `FFMPEG_RECORD=true` so ffmpeg transcodes to 1920×1080 instead of dumping FLV bytes. Uses more CPU.

**Chat log:** set `CHAT_LOG=true`. The GHCR image includes TikTokLive. A local CLI install still needs `uv sync --extra chat`.

The startup version check compares against [upstream releases](https://github.com/Michele0303/tiktok-live-recorder/releases). The Docker entrypoint skips it (`-no-update-check`).

## Command-Line Usage

```bash
uv run python src/main.py [options]
```

### Options

| Flag | Description |
|------|-------------|
| `-user <USERNAME>` | Username(s) to record. Separate multiple with commas. |
| `-url <URL>` | TikTok live URL (`https://` on `tiktok.com`, `www`, or `vm`). |
| `-room_id <ROOM_ID>` | Room ID to record from. |
| `-mode <MODE>` | `manual` (default), `automatic`, or `followers`. |
| `-automatic_interval <MIN>` | Polling interval in minutes (1 or more). Default: 5. |
| `-output <DIRECTORY>` | Directory for recordings and the rotating log. |
| `-duration <SECONDS>` | Stop after this many seconds (1 or more). |
| `-proxy <URL>` | HTTP proxy (applied to API and stream clients). |
| `-bitrate <BITRATE>` | Output video bitrate (e.g. `1M`, `1000k`). Used by convert and `-ffmpeg-record`. |
| `-ffmpeg-path <PATH>` | Custom ffmpeg binary. Default: `ffmpeg`. |
| `-ffmpeg-record` | Record through ffmpeg (transcode to 1080p) instead of dumping FLV bytes. |
| `-audio-only` | Record audio only (`.m4a` via ffmpeg). Prefers TikTok `only_audio` stream URLs. |
| `-skip-convert` | Keep the raw FLV dump and skip remux to MP4. |
| `-keep-flv` | After a successful remux, keep the `_flv.mp4` dump as well as the `.mp4`. |
| `-tikrec-url <URL>` | Room-id signing service base URL. Default: `https://tikrec.com` or `TIKREC_URL`. |
| `-chat-log` | Write live comments to a `.txt` file next to the recording. Needs `uv sync --extra chat`. |
| `-telegram` | Notify on start/end and upload when done. Requires `telegram.json` with `api_id`, `api_hash`, and `chat_id`. |
| `-no-update-check` | Skip the startup version check (Docker entrypoint already passes this). |

### Recording Modes

- **`manual`** *(default)*: Records immediately if the user is live. Exits if they are not — do not pair this with `restart: unless-stopped`.
- **`automatic`**: Polls at `-automatic_interval` and records whenever the user goes live. Use this for a long-running Docker watch.
- **`followers`**: Records live streams from followed accounts (needs cookies).

### Environment

CLI flags override these. Booleans accept `1`, `true`, `yes`, or `on`.

| Variable | CLI equivalent | Purpose |
|----------|----------------|---------|
| `TIKTOK_USER` | `-user` | Username(s) to record. |
| `TIKTOK_URL` | `-url` | TikTok live URL. |
| `TIKTOK_ROOM_ID` | `-room_id` | Room ID. |
| `MODE` | `-mode` | `manual` (default), `automatic`, or `followers`. |
| `AUTOMATIC_INTERVAL` | `-automatic_interval` | Poll interval in minutes. Default: 5. |
| `OUTPUT` | `-output` | Recording directory. Image default: `/output`. |
| `DURATION` | `-duration` | Stop after this many seconds. |
| `PROXY` | `-proxy` | HTTP proxy for API and stream clients. |
| `BITRATE` | `-bitrate` | Output video bitrate. |
| `FFMPEG_PATH` | `-ffmpeg-path` | Custom ffmpeg binary. |
| `FFMPEG_RECORD` | `-ffmpeg-record` | Transcode through ffmpeg to 1080p. |
| `AUDIO_ONLY` | `-audio-only` | Record audio only. |
| `SKIP_CONVERT` | `-skip-convert` | Skip FLV-to-MP4 remux. |
| `KEEP_FLV` | `-keep-flv` | Keep the FLV dump after remux. |
| `TIKREC_URL` | `-tikrec-url` | Room-id signing service base URL. |
| `CHAT_LOG` | `-chat-log` | Write live comments to a `.txt` file. |
| `TELEGRAM` | `-telegram` | Start/end notify and upload. |
| `COOKIES_PATH` | — | Path to `cookies.json` (key `sessionid_ss`). |
| `TELEGRAM_CONFIG_PATH` | — | Path to `telegram.json`. |
| `TELEGRAM_SESSION_PATH` | — | Telethon session file or directory. |

Session cookies are scoped to `.tiktok.com` and are not sent to tikrec or Euler.

## Guide

- [How to set cookies](docs/GUIDE.md#how-to-set-cookies)
- [Docker Compose](docs/GUIDE.md#docker-compose)
- [Group live / changing resolution](docs/GUIDE.md#group-live--changing-resolution)
- [How to get room_id](docs/GUIDE.md#how-to-get-room_id)
- [How to enable Telegram upload](docs/GUIDE.md#how-to-enable-upload-to-telegram)
- [Custom tikrec signing URL](docs/GUIDE.md#custom-tikrec-signing-url)
- [Chat log](docs/GUIDE.md#chat-log)
- [Known issues](docs/known_issues.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Open issues and pull requests on [this fork](https://github.com/austinhardy318/tiktok-live-recorder).

## Legal

This code is in no way affiliated with, authorized, maintained, sponsored or endorsed by TikTok or any of its affiliates or subsidiaries. Use at your own risk.
