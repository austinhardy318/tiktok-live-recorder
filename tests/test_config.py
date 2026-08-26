import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from utils.custom_exceptions import TikTokRecorderError  # noqa: E402
from utils.utils import is_termux, read_cookies, read_telegram_config  # noqa: E402


@pytest.mark.unit
def test_read_cookies_uses_env_path(tmp_path, monkeypatch):
    cookies = tmp_path / "cookies.json"
    cookies.write_text(json.dumps({"sessionid_ss": "abc"}), encoding="utf-8")
    monkeypatch.setenv("COOKIES_PATH", str(cookies))

    assert read_cookies()["sessionid_ss"] == "abc"


@pytest.mark.unit
def test_read_cookies_missing_file_is_optional(tmp_path, monkeypatch):
    monkeypatch.setenv("COOKIES_PATH", str(tmp_path / "missing.json"))

    assert read_cookies() == {}


@pytest.mark.unit
def test_read_cookies_rejects_directory(tmp_path, monkeypatch):
    cookies_dir = tmp_path / "cookies.json"
    cookies_dir.mkdir()
    monkeypatch.setenv("COOKIES_PATH", str(cookies_dir))

    with pytest.raises(TikTokRecorderError, match="directory"):
        read_cookies()


@pytest.mark.unit
def test_read_telegram_config_requires_keys(tmp_path, monkeypatch):
    config = tmp_path / "telegram.json"
    config.write_text(json.dumps({"api_id": "", "api_hash": ""}), encoding="utf-8")
    monkeypatch.setenv("TELEGRAM_CONFIG_PATH", str(config))

    with pytest.raises(TikTokRecorderError, match="missing api_id"):
        read_telegram_config()


@pytest.mark.unit
def test_read_telegram_config_requires_chat_id(tmp_path, monkeypatch):
    config = tmp_path / "telegram.json"
    config.write_text(
        json.dumps({"api_id": "1", "api_hash": "hash", "chat_id": ""}),
        encoding="utf-8",
    )
    monkeypatch.setenv("TELEGRAM_CONFIG_PATH", str(config))

    with pytest.raises(TikTokRecorderError, match="missing chat_id"):
        read_telegram_config()


@pytest.mark.unit
def test_is_termux_uses_prefix_or_version(monkeypatch):
    monkeypatch.delenv("TERMUX_VERSION", raising=False)
    monkeypatch.delenv("PREFIX", raising=False)
    assert is_termux() is False
    monkeypatch.setenv("TERMUX_VERSION", "0.118")
    assert is_termux() is True
    monkeypatch.delenv("TERMUX_VERSION", raising=False)
    monkeypatch.setenv("PREFIX", "/data/data/com.termux/files/usr")
    assert is_termux() is True
