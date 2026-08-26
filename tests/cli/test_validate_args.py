import sys

import pytest


from utils.args_handler import validate_and_parse_args
from utils.custom_exceptions import ArgsParseError
from utils.enums import Mode

pytestmark = pytest.mark.unit

_RECORDER_ENV = (
    "TIKTOK_USER",
    "TIKTOK_URL",
    "TIKTOK_ROOM_ID",
    "MODE",
    "AUTOMATIC_INTERVAL",
    "OUTPUT",
    "DURATION",
    "PROXY",
    "BITRATE",
    "FFMPEG_PATH",
    "FFMPEG_RECORD",
    "AUDIO_ONLY",
    "SKIP_CONVERT",
    "KEEP_FLV",
    "TIKREC_URL",
    "CHAT_LOG",
    "TELEGRAM",
)


@pytest.fixture(autouse=True)
def clear_recorder_env(monkeypatch):
    for name in _RECORDER_ENV:
        monkeypatch.delenv(name, raising=False)


def test_manual_mode_valid_with_user(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-mode", "manual", "-user", "test"]
    )
    args, mode = validate_and_parse_args()
    assert args.user == "test"
    assert mode == Mode.MANUAL


def test_automatic_mode_valid_with_user(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-mode", "automatic", "-user", "test"]
    )
    args, mode = validate_and_parse_args()
    assert args.user == "test"
    assert mode == Mode.AUTOMATIC


def test_followers_mode_valid_with_user(monkeypatch):
    # User input is not required for followers mode
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-mode", "followers", "-user", "test"]
    )
    args, mode = validate_and_parse_args()
    assert args.user == "test"
    assert mode == Mode.FOLLOWERS


def test_manual_mode_valid_without_user(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder", "-mode", "manual"])
    with pytest.raises(
        ArgsParseError,
        match="Missing URL, username, or room ID. Please provide one of these parameters.",
    ):
        validate_and_parse_args()  # Should not raise an exception


def test_automatic_mode_valid_without_user(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder", "-mode", "automatic"])
    with pytest.raises(
        ArgsParseError,
        match="Missing URL, username, or room ID. Please provide one of these parameters.",
    ):
        validate_and_parse_args()


def test_followers_mode_valid_without_user(monkeypatch):
    # User input is not required for followers mode
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder", "-mode", "followers"])
    _, mode = validate_and_parse_args()  # Should not raise an exception
    assert mode == Mode.FOLLOWERS


def test_unknown_mode(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-mode", "x", "-user", "test"]
    )
    with pytest.raises(
        ArgsParseError,
        match="Incorrect mode value. Choose between 'manual', 'automatic' or 'followers'.",
    ):
        validate_and_parse_args()  # Should raise an ArgsParseError for unknown mode


def test_input_single_user(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder", "-user", "test"])
    args, mode = validate_and_parse_args()
    assert args.user == "test"
    assert mode == Mode.MANUAL


def test_input_single_user_with_at_sign(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder", "-user", "@test"])
    args, mode = validate_and_parse_args()
    assert args.user == "test"
    assert mode == Mode.MANUAL


def test_input_multiple_users(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-user", "test,test1,test2"]
    )
    args, mode = validate_and_parse_args()
    assert args.user == ["test", "test1", "test2"]
    assert mode == Mode.MANUAL


def test_input_multiple_users_with_at_sign(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-user", "@test,@test1,@test2"]
    )
    args, mode = validate_and_parse_args()
    assert args.user == ["test", "test1", "test2"]
    assert mode == Mode.MANUAL


def test_input_user_and_room_id(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["tiktok-live-recorder", "-user", "test", "-room_id", "12345"]
    )
    with pytest.raises(
        ArgsParseError,
        match="Please provide only one among username, room ID, or URL.",
    ):
        validate_and_parse_args()


def test_input_user_and_url(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-user",
            "test",
            "-url",
            "https://www.tiktok.com/@test",
        ],
    )
    with pytest.raises(
        ArgsParseError,
        match="Please provide only one among username, room ID, or URL.",
    ):
        validate_and_parse_args()


def test_input_room_id_and_url(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-room_id",
            "12345",
            "-url",
            "https://www.tiktok.com/@test",
        ],
    )
    with pytest.raises(
        ArgsParseError,
        match="Please provide only one among username, room ID, or URL.",
    ):
        validate_and_parse_args()


def test_valid_url(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-url",
            "https://www.tiktok.com/@test",
        ],
    )
    args, mode = validate_and_parse_args()
    assert args.url == "https://www.tiktok.com/@test"
    assert mode == Mode.MANUAL


def test_invalid_url(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-url",
            "https://www.invalid-url.com/@test",
        ],
    )
    with pytest.raises(
        ArgsParseError,
        match="The provided URL does not appear to be a valid TikTok live URL.",
    ):
        validate_and_parse_args()


