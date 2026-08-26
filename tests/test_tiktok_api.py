import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.tiktok_api import TikTokAPI  # noqa: E402
from utils.custom_exceptions import (  # noqa: E402
    LiveNotFound,
    TikRecUnavailableError,
    TikTokRecorderError,
    UserLiveError,
)
from utils.enums import ServiceUrl, TikTokApiId  # noqa: E402

pytestmark = pytest.mark.integration


class FakeResponse:
    def __init__(self, data, status_code=200, text="", headers=None, url=""):
        self._data = data
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}
        self.url = url

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def close(self):
        pass


class FakeHttpClient:
    def __init__(self, responses):
        self.responses = responses
        self.urls = []
        self.kwargs = []

    def get(self, url, **kwargs):
        self.urls.append(url)
        self.kwargs.append(kwargs)
        payload = self.responses.pop(0)
        if isinstance(payload, dict):
            return FakeResponse(payload)
        return payload


def build_api(*responses):
    api = TikTokAPI.__new__(TikTokAPI)
    api.WEBCAST_URL = "https://webcast.tiktok.com"
    api.http_client = FakeHttpClient(list(responses))
    return api


def test_is_room_alive_rejects_fake_check_alive_positive():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {"data": {"message": "Request params error"}, "status_code": 10011},
    )

    assert api.is_room_alive("123") is False


def test_is_room_alive_accepts_confirmed_stream_room():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {
            "data": {
                "status": 2,
                "stream_url": {
                    "live_core_sdk_data": {"pull_data": {"stream_data": '{"data": {}}'}}
                },
            },
            "status_code": 0,
        },
    )

    assert api.is_room_alive("123") is True


def test_is_room_alive_accepts_paused_room():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {
            "data": {
                "status": 3,
                "stream_url": {
                    "live_core_sdk_data": {"pull_data": {"stream_data": '{"data": {}}'}}
                },
            },
            "status_code": 0,
        },
    )

    assert api.is_room_alive("123") is True


def test_is_room_alive_keeps_restricted_live_as_alive():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {"data": {}, "status_code": 4003110},
    )

    assert api.is_room_alive("123") is True


def test_is_room_alive_skips_room_info_when_check_alive_is_false():
    api = build_api({"data": [{"alive": False, "room_id": 123}], "status_code": 0})

    assert api.is_room_alive("123") is False
    assert len(api.http_client.urls) == 1


def test_is_room_alive_rejects_null_check_alive_data():
    api = build_api({"data": None, "status_code": 0})

    assert api.is_room_alive("123") is False
    assert len(api.http_client.urls) == 1


def test_is_room_alive_rejects_null_room_info_data():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {"data": None, "status_code": 0},
    )

    assert api.is_room_alive("123") is False


def test_is_room_alive_rejects_ended_room_with_stale_stream_urls():
    api = build_api(
        {"data": [{"alive": True, "room_id": 123}], "status_code": 0},
        {
            "data": {
                "status": 4,
                "finish_time": 1784118433,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {"stream_data": '{"data": {}}'}
                    },
                    "flv_pull_url": {"HD1": "https://example.com/stale.flv"},
                },
            },
            "status_code": 0,
        },
    )

    assert api.is_room_alive("123") is False


def test_get_live_url_rejects_ended_room_with_stale_stream_urls():
    api = build_api(
        {
            "data": {
                "status": 4,
                "finish_time": 1784118433,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {"stream_data": '{"data": {}}'}
                    },
                    "flv_pull_url": {"HD1": "https://example.com/stale.flv"},
                },
            },
            "status_code": 0,
        },
    )

    with pytest.raises(UserLiveError, match="not hosting a live stream"):
        api.get_live_url("123", user="creator")


