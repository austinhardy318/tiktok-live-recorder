# GUIDE

- [Cookies](#how-to-set-cookies)
- [Docker Compose](#docker-compose)
- [Group live / changing resolution](#group-live--changing-resolution)
- [Audio only and convert options](#audio-only-and-convert-options)
- [Custom tikrec signing URL](#custom-tikrec-signing-url)
- [Chat log](#chat-log)
- [Room ID](#how-to-get-room_id)
- [Telegram](#how-to-enable-upload-to-telegram)
- [Restricted countries](#restricted-country)

### How to set cookies

Cookies are optional. Public lives record without a session. Add `sessionid_ss` for followers mode, age-restricted rooms, or when TikTok blocks unsigned requests (some countries / WAF).

1) Go to https://www.tiktok.com/.
2) Open Inspect Element => Ctrl + Shift + I for Windows/Linux and Cmd + Option + I for macOS users. Or, right-click on the web page and choose Inspect to access the Developer tools panel.
3) Switch to the **Application** tab.

![image](https://github.com/user-attachments/assets/7a7cb64b-41fe-49ed-9d85-bc00d451b9ef)

4) **Copy** the **value** of `sessionid_ss`.

![image](https://github.com/user-attachments/assets/dccd9b11-6efc-4cb9-8003-599a4fcc8957)

5) **Paste** this **value** into the cookies.json file.

![image](https://github.com/user-attachments/assets/5cd23e80-bfb0-45d4-9141-601807dc027b)

The JSON key is `sessionid_ss`. Copy `src/cookies.json` to `cookies.json` at the repo root for Compose, or keep using `src/cookies.json` for a local CLI run. Session cookies are scoped to `.tiktok.com` and are not sent to tikrec or Euler.

In Docker, uncomment the cookies volume (`./cookies.json` → `/app/cookies.json`) or set `COOKIES_PATH`. A missing cookies file is fine; do not mount a path that does not exist on the host (Docker will create a directory). Telegram config supports `TELEGRAM_CONFIG_PATH` the same way. Do not commit a filled `cookies.json`.

### Docker Compose

Operator settings live in `docker-compose.yml` (`TIKTOK_USER`, `MODE`, `FFMPEG_RECORD`, …). CLI flags override those env vars. The app does not load a `.env` file.

```bash
# optional — only if you need a logged-in session
cp src/cookies.json cookies.json
# paste sessionid_ss, uncomment the cookies volume, then set TIKTOK_USER
docker compose up -d
```

`MODE` must stay `automatic` for a long-running watch. `OUTPUT` must stay `/output` to match the volume.

### Group live / changing resolution

The default recorder writes FLV bytes and remuxes with `-c copy`. When a streamer joins a group live or their uplink drops, TikTok often changes resolution mid-file and that remux looks broken.

Add `-ffmpeg-record` or `FFMPEG_RECORD=true` to pull the stream through ffmpeg and transcode to a fixed 1920×1080 canvas. This uses more CPU. Optional `-bitrate 2M` / `BITRATE=2M` sets the video bitrate; otherwise CRF 23 is used.

```bash
-user USERNAME -mode automatic -output /output -ffmpeg-record
```

### Audio only and convert options

- `-audio-only` / `AUDIO_ONLY=true` — ffmpeg, no video, writes `.m4a`. Prefers TikTok `only_audio=1` URLs.
- `-skip-convert` / `SKIP_CONVERT=true` — keep the byte-dump `_flv.mp4` (no remux).
- `-keep-flv` / `KEEP_FLV=true` — remux to `.mp4` and keep the dump.

`-audio-only` already skips remux. The convert flags apply to the default byte-dump path.

### Custom tikrec signing URL

Room IDs are signed through `https://tikrec.com` by default. For a local signer, set `-tikrec-url http://127.0.0.1:3000` or `TIKREC_URL`. The value must be `http` or `https`. Trailing slashes are stripped. TikTok session cookies are not sent to this host.

### Chat log

`-chat-log` / `CHAT_LOG=true` writes comments to `TK_<user>_<stamp>.txt` beside the recording (same timestamp). Off by default. Install the optional extra first:

```bash
uv sync --extra chat
```

The GHCR image already includes TikTokLive. A local CLI install still needs `uv sync --extra chat`.

Chat logging failures are logged and do not stop the recording after the session has started. A missing TikTokLive install fails before recording begins.

<br />

### How to get room_id
1) Go to https://www.tiktok.com/@username/live
2) Open Inspect Element => Ctrl + Shift + I for Windows/Linux and Cmd + Option + I for macOS users. Or, right-click on the web page and choose Inspect to access the Developer tools panel
3) Search "room_id" with Ctrl + F

![image](https://user-images.githubusercontent.com/31160531/202849647-922d75d6-570c-43fe-a4b3-fcb795d39f92.png)

<br />

### How to enable upload to Telegram
1) Go to https://my.telegram.org
2) Log in with your number registered in Telegram in  format "+{country code}{your_number}"

   ![image](https://github.com/user-attachments/assets/f591b9d2-4189-4bfe-9180-f4484625eea2)

3) Once you are authenticated, click on "API Development Tools"

   ![image](https://github.com/user-attachments/assets/89900d60-851e-4c6c-a20a-892dd99f7e24)

4) Please go ahead and create a new request by filling out the form below (skip if you already have one)

   ![image](https://github.com/user-attachments/assets/3e61e39d-81d9-4c93-ae26-c6bccf6a509c)

5) You should now have the parameter values needed to configure the telegram.json file (`api_id`, `api_hash`, and `chat_id`). `chat_id` is required — use a numeric chat ID or `"me"` for Saved Messages.

With `-telegram` or `TELEGRAM=true`, the recorder also sends a start message (`@user is live`) and a finish message before uploading the file. Notify failures are logged and do not stop the recording.

Docker cannot complete Telethon's first-run login (it needs a TTY). Authenticate once on a machine with a terminal, then mount the `*.session` file into the container or set `TELEGRAM_SESSION_PATH` to a writable volume. Do not share one session file across concurrent recorder processes.

   ![image](https://github.com/user-attachments/assets/b0a7fe9a-cb9b-413f-a5bf-2434146c63b3)

<br />

### Restricted Country
1) Italy
2) Hong Kong
3) UK


### Unrestricted Country
1) Switzerland
2) Australia
3) Austria
4) Belgium
5) Brazil
6) Bulgaria
7) Canada
8) Czech Republic
9) Denmark
10) Estonia
11) Finland
12) France
13) Germany
14) Ireland
15) Israel
16) Japan
17) Latvia
18) Luxembourg
19) Moldova
20) Netherlands
21) New Zealand
22) North Macedonia
23) Norway
24) Poland
25) Portugal
26) Romania
27) Serbia
28) Singapore
29) Slovakia
30) Spain
31) Sweden
32) USA
