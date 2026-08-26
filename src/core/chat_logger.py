import asyncio
import time
from pathlib import Path
from threading import Event, Thread

from utils.custom_exceptions import TikTokRecorderError
from utils.enums import TimeOut
from utils.logger_manager import logger


def require_tiktoklive():
    """Import TikTokLive or raise an operator-facing install error."""
    try:
        from TikTokLive import TikTokLiveClient
        from TikTokLive.events import CommentEvent
    except ImportError as exc:
        raise TikTokRecorderError(
            "Chat logging requires TikTokLive. Install it with: uv sync --extra chat"
        ) from exc
    return TikTokLiveClient, CommentEvent


def format_comment_line(event, *, now: float | None = None) -> str:
    """Format a comment event as one UTF-8 log line."""
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
    user = getattr(event, "user", None) or getattr(event, "user_info", None)
    name = "unknown"
    if user is not None:
        name = (
            getattr(user, "unique_id", None)
            or getattr(user, "nickname", None)
            or getattr(user, "display_id", None)
            or "unknown"
        )
    comment = getattr(event, "comment", "") or ""
    return f"{stamp} @{name}: {comment}\n"


class ChatLogger:
    """Write live comments to a text file in a non-daemon thread."""

    def __init__(
        self,
        user: str,
        path: str,
        *,
        cookies: dict | None = None,
        proxy: str | None = None,
    ):
        self.user = user.lstrip("@")
        self.path = path
        self.cookies = cookies or {}
        self.proxy = proxy
        self._stop = Event()
        self._thread: Thread | None = None
        self._client = None
        self._loop = None

    def start(self) -> None:
        """Start the websocket listener. Failures after start are logged."""
        require_tiktoklive()
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.path).touch(exist_ok=True)
        self._thread = Thread(target=self._run, name="chat-logger", daemon=False)
        self._thread.start()
        logger.info(f"Chat log: {Path(self.path).resolve()}")

    def stop(self) -> None:
        """Ask the client to disconnect and join the worker thread."""
        self._stop.set()
        client = self._client
        loop = self._loop
        if client is not None and loop is not None:
            try:
                if loop.is_running():
                    fut = asyncio.run_coroutine_threadsafe(client.disconnect(), loop)
                    fut.result(timeout=TimeOut.CHAT_STOP)
            except Exception:
                logger.warning("Chat logger disconnect failed.")
        if self._thread is not None:
            self._thread.join(timeout=TimeOut.CHAT_STOP)
            if self._thread.is_alive():
                logger.warning("Chat logger did not stop in time.")

    def _append(self, event) -> None:
        try:
            with open(self.path, "a", encoding="utf-8") as handle:
                handle.write(format_comment_line(event))
        except OSError as exc:
            logger.warning(f"Chat log write failed: {type(exc).__name__}")

    def _apply_session(self, client) -> None:
        web = getattr(client, "web", None)
        jar = getattr(web, "cookies", None) if web is not None else None
        if jar is not None and hasattr(jar, "update") and self.cookies:
            try:
                jar.update(self.cookies)
            except Exception:
                logger.warning("Could not apply cookies to the chat logger.")
        if self.proxy:
            for attr in ("web_proxy", "ws_proxy"):
                if hasattr(client, attr):
                    try:
                        setattr(client, attr, self.proxy)
                    except Exception:
                        pass

    def _run(self) -> None:
        TikTokLiveClient, CommentEvent = require_tiktoklive()

        async def main():
            client = TikTokLiveClient(unique_id=self.user)
            self._client = client
            self._loop = asyncio.get_running_loop()
            self._apply_session(client)

            async def on_comment(event):
                self._append(event)

            client.add_listener(CommentEvent, on_comment)

            async def watch_stop():
                while not self._stop.is_set():
                    await asyncio.sleep(0.5)
                await client.disconnect()

            await asyncio.gather(client.connect(), watch_stop())

        try:
            asyncio.run(main())
        except Exception as exc:
            if not self._stop.is_set():
                logger.warning(f"Chat logger stopped: {type(exc).__name__}")
