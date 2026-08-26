import argparse
import os
import re
from urllib.parse import urlsplit

from utils.custom_exceptions import ArgsParseError
from utils.enums import Mode, Regex

_ENV_TRUE = {"1", "true", "yes", "on"}


def env_str(name: str) -> str | None:
    """Return a stripped environment value, or None if unset/blank."""
    value = os.environ.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def env_bool(name: str) -> bool:
    """True when the variable is 1/true/yes/on (case-insensitive)."""
    value = os.environ.get(name)
    if value is None:
        return False
    return value.strip().lower() in _ENV_TRUE


def env_int(name: str) -> int | None:
    """Parse an integer environment value, or None if unset/blank."""
    value = env_str(name)
    if value is None:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ArgsParseError(f"Incorrect {name} value. Must be an integer.") from exc


def apply_env_defaults(args):
    """Fill unset CLI fields from environment variables. CLI wins when set."""
    args.user = args.user or env_str("TIKTOK_USER")
    args.url = args.url or env_str("TIKTOK_URL")
    args.room_id = args.room_id or env_str("TIKTOK_ROOM_ID")
    args.mode = args.mode or env_str("MODE") or "manual"
    if args.automatic_interval is None:
        args.automatic_interval = env_int("AUTOMATIC_INTERVAL")
    if args.automatic_interval is None:
        args.automatic_interval = 5
    args.proxy = args.proxy or env_str("PROXY")
    args.output = args.output or env_str("OUTPUT")
    if args.duration is None:
        args.duration = env_int("DURATION")
    args.bitrate = args.bitrate or env_str("BITRATE")
    args.ffmpeg_path = args.ffmpeg_path or env_str("FFMPEG_PATH")
    args.tikrec_url = args.tikrec_url or env_str("TIKREC_URL")
    args.telegram = args.telegram or env_bool("TELEGRAM")
    args.ffmpeg_record = args.ffmpeg_record or env_bool("FFMPEG_RECORD")
    args.audio_only = args.audio_only or env_bool("AUDIO_ONLY")
    args.skip_convert = args.skip_convert or env_bool("SKIP_CONVERT")
    args.keep_flv = args.keep_flv or env_bool("KEEP_FLV")
    args.chat_log = args.chat_log or env_bool("CHAT_LOG")
    return args