def test_forged_tiktok_url_is_rejected(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-url",
            "https://evil.example/www.tiktok.com",
        ],
    )
    with pytest.raises(
        ArgsParseError,
        match="The provided URL does not appear to be a valid TikTok live URL.",
    ):
        validate_and_parse_args()


def test_duration_less_than_one(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-user",
            "test",
            "-duration",
            "0",
        ],
    )
    with pytest.raises(
        ArgsParseError,
        match="Incorrect duration value. Must be one second or more",
    ):
        validate_and_parse_args()


def test_ffmpeg_record_flag(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-user",
            "test",
            "-ffmpeg-record",
        ],
    )
    args, mode = validate_and_parse_args()
    assert args.ffmpeg_record is True
    assert mode == Mode.MANUAL


def test_audio_and_convert_flags(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-user",
            "test",
            "-audio-only",
            "-skip-convert",
            "-keep-flv",
        ],
    )
    args, mode = validate_and_parse_args()
    assert args.audio_only is True
    assert args.skip_convert is True
    assert args.keep_flv is True
    assert mode == Mode.MANUAL


def test_tikrec_url_and_chat_log_flags(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-user",
            "test",
            "-tikrec-url",
            "http://127.0.0.1:3000",
            "-chat-log",
        ],
    )
    args, mode = validate_and_parse_args()
    assert args.tikrec_url == "http://127.0.0.1:3000"
    assert args.chat_log is True
    assert mode == Mode.MANUAL


def test_tikrec_url_rejects_non_http(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-user",
            "test",
            "-tikrec-url",
            "ftp://tikrec.com",
        ],
    )
    with pytest.raises(ArgsParseError, match="Incorrect tikrec-url"):
        validate_and_parse_args()


def test_automatic_interval_less_than_one(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "tiktok-live-recorder",
            "-mode",
            "automatic",
            "-user",
            "test",
            "-automatic_interval",
            "0",
        ],
    )
    with pytest.raises(
        ArgsParseError,
        match="Incorrect automatic_interval value. Must be one minute or more.",
    ):
        validate_and_parse_args()


def test_env_vars_fill_when_flags_omitted(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder"])
    monkeypatch.setenv("TIKTOK_USER", "elsa8064")
    monkeypatch.setenv("MODE", "automatic")
    monkeypatch.setenv("AUTOMATIC_INTERVAL", "7")
    monkeypatch.setenv("OUTPUT", "/output")
    monkeypatch.setenv("FFMPEG_RECORD", "true")
    monkeypatch.setenv("TELEGRAM", "1")
    args, mode = validate_and_parse_args()
    assert args.user == "elsa8064"
    assert args.output == "/output"
    assert args.automatic_interval == 7
    assert args.ffmpeg_record is True
    assert args.telegram is True
    assert mode == Mode.AUTOMATIC


def test_cli_flags_override_env(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["tiktok-live-recorder", "-user", "cliuser", "-mode", "manual"],
    )
    monkeypatch.setenv("TIKTOK_USER", "envuser")
    monkeypatch.setenv("MODE", "automatic")
    args, mode = validate_and_parse_args()
    assert args.user == "cliuser"
    assert mode == Mode.MANUAL


def test_env_automatic_interval_rejects_non_integer(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["tiktok-live-recorder", "-user", "test"])
    monkeypatch.setenv("AUTOMATIC_INTERVAL", "five")
    with pytest.raises(ArgsParseError, match="AUTOMATIC_INTERVAL"):
        validate_and_parse_args()
