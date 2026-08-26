import sys
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from http_utils.http_client import apply_scoped_cookies, redact_proxy_url  # noqa: E402

pytestmark = pytest.mark.unit


def test_scoped_cookies_stay_on_tiktok_hosts():
    session = requests.Session()
    apply_scoped_cookies(session.cookies, {"sessionid_ss": "secret"})

    third_party = session.prepare_request(
        requests.Request("GET", "https://tikrec.com/x")
    )
    assert "sessionid_ss" not in (third_party.headers.get("Cookie") or "")

    euler = session.prepare_request(
        requests.Request("GET", "https://tiktok.eulerstream.com/webcast/room_info")
    )
    assert "sessionid_ss" not in (euler.headers.get("Cookie") or "")

    tiktok = session.prepare_request(
        requests.Request("GET", "https://www.tiktok.com/@user/live")
    )
    assert "sessionid_ss=secret" in (tiktok.headers.get("Cookie") or "")

    webcast = session.prepare_request(
        requests.Request("GET", "https://webcast.tiktok.com/webcast/room/info/")
    )
    assert "sessionid_ss=secret" in (webcast.headers.get("Cookie") or "")


def test_scoped_cookies_skip_empty_values():
    session = requests.Session()
    apply_scoped_cookies(
        session.cookies, {"sessionid_ss": "", "tt-target-idc": "useast2a"}
    )

    tiktok = session.prepare_request(
        requests.Request("GET", "https://www.tiktok.com/@user/live")
    )
    cookie = tiktok.headers.get("Cookie") or ""
    assert "sessionid_ss" not in cookie
    assert "tt-target-idc=useast2a" in cookie


def test_redact_proxy_url_strips_userinfo():
    assert redact_proxy_url("http://user:pass@proxy.example:8080") == (
        "http://proxy.example:8080"
    )
    assert redact_proxy_url("http://127.0.0.1:8080") == "http://127.0.0.1:8080"
