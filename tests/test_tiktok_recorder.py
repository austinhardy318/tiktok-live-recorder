import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.tiktok_recorder import TikTokRecorder, sanitize_username  # noqa: E402
from utils.custom_exceptions import LiveNotFound, TikTokRecorderError  # noqa: E402
from utils.enums import Mode, TimeOut  # noqa: E402
from utils.recorder_config import RecorderConfig  # noqa: E402

pytestmark = pytest.mark.integration


class FakeTikTokAPI:
    def __init__(self, blacklisted=True):
        self.blacklisted = blacklisted
        self.calls = []

    def is_country_blacklisted(self):
        self.calls.append("is_country_blacklisted")
        return self.blacklisted

    def get_room_id_from_user(self, user):
        self.calls.append(f"get_room_id_from_user:{user}")
        return "1234567890"

    def get_user_from_room_id(self, room_id):
        self.calls.append(f"get_user_from_room_id:{room_id}")
        return "creator"

    def get_sec_uid(self):
        self.calls.append("get_sec_uid")
        return "sec_uid"

    def is_room_alive(self, room_id):
        self.calls.append(f"is_room_alive:{room_id}")
        return True


def test_setup_resolves_room_id_before_country_check_for_manual_user():
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.MANUAL, user="creator", cookies={})
    )
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    recorder._setup()

    assert recorder.room_id == "1234567890"
    assert fake_api.calls == [
        "get_room_id_from_user:creator",
        "is_country_blacklisted",
        "is_room_alive:1234567890",
    ]


def test_setup_keeps_followers_country_check_before_sec_uid():
    recorder = TikTokRecorder(RecorderConfig(mode=Mode.FOLLOWERS, cookies={}))
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    with pytest.raises(TikTokRecorderError, match="Captcha required"):
        recorder._setup()

    assert fake_api.calls == ["is_country_blacklisted"]


def test_setup_keeps_automatic_mode_blocked_after_room_resolution():
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.AUTOMATIC, user="creator", cookies={})
    )
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    with pytest.raises(TikTokRecorderError, match="Automatic mode is available"):
        recorder._setup()

    assert recorder.room_id == "1234567890"
    assert fake_api.calls == [
        "get_room_id_from_user:creator",
        "is_country_blacklisted",
    ]


def test_setup_keeps_manual_room_id_allowed_when_country_check_is_blocked():
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.MANUAL, room_id="1234567890", cookies={})
    )
    fake_api = FakeTikTokAPI(blacklisted=True)
    recorder.tiktok = fake_api

    recorder._setup()

    assert recorder.room_id == "1234567890"
    assert fake_api.calls == [
        "get_user_from_room_id:1234567890",
        "is_country_blacklisted",
        "is_room_alive:1234567890",
    ]


@pytest.mark.unit
def test_sanitize_username_strips_path_components():
    assert sanitize_username("../etc/passwd") == "passwd"
    assert sanitize_username("elsa8064") == "elsa8064"
    assert sanitize_username("") == "unknown"
    assert sanitize_username("bad/name") == "name"


def test_build_output_path_creates_directory_and_stays_inside(tmp_path):
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.MANUAL, user="creator", output=str(tmp_path / "out"))
    )

    path = Path(recorder._build_output_path("../etc/passwd"))

    assert path.parent == (tmp_path / "out").resolve()
    assert path.parent.is_dir()
    assert path.name.startswith("TK_passwd_")
    assert path.is_relative_to((tmp_path / "out").resolve())


def test_start_recording_uploads_converted_file(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            use_telegram=True,
        )
    )

    class LiveAPI:
        def __init__(self):
            self.alive_checks = 0

        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            self.alive_checks += 1
            return self.alive_checks == 1

        def download_live_stream(self, live_url):
            yield b"x" * 5000

    uploaded = {}

    class FakeTelegram:
        def notify(self, text):
            uploaded.setdefault("notifies", []).append(text)

        def upload(self, file_path):
            uploaded["path"] = file_path

    def fake_convert(file, bitrate=None, ffmpeg_path=None, keep_flv=False):
        out = file.replace("_flv.mp4", ".mp4")
        Path(out).write_bytes(b"mp4")
        return out

    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        fake_convert,
    )
    monkeypatch.setattr("upload.telegram.Telegram", FakeTelegram)
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")

    converted = Path(uploaded["path"])
    assert converted.parent == tmp_path.resolve()
    assert converted.name.endswith(".mp4")
    assert "_flv" not in converted.name
    assert uploaded["notifies"] == [
        "@creator is live. Recording started.",
        "@creator recording finished.",
    ]