def parse_args():
    """
    Parse command line arguments.
    """
    parser = argparse.ArgumentParser(
        description="TikTok Live Recorder - A tool for recording live TikTok sessions.",
        formatter_class=argparse.RawTextHelpFormatter,
    )

    parser.add_argument(
        "-url",
        dest="url",
        help="Record a live session from the TikTok URL.",
        action="store",
    )

    parser.add_argument(
        "-user",
        dest="user",
        help="Record a live session from the TikTok username.",
        action="store",
    )

    parser.add_argument(
        "-room_id",
        dest="room_id",
        help="Record a live session from the TikTok room ID.",
        action="store",
    )

    parser.add_argument(
        "-mode",
        dest="mode",
        help=(
            "Recording mode: (manual, automatic, followers) [Default: manual]\n"
            "[manual] => Manual live recording.\n"
            "[automatic] => Automatic live recording when the user is live.\n"
            "[followers] => Automatic live recording of followed users."
        ),
        default=None,
        action="store",
    )

    parser.add_argument(
        "-automatic_interval",
        dest="automatic_interval",
        help="Sets the interval in minutes to check if the user is live in automatic mode. [Default: 5]",
        type=int,
        default=None,
        action="store",
    )

    parser.add_argument(
        "-proxy",
        dest="proxy",
        help=(
            "Use HTTP proxy to bypass login restrictions in some countries.\n"
            "Example: -proxy http://127.0.0.1:8080"
        ),
        action="store",
    )

    parser.add_argument(
        "-output",
        dest="output",
        help=("Specify the output directory where recordings will be saved.\n"),
        action="store",
    )

    parser.add_argument(
        "-duration",
        dest="duration",
        help="Specify the duration in seconds to record the live session [Default: None].",
        type=int,
        default=None,
        action="store",
    )

    parser.add_argument(
        "-telegram",
        dest="telegram",
        action="store_true",
        help="Activate the option to upload the video to Telegram at the end "
        "of the recording.\nRequires configuring the telegram.json file",
    )

    parser.add_argument(
        "-bitrate",
        dest="bitrate",
        help="Specify the bitrate for the output file (e.g. 1000k, 1M). Default: None (keep original)",
        action="store",
    )

    parser.add_argument(
        "-ffmpeg-path",
        dest="ffmpeg_path",
        help="Specify a custom path to the ffmpeg binary. [Default: 'ffmpeg']",
        default=None,
        action="store",
    )

    parser.add_argument(
        "-ffmpeg-record",
        dest="ffmpeg_record",
        action="store_true",
        help=(
            "Record through ffmpeg (transcode to 1080p) instead of dumping FLV bytes.\n"
            "Use this when group lives or a poor uplink change resolution mid-stream."
        ),
    )

    parser.add_argument(
        "-audio-only",
        dest="audio_only",
        action="store_true",
        help="Record audio only (writes .m4a via ffmpeg).",
    )

    parser.add_argument(
        "-skip-convert",
        dest="skip_convert",
        action="store_true",
        help="Skip FLV-to-MP4 conversion after a byte-dump recording.",
    )

    parser.add_argument(
        "-keep-flv",
        dest="keep_flv",
        action="store_true",
        help="Keep the raw FLV dump after a successful convert.",
    )

    parser.add_argument(
        "-tikrec-url",
        dest="tikrec_url",
        help=(
            "Base URL for the room-id signing service.\n"
            "[Default: https://tikrec.com, or TIKREC_URL]"
        ),
        default=None,
        action="store",
    )

    parser.add_argument(
        "-chat-log",
        dest="chat_log",
        action="store_true",
        help=(
            "Write live comments to a .txt file next to the recording.\n"
            "Requires the optional TikTokLive extra: uv sync --extra chat"
        ),
    )

    parser.add_argument(
        "-no-update-check",
        dest="update_check",
        action="store_false",
        help=(
            "Disable the check for updates before running the program. "
            "By default, update checking is enabled."
        ),
    )

    args = parser.parse_args()

    return args


def validate_and_parse_args():
    args = apply_env_defaults(parse_args())

    if not args.mode:
        raise ArgsParseError(
            "Missing mode value. Please specify the mode (manual, automatic or followers)."
        )
    if args.mode not in ["manual", "automatic", "followers"]:
        raise ArgsParseError(
            "Incorrect mode value. Choose between 'manual', 'automatic' or 'followers'."
        )

    if args.mode in ["manual", "automatic"]:
        if not args.user and not args.room_id and not args.url:
            raise ArgsParseError(
                "Missing URL, username, or room ID. Please provide one of these parameters."
            )

    if args.user:
        args.user = [u.lstrip("@").strip() for u in args.user.split(",") if u.strip()]

    if args.user and len(args.user) > 1 and (args.room_id or args.url):
        raise ArgsParseError(
            "When using multiple usernames, do not provide room_id or url."
        )

    if args.url and not re.match(str(Regex.IS_TIKTOK_LIVE), args.url):
        raise ArgsParseError(
            "The provided URL does not appear to be a valid TikTok live URL."
        )

    if (
        (args.user and args.room_id)
        or (args.user and args.url)
        or (args.room_id and args.url)
    ):
        raise ArgsParseError("Please provide only one among username, room ID, or URL.")

    if args.user and len(args.user) == 1:
        args.user = args.user[0]

    if args.automatic_interval < 1:
        raise ArgsParseError(
            "Incorrect automatic_interval value. Must be one minute or more."
        )

    if args.duration is not None and args.duration < 1:
        raise ArgsParseError(
            "Incorrect duration value. Must be one second or more "
            "(omit the flag for unlimited)."
        )

    if args.tikrec_url:
        parts = urlsplit(args.tikrec_url.strip())
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise ArgsParseError("Incorrect tikrec-url. Use an http(s) URL.")

    if args.mode == "manual":
        mode = Mode.MANUAL
    elif args.mode == "automatic":
        mode = Mode.AUTOMATIC
    elif args.mode == "followers":
        mode = Mode.FOLLOWERS

    return args, mode