def test_get_live_url_candidates_returns_ordered_unique_streams():
    api = build_api(
        {
            "data": {
                "status": 2,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {
                            "stream_data": (
                                '{"data": {'
                                '"hd": {"main": {"flv": "https://cdn/hd.flv"}},'
                                '"ld": {"main": {"flv": "https://cdn/ld.flv"}},'
                                '"ao": {"main": {"flv": "https://cdn/audio.flv"}}'
                                "}}"
                            ),
                            "options": {
                                "qualities": [
                                    {"sdk_key": "hd", "level": 3},
                                    {"sdk_key": "ld", "level": 1},
                                ]
                            },
                        }
                    },
                    "flv_pull_url": {
                        "HD1": "https://cdn/hd.flv",
                        "SD1": "https://cdn/sd.flv",
                    },
                },
            },
            "status_code": 0,
        },
    )

    assert api.get_live_url_candidates("123", user="creator") == [
        "https://cdn/hd.flv",
        "https://cdn/ld.flv",
        "https://cdn/audio.flv",
        "https://cdn/sd.flv",
    ]


def test_get_live_url_candidates_prefers_origin_from_audio_only():
    api = build_api(
        {
            "data": {
                "status": 3,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {
                            "stream_data": (
                                '{"data": {'
                                '"hd": {"main": {"flv": "https://cdn/hd.flv"}},'
                                '"ao": {"main": {"flv": '
                                '"https://cdn/audio.flv?only_audio=1&expire=9"}}'
                                "}}"
                            ),
                            "options": {
                                "qualities": [
                                    {"sdk_key": "hd", "level": 3},
                                    {"sdk_key": "ao", "level": 0},
                                ]
                            },
                        }
                    },
                    "flv_pull_url": {},
                },
            },
            "status_code": 0,
        },
    )

    candidates = api.get_live_url_candidates("123", user="creator")
    assert candidates[0] == "https://cdn/audio.flv?expire=9"
    assert all("only_audio=1" not in url for url in candidates)
    assert "https://cdn/hd.flv" in candidates


def test_get_live_url_candidates_audio_only_keeps_ao_urls():
    api = build_api(
        {
            "data": {
                "status": 2,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {
                            "stream_data": (
                                '{"data": {'
                                '"hd": {"main": {"flv": "https://cdn/hd.flv"}},'
                                '"ao": {"main": {"flv": '
                                '"https://cdn/audio.flv?only_audio=1"}}'
                                "}}"
                            ),
                            "options": {
                                "qualities": [
                                    {"sdk_key": "hd", "level": 3},
                                    {"sdk_key": "ao", "level": 0},
                                ]
                            },
                        }
                    }
                },
            },
            "status_code": 0,
        },
    )

    assert api.get_live_url_candidates("123", user="creator", audio_only=True) == [
        "https://cdn/audio.flv?only_audio=1"
    ]


def test_get_live_url_candidates_falls_through_when_qualities_missing():
    api = build_api(
        {
            "data": {
                "status": 2,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {
                            "stream_data": (
                                '{"data": {"hd": {"main": {"flv": "https://cdn/hd.flv"}}}}'
                            ),
                            "options": {"qualities": []},
                        }
                    },
                    "flv_pull_url": {"SD1": "https://cdn/sd.flv"},
                },
            },
            "status_code": 0,
        },
    )

    assert api.get_live_url_candidates("123", user="creator") == [
        "https://cdn/hd.flv",
        "https://cdn/sd.flv",
    ]


def test_get_room_and_user_from_vm_redirect():
    api = TikTokAPI.__new__(TikTokAPI)
    api.http_client = FakeHttpClient(
        [
            FakeResponse(
                {},
                status_code=302,
                headers={"Location": "https://www.tiktok.com/@elsa8064/live"},
                url="https://vm.tiktok.com/abc",
            )
        ]
    )
    api.get_room_id_from_user = lambda user: "123"

    user, room_id = api.get_room_and_user_from_url("https://vm.tiktok.com/abc")

    assert user == "elsa8064"
    assert room_id == "123"


def test_get_room_and_user_from_standard_live_url():
    api = TikTokAPI.__new__(TikTokAPI)
    api.http_client = FakeHttpClient([FakeResponse({}, status_code=200, text="")])
    api.get_room_id_from_user = lambda user: "123"

    user, room_id = api.get_room_and_user_from_url(
        "https://www.tiktok.com/@elsa8064/live"
    )

    assert user == "elsa8064"
    assert room_id == "123"