def test_start_recording_ffmpeg_skips_byte_dump(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            ffmpeg_record=True,
            use_telegram=True,
        )
    )
    recorded = {}

    class LiveAPI:
        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            raise AssertionError("byte-dump poll should not run")

        def download_live_stream(self, live_url):
            raise AssertionError("byte dump should not run")

    class FakeTelegram:
        def notify(self, text):
            recorded.setdefault("notifies", []).append(text)

        def upload(self, file_path):
            recorded["upload"] = file_path

    def fake_ffmpeg(live_url, output, **kwargs):
        recorded["url"] = live_url
        recorded["output"] = output
        Path(output).write_bytes(b"mp4" * 2000)
        return True

    convert_calls = []
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.record_live_with_ffmpeg",
        fake_ffmpeg,
    )
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        lambda *args, **kwargs: convert_calls.append(args) or None,
    )
    monkeypatch.setattr("upload.telegram.Telegram", FakeTelegram)
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")

    assert recorded["url"] == "https://cdn/live.flv"
    assert Path(recorded["output"]).name.endswith(".mp4")
    assert "_flv" not in Path(recorded["output"]).name
    assert convert_calls == []
    assert recorded["upload"] == recorded["output"]


def test_start_recording_ffmpeg_tries_next_url(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            ffmpeg_record=True,
        )
    )
    urls = []

    class LiveAPI:
        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/a.flv", "https://cdn/b.flv"]

        def is_room_alive(self, room_id):
            return True

    def fake_ffmpeg(live_url, output, **kwargs):
        urls.append(live_url)
        if live_url.endswith("a.flv"):
            return False
        Path(output).write_bytes(b"mp4" * 2000)
        return True

    monkeypatch.setattr(
        "utils.video_management.VideoManagement.record_live_with_ffmpeg",
        fake_ffmpeg,
    )
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")
    assert urls == ["https://cdn/a.flv", "https://cdn/b.flv"]


def test_setup_does_not_replace_api_client():
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.MANUAL, user="creator", cookies={})
    )
    fake_api = FakeTikTokAPI(blacklisted=False)
    recorder.tiktok = fake_api

    recorder._setup()

    assert recorder.tiktok is fake_api


@pytest.mark.unit
def test_automatic_mode_sleeps_after_successful_recording(monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.AUTOMATIC, user="creator", automatic_interval=3)
    )
    recorder.tiktok = FakeTikTokAPI(blacklisted=False)
    recorder.manual_mode = lambda: None
    waits = []

    def fake_wait(timeout=None):
        waits.append(timeout)
        return True

    monkeypatch.setattr(recorder._stop, "wait", fake_wait)
    recorder.automatic_mode()

    assert waits == [3 * TimeOut.ONE_MINUTE]


@pytest.mark.unit
def test_followers_recordings_are_not_daemon_threads(monkeypatch):
    recorder = TikTokRecorder(RecorderConfig(mode=Mode.FOLLOWERS, cookies={}))
    started = []

    class FakeThread:
        def __init__(self, target=None, args=(), daemon=None):
            self.daemon = daemon
            started.append(self)

        def start(self):
            return None

        def is_alive(self):
            return True

        def join(self, timeout=None):
            return None

    recorder.tiktok = FakeTikTokAPI(blacklisted=False)
    recorder.tiktok.get_followers_list = lambda sec_uid: ["alice"]
    recorder.sec_uid = "sec"
    monkeypatch.setattr("core.tiktok_recorder.Thread", FakeThread)

    def fake_wait(timeout=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(recorder._stop, "wait", fake_wait)

    with pytest.raises(KeyboardInterrupt):
        recorder.followers_mode()

    assert started
    assert all(thread.daemon is False for thread in started)
    assert recorder._stop.is_set()


@pytest.mark.unit
def test_start_recording_stops_when_stop_event_is_set(tmp_path):
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.MANUAL, user="creator", output=str(tmp_path))
    )
    recorder._stop.set()

    class LiveAPI:
        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            raise AssertionError("should not poll after stop")

        def download_live_stream(self, live_url):
            raise AssertionError("should not download after stop")

    recorder.tiktok = LiveAPI()
    with pytest.raises(LiveNotFound, match="Unable to retrieve live streaming url"):
        recorder.start_recording("creator", "123")


@pytest.mark.unit
def test_automatic_mode_exits_after_interrupt(monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.AUTOMATIC, user="creator", automatic_interval=5)
    )
    recorder.tiktok = FakeTikTokAPI(blacklisted=False)

    def boom():
        raise KeyboardInterrupt

    recorder.manual_mode = boom
    waits = []
    monkeypatch.setattr(
        recorder._stop, "wait", lambda timeout=None: waits.append(timeout)
    )

    with pytest.raises(KeyboardInterrupt):
        recorder.automatic_mode()

    assert recorder._stop.is_set()
    assert waits == []


@pytest.mark.unit
def test_duration_does_not_reset_on_reconnect(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            duration=5,
        )
    )
    clock = {"now": 100.0}
    downloads = {"count": 0}

    monkeypatch.setattr("core.tiktok_recorder.time.time", lambda: clock["now"])
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        lambda *args, **kwargs: None,
    )

    class LiveAPI:
        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            return True

        def download_live_stream(self, live_url):
            downloads["count"] += 1
            if downloads["count"] > 1:
                raise AssertionError("duration should stop before reconnect")
            yield b"x" * 5000
            clock["now"] = 106.0

    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")
    assert downloads["count"] == 1


