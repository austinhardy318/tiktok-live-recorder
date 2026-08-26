import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from utils.video_management import (  # noqa: E402
    FFMPEG_SCALE_FILTER,
    VideoManagement,
    build_ffmpeg_record_command,
    format_ffmpeg_error,
    stop_ffmpeg_process,
)

pytestmark = pytest.mark.unit


def test_format_ffmpeg_error_none_stderr():
    class Err(Exception):
        stderr = None

    assert format_ffmpeg_error(Err("boom")) == "boom"


def test_format_ffmpeg_error_decodes_bytes():
    class Err(Exception):
        stderr = b"bad stream"

    assert format_ffmpeg_error(Err("ignored")) == "bad stream"


def test_convert_handles_none_stderr(tmp_path, monkeypatch):
    src = tmp_path / "clip_flv.mp4"
    src.write_bytes(b"data")

    class FakeError(Exception):
        stderr = None

    class Runner:
        def output(self, *args, **kwargs):
            return self

        def overwrite_output(self):
            return self

        def run(self, **kwargs):
            raise FakeError("fail")

    monkeypatch.setattr("utils.video_management.ffmpeg.Error", FakeError)
    monkeypatch.setattr(
        "utils.video_management.ffmpeg.input", lambda *args, **kwargs: Runner()
    )
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.wait_for_file_release",
        lambda *args, **kwargs: True,
    )

    assert VideoManagement.convert_flv_to_mp4(str(src)) is None
    assert src.exists()


def test_convert_keep_flv_leaves_source(tmp_path, monkeypatch):
    src = tmp_path / "clip_flv.mp4"
    src.write_bytes(b"data")

    class Runner:
        def output(self, *args, **kwargs):
            Path(args[0]).write_bytes(b"mp4")
            return self

        def overwrite_output(self):
            return self

        def run(self, **kwargs):
            return None

    monkeypatch.setattr(
        "utils.video_management.ffmpeg.input", lambda *args, **kwargs: Runner()
    )
    monkeypatch.setattr(
        "utils.video_management.VideoManagement.wait_for_file_release",
        lambda *args, **kwargs: True,
    )

    out = VideoManagement.convert_flv_to_mp4(str(src), keep_flv=True)
    assert out == str(tmp_path / "clip.mp4")
    assert src.exists()
    assert Path(out).exists()


def test_build_ffmpeg_record_command_transcodes_to_1080p():
    cmd = build_ffmpeg_record_command(
        "https://cdn/live.flv",
        "out.mp4",
        proxy="http://127.0.0.1:8080",
        duration=60,
        bitrate="2M",
    )
    assert cmd[0] == "ffmpeg"
    assert "-reconnect" in cmd
    assert "-i" in cmd
    assert cmd[cmd.index("-i") + 1] == "https://cdn/live.flv"
    assert FFMPEG_SCALE_FILTER in cmd
    assert "libx264" in cmd
    assert cmd[cmd.index("-t") + 1] == "60"
    assert cmd[cmd.index("-b:v") + 1] == "2M"
    assert cmd[cmd.index("-http_proxy") + 1] == "http://127.0.0.1:8080"
    assert "-crf" not in cmd


def test_build_ffmpeg_record_command_uses_crf_without_bitrate():
    cmd = build_ffmpeg_record_command("https://cdn/live.flv", "out.mp4")
    assert cmd[cmd.index("-crf") + 1] == "23"


def test_build_ffmpeg_record_command_audio_only():
    cmd = build_ffmpeg_record_command(
        "https://cdn/audio.flv?only_audio=1",
        "out.m4a",
        audio_only=True,
    )
    assert "-vn" in cmd
    assert "aac" in cmd
    assert "libx264" not in cmd
    assert FFMPEG_SCALE_FILTER not in cmd
    assert cmd[-1] == "out.m4a"


def test_stop_ffmpeg_process_sends_q():
    class FakeStdin:
        def __init__(self):
            self.writes = []
            self.closed = False

        def write(self, data):
            self.writes.append(data)

        def flush(self):
            return None

        def close(self):
            self.closed = True

    class FakeProc:
        def __init__(self):
            self.stdin = FakeStdin()
            self.killed = False

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            self.killed = True

        def kill(self):
            self.killed = True

    proc = FakeProc()
    stop_ffmpeg_process(proc)
    assert proc.stdin.writes == [b"q"]
    assert proc.stdin.closed is True
    assert proc.killed is False


def test_record_live_with_ffmpeg_keeps_large_output(tmp_path, monkeypatch):
    output = tmp_path / "live.mp4"

    class FakeProc:
        returncode = 0
        stdin = None
        stderr = None

        def poll(self):
            output.write_bytes(b"x" * 5000)
            return 0

    monkeypatch.setattr(
        "utils.video_management.subprocess.Popen", lambda *a, **k: FakeProc()
    )
    assert VideoManagement.record_live_with_ffmpeg("https://cdn/live.flv", str(output))
    assert output.exists()


def test_record_live_with_ffmpeg_deletes_tiny_output(tmp_path, monkeypatch):
    output = tmp_path / "live.mp4"

    class FakeProc:
        returncode = 1
        stdin = None
        stderr = None

        def poll(self):
            output.write_bytes(b"tiny")
            return 1

    monkeypatch.setattr(
        "utils.video_management.subprocess.Popen", lambda *a, **k: FakeProc()
    )
    assert (
        VideoManagement.record_live_with_ffmpeg("https://cdn/live.flv", str(output))
        is False
    )
    assert not output.exists()
