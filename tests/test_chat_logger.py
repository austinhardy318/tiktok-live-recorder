import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.chat_logger import format_comment_line, require_tiktoklive  # noqa: E402
from utils.custom_exceptions import TikTokRecorderError  # noqa: E402

pytestmark = pytest.mark.unit


def test_format_comment_line_uses_unique_id():
    event = SimpleNamespace(
        user=SimpleNamespace(unique_id="alice", nickname="Ali"),
        comment="hello",
    )
    line = format_comment_line(event, now=0)
    assert line.endswith("@alice: hello\n")
    assert " @alice: hello\n" in line


def test_format_comment_line_falls_back_to_user_info():
    event = SimpleNamespace(
        user_info=SimpleNamespace(nickname="Bob"),
        comment="hi",
    )
    assert format_comment_line(event, now=0).endswith("@Bob: hi\n")


def test_require_tiktoklive_missing_package(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("TikTokLive"):
            raise ImportError("nope")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(TikTokRecorderError, match="uv sync --extra chat"):
        require_tiktoklive()