@pytest.mark.unit
def test_automatic_mode_waf_uses_short_backoff(monkeypatch):
    from utils.custom_exceptions import UserLiveError
    from utils.enums import TikTokError

    recorder = TikTokRecorder(
        RecorderConfig(mode=Mode.AUTOMATIC, user="creator", automatic_interval=5)
    )
    recorder.tiktok = FakeTikTokAPI(blacklisted=False)
    recorder.tiktok.get_room_id_from_user = lambda user: (_ for _ in ()).throw(
        UserLiveError(TikTokError.WAF_BLOCKED)
    )
    waits = []

    def fake_wait(timeout=None):
        waits.append(timeout)
        return True

    monkeypatch.setattr(recorder._stop, "wait", fake_wait)
    recorder.automatic_mode()

    assert waits == [TimeOut.WAF_RETRY]


def test_build_output_path_audio_only_uses_m4a(tmp_path):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            audio_only=True,
        )
    )

    path = Path(recorder._build_output_path("creator", flv_dump=False))
    assert path.suffix == ".m4a"
    assert path.parent == tmp_path.resolve()


def test_start_recording_skip_convert_keeps_flv_dump(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            skip_convert=True,
        )
    )
    convert_calls = []

    class LiveAPI:
        def __init__(self):
            self.alive_checks = 0

        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            self.alive_checks += 1
            return self.alive_checks == 1

        def download_live_stream(self, live_url):
            yield b"x" * 5000

    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        lambda *args, **kwargs: convert_calls.append((args, kwargs)) or None,
    )
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")

    assert convert_calls == []
    dumps = list(tmp_path.glob("TK_creator_*_flv.mp4"))
    assert len(dumps) == 1
    assert dumps[0].stat().st_size >= 5000


def test_start_recording_keep_flv_passed_to_convert(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            keep_flv=True,
        )
    )
    convert_kwargs = {}

    class LiveAPI:
        def __init__(self):
            self.alive_checks = 0

        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            self.alive_checks += 1
            return self.alive_checks == 1

        def download_live_stream(self, live_url):
            yield b"x" * 5000

    def fake_convert(file, bitrate=None, ffmpeg_path=None, keep_flv=False):
        convert_kwargs["keep_flv"] = keep_flv
        return file

    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        fake_convert,
    )
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")
    assert convert_kwargs["keep_flv"] is True


def test_start_recording_audio_only_uses_ffmpeg(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            audio_only=True,
        )
    )
    recorded = {}

    class LiveAPI:
        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            recorded["audio_only"] = audio_only
            return ["https://cdn/audio.flv?only_audio=1"]

        def is_room_alive(self, room_id):
            raise AssertionError("byte-dump poll should not run")

        def download_live_stream(self, live_url):
            raise AssertionError("byte dump should not run")

    def fake_ffmpeg(live_url, output, **kwargs):
        recorded["url"] = live_url
        recorded["output"] = output
        recorded["kwargs"] = kwargs
        Path(output).write_bytes(b"aac" * 2000)
        return True

    convert_calls = []
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.record_live_with_ffmpeg",
        fake_ffmpeg,
    )
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        lambda *args, **kwargs: convert_calls.append(args) or None,
    )
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")

    assert recorded["audio_only"] is True
    assert recorded["kwargs"]["audio_only"] is True
    assert Path(recorded["output"]).suffix == ".m4a"
    assert convert_calls == []


def test_start_recording_chat_log_starts_and_stops(tmp_path, monkeypatch):
    recorder = TikTokRecorder(
        RecorderConfig(
            mode=Mode.MANUAL,
            user="creator",
            output=str(tmp_path),
            chat_log=True,
        )
    )
    events = []

    class FakeChat:
        def __init__(self, user, path, **kwargs):
            self.user = user
            self.path = path
            events.append(("init", user, path))

        def start(self):
            events.append(("start",))

        def stop(self):
            events.append(("stop",))

    class LiveAPI:
        def __init__(self):
            self.alive_checks = 0

        def get_live_url_candidates(self, room_id, user=None, audio_only=False):
            return ["https://cdn/live.flv"]

        def is_room_alive(self, room_id):
            self.alive_checks += 1
            return self.alive_checks == 1

        def download_live_stream(self, live_url):
            yield b"x" * 5000

    monkeypatch.setattr("core.chat_logger.ChatLogger", FakeChat)
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.convert_flv_to_mp4",
        lambda *args, **kwargs: None,
    )
    recorder.tiktok = LiveAPI()
    recorder.start_recording("creator", "123")

    assert [item[0] for item in events] == ["init", "start", "stop"]
    chat_path = Path(events[0][2])
    assert chat_path.parent == tmp_path.resolve()
    assert chat_path.suffix == ".txt"
    dumps = list(tmp_path.glob("TK_creator_*_flv.mp4"))
    assert dumps
    assert dumps[0].stem.replace("_flv", "") == chat_path.stem
