import asyncio
import os
import threading
from pathlib import Path

from telethon import TelegramClient

from utils.logger_manager import logger
from utils.utils import read_telegram_config

FREE_USER_MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024
PREMIUM_USER_MAX_FILE_SIZE = 4 * 1024 * 1024 * 1024
_UPLOAD_LOCK = threading.Lock()


def _session_path() -> str:
    override = os.environ.get("TELEGRAM_SESSION_PATH")
    if override:
        session = Path(override)
        if session.suffix == ".session":
            session.parent.mkdir(parents=True, exist_ok=True)
            return str(session.with_suffix(""))
        session.mkdir(parents=True, exist_ok=True)
        return str(session / "tiktok_live_recorder_session")
    config = os.environ.get("TELEGRAM_CONFIG_PATH")
    if config:
        return str(Path(config).resolve().parent / "tiktok_live_recorder_session")
    return str(Path(__file__).resolve().parent.parent / "tiktok_live_recorder_session")


class Telegram:
    def __init__(self):
        config = read_telegram_config()

        self.api_id = config["api_id"]
        self.api_hash = config["api_hash"]
        self.chat_id = config["chat_id"]

        self.client = TelegramClient(
            _session_path(),
            api_id=self.api_id,
            api_hash=self.api_hash,
        )

    def upload(self, file_path: str):
        """
        Upload a file to the configured Telegram chat via Telethon.
        """

        async def _upload():
            try:
                await self.client.connect()

                if not await self.client.is_user_authorized():
                    raise RuntimeError(
                        "Telegram session is not authorized. Complete login "
                        "once on a machine with a TTY, then mount the "
                        "*.session file (see docs/GUIDE.md)."
                    )

                me = await self.client.get_me()
                is_premium = me.premium
                max_size = (
                    PREMIUM_USER_MAX_FILE_SIZE
                    if is_premium
                    else FREE_USER_MAX_FILE_SIZE
                )

                file_size = Path(file_path).stat().st_size
                logger.info(
                    f"File to upload: {Path(file_path).name} "
                    f"({round(file_size / (1024 * 1024))} MB)"
                )

                if file_size > max_size:
                    logger.warning(
                        "The file is too large to be uploaded "
                        "with this type of account."
                    )
                    return

                logger.info(
                    "Uploading video on Telegram... "
                    "This may take a while depending on file size."
                )

                await self.client.send_file(
                    entity=self.chat_id,
                    file=file_path,
                    caption=(
                        "Video recorded via "
                        '<a href="https://github.com/austinhardy318/'
                        'tiktok-live-recorder">'
                        "TikTok Live Recorder</a>"
                    ),
                    parse_mode="html",
                    force_document=True,
                )

                logger.info("File successfully uploaded to Telegram.\n")

            except Exception as e:
                logger.error(f"Error during Telegram upload: {e}\n", exc_info=True)

            finally:
                await self.client.disconnect()

        with _UPLOAD_LOCK:
            asyncio.run(_upload())

    def notify(self, text: str) -> None:
        """Send a plain-text status message. Failures are logged, not raised."""

        async def _notify():
            try:
                await self.client.connect()
                if not await self.client.is_user_authorized():
                    raise RuntimeError("Telegram session is not authorized.")
                await self.client.send_message(entity=self.chat_id, message=text)
            except Exception as exc:
                logger.warning(f"Telegram notify failed: {type(exc).__name__}")
            finally:
                await self.client.disconnect()

        with _UPLOAD_LOCK:
            asyncio.run(_notify())
