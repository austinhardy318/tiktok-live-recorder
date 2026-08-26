from http.cookiejar import Cookie
from urllib.parse import urlsplit, urlunsplit

import requests
from requests import RequestException

from utils.custom_exceptions import NetworkError
from utils.enums import StatusCode, TimeOut
from utils.logger_manager import logger
from utils.utils import is_termux

TIKTOK_COOKIE_DOMAIN = ".tiktok.com"
_API_TIMEOUT = (TimeOut.HTTP_CONNECT, TimeOut.HTTP_READ)
_STREAM_TIMEOUT = (TimeOut.HTTP_CONNECT, TimeOut.STREAM_READ)


class SessionWithTimeout:
    """Forward a session and apply a default timeout on GET."""

    def __init__(self, session, timeout):
        self._session = session
        self._timeout = timeout

    def get(self, *args, **kwargs):
        kwargs.setdefault("timeout", self._timeout)
        return self._session.get(*args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._session, name)


def apply_scoped_cookies(jar, cookies: dict | None) -> None:
    """Attach cookies so they are sent only to TikTok hosts."""
    if not cookies:
        return
    for name, value in cookies.items():
        if value is None:
            continue
        cookie = Cookie(
            version=0,
            name=str(name),
            value=str(value),
            port=None,
            port_specified=False,
            domain=TIKTOK_COOKIE_DOMAIN,
            domain_specified=True,
            domain_initial_dot=True,
            path="/",
            path_specified=True,
            secure=True,
            expires=None,
            discard=True,
            comment=None,
            comment_url=None,
            rest={},
            rfc2109=False,
        )
        jar.set_cookie(cookie)


def redact_proxy_url(proxy: str) -> str:
    """Return a proxy URL with userinfo stripped for logs."""
    parts = urlsplit(proxy)
    if not parts.username and not parts.password:
        return proxy
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path, parts.query, parts.fragment))


class HttpClient:
    def __init__(self, proxy=None, cookies=None):
        self.req = None
        self.req_stream = requests
        self.req_public = None

        self.proxy = proxy
        self.cookies = cookies
        self.headers = {
            "Sec-Ch-Ua": '"Not/A)Brand";v="8", "Chromium";v="126"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Accept-Language": "en-US",
            "Upgrade-Insecure-Requests": "1",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.6478.127 Safari/537.36"
            ),
            "Accept": (
                "text/html,application/xhtml+xml,application/xml;q=0.9,"
                "image/avif,image/webp,image/apng,application/json,"
                "text/plain,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"
            ),
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-User": "?1",
            "Sec-Fetch-Dest": "document",
            "Priority": "u=0, i",
            "Referer": "https://www.tiktok.com/",
            "Origin": "https://www.tiktok.com",
        }

        self.configure_session()

    def _new_api_session(self):
        if is_termux():
            return requests.Session()
        from curl_cffi import CurlOpt, CurlSslVersion, Session

        return Session(
            impersonate="chrome136",
            http_version="v1",
            curl_options={CurlOpt.SSLVERSION: CurlSslVersion.TLSv1_2},
        )

    def configure_session(self) -> None:
        api_session = self._new_api_session()
        public_session = self._new_api_session()
        stream_session = requests.Session()

        api_session.headers.update(self.headers)
        public_session.headers.update(self.headers)
        stream_session.headers.update(self.headers)

        apply_scoped_cookies(api_session.cookies, self.cookies)
        apply_scoped_cookies(stream_session.cookies, self.cookies)

        self.req = SessionWithTimeout(api_session, _API_TIMEOUT)
        self.req_public = SessionWithTimeout(public_session, _API_TIMEOUT)
        self.req_stream = SessionWithTimeout(stream_session, _STREAM_TIMEOUT)

        self.check_proxy()

    def check_proxy(self) -> None:
        if self.proxy is None:
            return

        logger.info(f"Testing {redact_proxy_url(self.proxy)}...")
        proxies = {"http": self.proxy, "https": self.proxy}

        try:
            response = requests.get(
                "https://ifconfig.me/ip", proxies=proxies, timeout=10
            )
        except RequestException as exc:
            raise NetworkError(f"Proxy test failed: {type(exc).__name__}") from exc

        if response.status_code != StatusCode.OK:
            raise NetworkError(f"Proxy test failed with HTTP {response.status_code}.")

        for session in (self.req, self.req_public, self.req_stream):
            session.proxies.update(proxies)
        logger.info("Proxy set up successfully")
