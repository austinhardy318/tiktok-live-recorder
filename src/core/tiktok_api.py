import html
import json
import os
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from http_utils.http_client import HttpClient
from utils.enums import (
    ServiceUrl,
    StatusCode,
    TikTokApiId,
    TikTokApiQuery,
    TikTokError,
)
from utils.logger_manager import logger
from utils.custom_exceptions import (
    UserLiveError,
    TikTokRecorderError,
    LiveNotFound,
    TikRecUnavailableError,
)


class TikTokAPI:
    def __init__(self, proxy, cookies, tikrec_url: str | None = None):
        self.BASE_URL = "https://www.tiktok.com"
        self.WEBCAST_URL = "https://webcast.tiktok.com"
        self.EULER_API = "https://tiktok.eulerstream.com"
        self.TIKREC_API = self._normalize_tikrec_url(
            tikrec_url or os.environ.get("TIKREC_URL")
        )

        client = HttpClient(proxy, cookies)
        self.http_client = client.req
        self.http_client_public = client.req_public
        self._http_client_stream = client.req_stream

    @staticmethod
    def _normalize_tikrec_url(url: str | None) -> str:
        """Return a slash-stripped http(s) tikrec base URL."""
        raw = (url or "").strip() or str(ServiceUrl.TIKREC)
        parts = urlsplit(raw)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise TikTokRecorderError(
                "Invalid tikrec URL. Use an http(s) base such as https://tikrec.com."
            )
        path = parts.path.rstrip("/")
        return urlunsplit((parts.scheme, parts.netloc, path, "", ""))

    @staticmethod
    def _response_json(response, context: str = "TikTok"):
        """Parse JSON or raise a retryable UserLiveError."""
        try:
            return response.json()
        except (ValueError, TypeError) as exc:
            raise UserLiveError(f"{context} returned a non-JSON response.") from exc

    @staticmethod
    def _json_contains(data, text: str) -> bool:
        try:
            return text in json.dumps(data)
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _is_hls_url(url: str) -> bool:
        return ".m3u8" in url.lower()

    @staticmethod
    def _is_rtmp_url(url: str) -> bool:
        lower = url.lower()
        return lower.startswith("rtmp://") or lower.startswith("rtmps://")

    @staticmethod
    def _is_active_room_status(room_status) -> bool:
        """Live (2) and paused (3) are still a recording target."""
        if room_status is None:
            return True
        status = str(room_status)
        return status in (
            str(TikTokApiId.LIVE_ROOM_STATUS),
            str(TikTokApiId.LIVE_ROOM_PAUSED),
        )

    @staticmethod
    def _is_audio_only_url(url: str) -> bool:
        query = dict(parse_qsl(urlsplit(url).query, keep_blank_values=True))
        return query.get("only_audio") == "1"

    @staticmethod
    def _origin_flv_from_audio_only(url: str) -> str | None:
        """Drop only_audio=1 so the ao FLV can be origin / 1080p video."""
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        if query.get("only_audio") != "1":
            return None
        query.pop("only_audio", None)
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment)
        )

    def _room_info_url(self, room_id: str) -> str:
        return (
            f"{self.WEBCAST_URL}/webcast/room/info/"
            f"?aid={TikTokApiId.AID}&room_id={room_id}"
        )

    def is_country_blacklisted(self) -> bool:
        """
        Checks if the user is in a blacklisted country that requires login
        """
        response = self.http_client.get(f"{self.BASE_URL}/live", allow_redirects=False)

        return response.status_code == StatusCode.REDIRECT

    def is_room_alive(self, room_id: str) -> bool:
        """
        Checking whether the user is live.
        """
        if not room_id:
            raise UserLiveError(TikTokError.USER_NOT_CURRENTLY_LIVE)

        try:
            alive_data = self._response_json(
                self.http_client.get(
                    f"{self.WEBCAST_URL}/webcast/room/check_alive/"
                    f"?aid={TikTokApiId.AID}&region={TikTokApiQuery.REGION}"
                    f"&room_ids={room_id}&user_is_login=true"
                )
            )
        except UserLiveError:
            return False

        data_list = alive_data.get("data")
        if (
            not isinstance(data_list, list)
            or not data_list
            or not isinstance(data_list[0], dict)
            or not data_list[0].get("alive", False)
        ):
            return False

        try:
            room_info = self._response_json(
                self.http_client.get(self._room_info_url(room_id))
            )
        except UserLiveError:
            return False

        status_code = room_info.get("status_code", 0)
        if status_code == TikTokApiId.WAF_RESTRICTED:
            return True

        if status_code != 0:
            return False

        room_data = room_info.get("data") or {}
        room_status = room_data.get("status")
        if not self._is_active_room_status(room_status):
            return False

        stream_url = room_data.get("stream_url") or {}
        sdk_stream_data = (
            (stream_url.get("live_core_sdk_data") or {})
            .get("pull_data", {})
            .get("stream_data")
        )

        return bool(
            sdk_stream_data
            or stream_url.get("flv_pull_url")
            or stream_url.get("hls_pull_url")
            or stream_url.get("hls_pull_url_map")
            or stream_url.get("rtmp_pull_url")
        )

    def get_sec_uid(self):
        """
        Returns the sec_uid of the authenticated user.
        """
        response = self.http_client.get(f"{self.BASE_URL}/foryou")

        sec_uid = re.search('"secUid":"(.*?)",', response.text)
        if sec_uid:
            sec_uid = sec_uid.group(1)

        return sec_uid

    def get_user_from_room_id(self, room_id) -> str:
        """
        Given a room_id, I get the username
        """
        data = self._response_json(self.http_client.get(self._room_info_url(room_id)))

        if self._json_contains(data, "Follow the creator to watch their LIVE"):
            raise UserLiveError(TikTokError.ACCOUNT_PRIVATE_FOLLOW)

        if self._json_contains(data, "This account is private"):
            raise UserLiveError(TikTokError.ACCOUNT_PRIVATE)

        display_id = data.get("data", {}).get("owner", {}).get("display_id")
        if display_id is None:
            raise TikTokRecorderError(TikTokError.USERNAME_ERROR)

        return display_id

    @staticmethod
    def _username_from_live_hint(url: str = "", html: str = "") -> str | None:
        match = re.search(
            r"(?:https?://)?(?:www\.)?tiktok\.com/@([^/?#]+)/live",
            url or "",
            re.IGNORECASE,
        )
        if match:
            return match.group(1)
        matches = re.findall(r"com/@([^/?#]+)/live", html or "")
        return matches[0] if matches else None

    def get_room_and_user_from_url(self, live_url: str):
        """
        Given a url, get user and room_id.
        """
        response = self.http_client.get(live_url, allow_redirects=False)
        content = getattr(response, "text", "") or ""
        headers = getattr(response, "headers", None) or {}
        location = headers.get("Location") or headers.get("location") or ""
        final_url = getattr(response, "url", live_url) or live_url

        user = (
            self._username_from_live_hint(live_url)
            or self._username_from_live_hint(location)
            or self._username_from_live_hint(final_url)
            or self._username_from_live_hint(html=content)
        )

        if response.status_code in (StatusCode.REDIRECT, StatusCode.MOVED) and not user:
            raise UserLiveError(TikTokError.COUNTRY_BLACKLISTED)

        if not user:
            raise LiveNotFound(TikTokError.INVALID_TIKTOK_LIVE_URL)

        room_id = self.get_room_id_from_user(user)

        return user, room_id

    def _old_get_room_id_from_user(self, user: str) -> str:
        params = {"uniqueId": user, "giftInfo": "false"}

        response = self.http_client_public.get(
            f"{self.EULER_API}/webcast/room_info",
            params=params,
            headers={"x-api-key": ""},
        )

        if response.status_code != 200:
            raise UserLiveError(TikTokError.ROOM_ID_ERROR)

        data = self._response_json(response, context="Euler")

        room_id = data.get("data", {}).get("room_info", {}).get("id")
        if not room_id:
            raise UserLiveError(TikTokError.ROOM_ID_ERROR)

        return room_id

    def _tikrec_get_room_id_signed_url(self, user: str) -> str:
        try:
            response = self.http_client_public.get(
                f"{self.TIKREC_API}/tiktok/room/api/sign",
                params={"unique_id": user},
            )
            response.raise_for_status()
        except Exception as e:
            raise TikRecUnavailableError(
                f"tikrec signing service is unreachable: {e}"
            ) from e

        try:
            data = response.json()
        except ValueError as e:
            raise TikRecUnavailableError(
                "tikrec signing service returned an invalid response "
                "(expected JSON, got something else — the service may be down)."
            ) from e

        signed_path = data.get("signed_path")
        if not self._is_safe_signed_path(signed_path):
            raise TikRecUnavailableError(
                "tikrec signing service returned an unsafe or missing signed_path "
                "(the service may be down or overloaded)."
            )

        return f"{self.BASE_URL}{signed_path}"

    @staticmethod
    def _is_safe_signed_path(signed_path: object) -> bool:
        if not isinstance(signed_path, str):
            return False
        if not signed_path.startswith("/") or signed_path.startswith("//"):
            return False
        if "://" in signed_path or ".." in signed_path:
            return False
        return True

    def get_room_id_from_user(self, user: str) -> str | None:
        """Given a username, get the room_id."""
        try:
            signed_url = self._tikrec_get_room_id_signed_url(user)
        except TikRecUnavailableError as e:
            logger.warning(
                f"[!] tikrec is unavailable ({e}). "
                "Falling back to unsigned API — recording continues but may be less reliable."
            )
            try:
                return self._old_get_room_id_from_user(user)
            except UserLiveError as fallback_error:
                raise UserLiveError(
                    f"{TikTokError.ROOM_ID_ERROR} "
                    "(tikrec unavailable and unsigned lookup failed)."
                ) from fallback_error

        response = self.http_client.get(signed_url)
        content = response.text

        if not content or "Please wait" in content:
            raise UserLiveError(TikTokError.WAF_BLOCKED)

        data = self._response_json(response)
        room_id = (data.get("data") or {}).get("user", {}).get("roomId")
        if not room_id:
            logger.info("No room ID for this user (not currently live).")
        return room_id

    def _session_ms_token(self) -> str | None:
        cookies = getattr(self.http_client, "cookies", None)
        if cookies is not None:
            token = cookies.get("msToken")
            if token:
                return token
        response = self.http_client.get(f"{self.BASE_URL}/foryou")
        return response.cookies.get("msToken")

    def get_followers_list(self, sec_uid) -> list:
        """
        Returns all followers for the authenticated user by paginating
        """
        followers = []
        cursor = 0
        has_more = True

        ms_token = self._session_ms_token()
        if not ms_token:
            raise UserLiveError(
                "Failed to retrieve msToken. Sign in with cookies.json."
            )

        while has_more:
            params = {
                "aid": TikTokApiId.AID,
                "app_name": "tiktok_web",
                "device_platform": "web_pc",
                "user_is_login": "true",
                "count": "20",
                "secUid": sec_uid,
                "minCursor": cursor,
                "maxCursor": cursor,
                "msToken": ms_token,
            }
            response = self.http_client.get(
                f"{self.BASE_URL}/api/user/list/",
                params=params,
            )

            if response.status_code != StatusCode.OK:
                raise UserLiveError("Failed to retrieve followers list.")

            if not response.content:
                raise UserLiveError("Empty response from TikTok followers API.")

            data = self._response_json(response)
            user_list = data.get("userList", [])

            for user in user_list:
                username = user.get("user", {}).get("uniqueId")
                if username:
                    followers.append(username)

            has_more = data.get("hasMore", False)
            new_cursor = data.get("minCursor", 0)

            if new_cursor == cursor:
                break

            cursor = new_cursor

        if not followers:
            raise UserLiveError("Followers list is empty. Sign in with cookies.json.")

        return followers

    def _get_stream_url_from_page(self, user: str) -> str | None:
        """
        Fallback: fetch the live page HTML and extract the stream URL directly.
        Used when the webcast API returns a WAF/access restriction status.
        """
        try:
            live_page_url = f"{self.BASE_URL}/@{user}/live"
            response = self.http_client.get(live_page_url)
            content = response.text

            flv_matches = re.findall(r'https?://[^\s"\'<>]+\.flv[^\s"\'<>]*', content)
            if flv_matches:
                # Prefer original (_or4) or SD quality
                for url in flv_matches:
                    url = html.unescape(url.rstrip("\\"))
                    if "_or4" in url or "_sd" in url:
                        logger.info("Found a stream URL on the live page.")
                        return url
                return html.unescape(flv_matches[0].rstrip("\\"))

            return None
        except Exception as e:
            logger.warning(f"Failed to extract stream URL from page: {e}")
            return None

    def _add_live_url_candidate(
        self,
        candidates: list[str],
        url: str | None,
        *,
        audio_only: bool = False,
    ) -> None:
        if not url or url in candidates:
            return
        if self._is_hls_url(url) or self._is_rtmp_url(url):
            return
        if self._is_audio_only_url(url):
            if audio_only:
                candidates.append(url)
            else:
                origin = self._origin_flv_from_audio_only(url)
                if origin and origin not in candidates:
                    candidates.insert(0, origin)
            return
        if audio_only:
            return
        candidates.append(url)

    def get_live_urls(
        self, room_id: str, user: str = None, audio_only: bool = False
    ) -> list[str]:
        """
        Return candidate FLV CDN URLs for the streaming.
        If the API returns a WAF restriction status and a username is provided,
        falls back to scraping the live page directly.
        """
        data = self._response_json(self.http_client.get(self._room_info_url(room_id)))

        if self._json_contains(data, "This account is private"):
            raise UserLiveError(TikTokError.ACCOUNT_PRIVATE)

        status_code = data.get("status_code", 0)

        if status_code == TikTokApiId.WAF_RESTRICTED:
            if user:
                logger.info(
                    "API blocked by WAF. Trying fallback: extract stream URL from live page..."
                )
                fallback_url = self._get_stream_url_from_page(user)
                if fallback_url:
                    return [fallback_url]

            raise UserLiveError(TikTokError.LIVE_RESTRICTION)

        room_data = data.get("data") or {}
        room_status = room_data.get("status")
        if not self._is_active_room_status(room_status):
            raise UserLiveError(TikTokError.USER_NOT_CURRENTLY_LIVE)

        stream_url = room_data.get("stream_url", {})

        sdk_data_str = (
            stream_url.get("live_core_sdk_data", {})
            .get("pull_data", {})
            .get("stream_data")
        )
        candidates = []
        sdk_data = None
        if sdk_data_str:
            try:
                parsed = json.loads(sdk_data_str)
                if isinstance(parsed, dict):
                    sdk_data = parsed.get("data") or {}
            except (json.JSONDecodeError, TypeError, ValueError):
                logger.warning("Invalid SDK stream data. Falling back to legacy URLs.")

        if not sdk_data:
            logger.warning("No SDK stream data found. Falling back to legacy URLs.")
            flv_pull_url = stream_url.get("flv_pull_url", {})
            for key in ("FULL_HD1", "HD1", "SD2", "SD1"):
                self._add_live_url_candidate(
                    candidates, flv_pull_url.get(key), audio_only=audio_only
                )
            return candidates

        qualities = (
            stream_url.get("live_core_sdk_data", {})
            .get("pull_data", {})
            .get("options", {})
            .get("qualities", [])
        )
        level_map = {}
        for quality in qualities:
            if not isinstance(quality, dict):
                continue
            sdk_key = quality.get("sdk_key")
            if sdk_key is None:
                continue
            level_map[sdk_key] = quality.get("level", -1)
        if level_map:
            ordered_sdk_keys = sorted(
                sdk_data.keys(),
                key=lambda key: level_map.get(key, -1),
                reverse=True,
            )
        else:
            logger.warning(
                "No qualities found in the stream data. Using SDK keys and legacy URLs."
            )
            ordered_sdk_keys = list(sdk_data.keys())
        for sdk_key in ordered_sdk_keys:
            entry = sdk_data[sdk_key]
            stream_main = entry.get("main", {})
            self._add_live_url_candidate(
                candidates, stream_main.get("flv"), audio_only=audio_only
            )

        flv_pull_url = stream_url.get("flv_pull_url", {})
        for key in ("FULL_HD1", "HD1", "SD2", "SD1"):
            self._add_live_url_candidate(
                candidates, flv_pull_url.get(key), audio_only=audio_only
            )

        return candidates

    def get_live_url(
        self, room_id: str, user: str = None, audio_only: bool = False
    ) -> str | None:
        """Return the first candidate CDN URL for the streaming."""
        live_urls = self.get_live_urls(room_id, user=user, audio_only=audio_only)
        if live_urls:
            return live_urls[0]
        return None

    def get_live_url_candidates(
        self, room_id: str, user: str = None, audio_only: bool = False
    ) -> list[str]:
        """Return candidate CDN URLs for the streaming."""
        return self.get_live_urls(room_id, user=user, audio_only=audio_only)

    def download_live_stream(self, live_url: str):
        """Generator that returns the live stream for a given room_id."""
        stream = self._http_client_stream.get(live_url, stream=True)
        try:
            for chunk in stream.iter_content(chunk_size=4096):
                if chunk:
                    yield chunk
        finally:
            stream.close()