def test_get_room_and_user_redirect_without_username_is_country_block():
    api = TikTokAPI.__new__(TikTokAPI)
    api.http_client = FakeHttpClient(
        [
            FakeResponse(
                {},
                status_code=302,
                headers={"Location": "https://www.tiktok.com/login"},
            )
        ]
    )

    with pytest.raises(UserLiveError, match="Captcha required"):
        api.get_room_and_user_from_url("https://www.tiktok.com/@elsa8064/video/1")


def test_get_room_and_user_invalid_url_raises():
    api = TikTokAPI.__new__(TikTokAPI)
    api.http_client = FakeHttpClient([FakeResponse({}, status_code=200, text="")])

    with pytest.raises(LiveNotFound, match="not a valid TikTok live stream"):
        api.get_room_and_user_from_url("https://example.com/not-tiktok")


def test_download_live_stream_closes_response():
    api = TikTokAPI.__new__(TikTokAPI)

    class StreamResponse:
        def __init__(self):
            self.closed = False

        def iter_content(self, chunk_size=4096):
            yield b"abc"

        def close(self):
            self.closed = True

    response = StreamResponse()

    class StreamClient:
        def get(self, _url, **_kwargs):
            return response

    api._http_client_stream = StreamClient()
    chunks = list(api.download_live_stream("https://cdn/live.flv"))

    assert chunks == [b"abc"]
    assert response.closed is True


@pytest.mark.unit
def test_signed_path_must_be_same_origin():
    assert TikTokAPI._is_safe_signed_path("/api/live/user/room/") is True
    assert TikTokAPI._is_safe_signed_path("https://evil.example/x") is False
    assert TikTokAPI._is_safe_signed_path("//evil.example/x") is False
    assert TikTokAPI._is_safe_signed_path("/api/../secret") is False
    assert TikTokAPI._is_safe_signed_path(None) is False


@pytest.mark.unit
def test_tiktok_api_uses_one_http_client(monkeypatch):
    created = []

    class FakeClient:
        def __init__(self, proxy, cookies):
            created.append((proxy, cookies))
            self.req = object()
            self.req_stream = object()
            self.req_public = object()

    monkeypatch.setattr("core.tiktok_api.HttpClient", FakeClient)
    TikTokAPI(proxy=None, cookies={})

    assert len(created) == 1


@pytest.mark.unit
def test_followers_list_uses_session_token_not_frozen_fingerprint():
    api = TikTokAPI.__new__(TikTokAPI)
    api.BASE_URL = "https://www.tiktok.com"

    class CookieJar:
        def get(self, key):
            return "fresh-token" if key == "msToken" else None

    class ListResponse:
        status_code = 200
        content = b'{"userList":[]}'
        cookies = CookieJar()

        def json(self):
            return {
                "userList": [{"user": {"uniqueId": "alice"}}],
                "hasMore": False,
                "minCursor": 0,
            }

    client = FakeHttpClient([ListResponse()])
    client.cookies = CookieJar()
    api.http_client = client

    assert api.get_followers_list("sec123") == ["alice"]
    assert client.kwargs[0]["params"]["msToken"] == "fresh-token"
    assert client.kwargs[0]["params"]["aid"] == TikTokApiId.AID
    assert "verifyFp" not in client.kwargs[0]["params"]


@pytest.mark.unit
def test_get_room_id_falls_back_when_tikrec_fails():
    api = TikTokAPI.__new__(TikTokAPI)
    api._tikrec_get_room_id_signed_url = lambda user: (_ for _ in ()).throw(
        TikRecUnavailableError("down")
    )
    api._old_get_room_id_from_user = lambda user: "999"

    assert api.get_room_id_from_user("bob") == "999"


@pytest.mark.unit
def test_get_room_id_errors_when_both_lookups_fail():
    api = TikTokAPI.__new__(TikTokAPI)
    api._tikrec_get_room_id_signed_url = lambda user: (_ for _ in ()).throw(
        TikRecUnavailableError("down")
    )
    api._old_get_room_id_from_user = lambda user: (_ for _ in ()).throw(
        UserLiveError("unsigned failed")
    )

    with pytest.raises(UserLiveError, match="unsigned lookup failed"):
        api.get_room_id_from_user("bob")


