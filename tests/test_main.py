import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from main import record_user  # noqa: E402
from utils.custom_exceptions import UserLiveError  # noqa: E402
from utils.enums import Mode  # noqa: E402
from utils.recorder_config import RecorderConfig  # noqa: E402


@pytest.mark.unit
def test_record_user_logs_offline_without_raising(monkeypatch):
    class OfflineRecorder:
        def __init__(self, _config):
            pass

        def run(self):
            raise UserLiveError("@elsa8064: The user is not hosting a live stream")

    monkeypatch.setattr("core.tiktok_recorder.TikTokRecorder", OfflineRecorder)

    record_user(RecorderConfig(mode=Mode.MANUAL, user="elsa8064"))


@pytest.mark.unit
def test_record_user_reraises_unexpected_errors(monkeypatch):
    class BrokenRecorder:
        def __init__(self, _config):
            pass

        def run(self):
            raise RuntimeError("boom")

    monkeypatch.setattr("core.tiktok_recorder.TikTokRecorder", BrokenRecorder)

    with pytest.raises(RuntimeError, match="boom"):
        record_user(RecorderConfig(mode=Mode.MANUAL, user="elsa8064"))


@pytest.mark.unit
def test_run_recordings_exits_when_a_child_fails(monkeypatch):
    from types import SimpleNamespace

    from main import run_recordings

    class FakeProcess:
        def __init__(self, target=None, args=()):
            self.exitcode = 2

        def start(self):
            return None

        def join(self):
            return None

        def is_alive(self):
            return False

    monkeypatch.setattr("main.multiprocessing.Process", FakeProcess)
    monkeypatch.setattr("main._build_config", lambda *args, **kwargs: object())

    args = SimpleNamespace(user=["alice", "bob"])
    with pytest.raises(SystemExit) as exc:
        run_recordings(args, Mode.MANUAL, {})
    assert exc.value.code == 1