def test_is_room_alive_treats_html_as_not_live():
    api = build_api(FakeResponse(ValueError("No JSON object"), text="<html>"))

    assert api.is_room_alive("123") is False


def test_private_account_message_in_json_value():
    api = build_api(
        {
            "data": {"message": "This account is private"},
            "status_code": 0,
        }
    )

    with pytest.raises(UserLiveError, match="Account is private"):
        api.get_user_from_room_id("123")


def test_get_live_url_skips_hls_candidates():
    api = build_api(
        {
            "data": {
                "status": 2,
                "stream_url": {
                    "live_core_sdk_data": {
                        "pull_data": {
                            "stream_data": (
                                '{"data": {"hd": {"main": {'
                                '"flv": "https://cdn/hd.flv",'
                                '"hls": "https://cdn/hd.m3u8"}}}}'
                            ),
                            "options": {
                                "qualities": [
                                    {"sdk_key": "hd", "level": 3},
                                    {"level": 1},
                                ]
                            },
                        }
                    },
                    "hls_pull_url": "https://cdn/legacy.m3u8",
                    "rtmp_pull_url": "rtmp://cdn/live",
                },
            },
            "status_code": 0,
        },
    )

    assert api.get_live_url_candidates("123", user="creator") == [
        "https://cdn/hd.flv",
    ]


def test_get_room_and_user_301_without_username_is_country_block():
    api = TikTokAPI.__new__(TikTokAPI)
    api.http_client = FakeHttpClient(
        [
            FakeResponse(
                {},
                status_code=301,
                headers={"Location": "https://www.tiktok.com/login"},
            )
        ]
    )

    with pytest.raises(UserLiveError, match="Captcha required"):
        api.get_room_and_user_from_url("https://www.tiktok.com/@elsa8064/video/1")


@pytest.mark.unit
def test_normalize_tikrec_url_strips_slash_and_rejects_bad_scheme():
    assert TikTokAPI._normalize_tikrec_url(None) == str(ServiceUrl.TIKREC)
    assert TikTokAPI._normalize_tikrec_url("http://127.0.0.1:3000/") == (
        "http://127.0.0.1:3000"
    )
    with pytest.raises(TikTokRecorderError, match="Invalid tikrec URL"):
        TikTokAPI._normalize_tikrec_url("ftp://tikrec.com")


def test_tiktok_api_uses_custom_tikrec_url(monkeypatch):
    class FakeClient:
        def __init__(self, proxy, cookies):
            self.req = object()
            self.req_stream = object()
            self.req_public = object()

    monkeypatch.setattr("core.tiktok_api.HttpClient", FakeClient)
    api = TikTokAPI(proxy=None, cookies={}, tikrec_url="http://127.0.0.1:3000/signer/")
    assert api.TIKREC_API == "http://127.0.0.1:3000/signer"


def test_tiktok_api_uses_tikrec_env(monkeypatch):
    class FakeClient:
        def __init__(self, proxy, cookies):
            self.req = object()
            self.req_stream = object()
            self.req_public = object()

    monkeypatch.setattr("core.tiktok_api.HttpClient", FakeClient)
    monkeypatch.setenv("TIKREC_URL", "http://localhost:9")
    api = TikTokAPI(proxy=None, cookies={})
    assert api.TIKREC_API == "http://localhost:9"


def test_tikrec_uses_public_client():
    api = TikTokAPI.__new__(TikTokAPI)
    api.TIKREC_API = "https://tikrec.com"
    api.BASE_URL = "https://www.tiktok.com"
    public = FakeHttpClient([FakeResponse({"signed_path": "/api/live/user/room/?x=1"})])
    authed = FakeHttpClient([])
    api.http_client_public = public
    api.http_client = authed

    url = api._tikrec_get_room_id_signed_url("bob")

    assert url == "https://www.tiktok.com/api/live/user/room/?x=1"
    assert public.urls[0].startswith("https://tikrec.com")
    assert authed.urls == []
