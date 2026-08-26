import re
import time
from http.client import HTTPException
from pathlib import Path
from threading import Event, Thread

from requests import RequestException

from core.tiktok_api import TikTokAPI
from utils.custom_exceptions import LiveNotFound, TikTokRecorderError, UserLiveError
from utils.enums import Error, Mode, TimeOut, TikTokError
from utils.logger_manager import logger
from utils.recorder_config import RecorderConfig
from utils.video_management import MIN_RECORDING_BYTES, VideoManagement

_RETRYABLE_HTTP = (ConnectionError, RequestException, HTTPException)
try:
    from curl_cffi.requests.exceptions import RequestException as _CurlRequestException
except ImportError:
    pass
else:
    if _CurlRequestException not in _RETRYABLE_HTTP:
        _RETRYABLE_HTTP = (*_RETRYABLE_HTTP, _CurlRequestException)


def sanitize_username(user: str | None) -> str:
    """Strip path characters so a display name cannot escape -output."""
    if not user:
        return "unknown"
    cleaned = str(user).replace("\\", "/").split("/")[-1]
    cleaned = cleaned.replace("..", "")
    cleaned = re.sub(r"[^\w.\-]", "_", cleaned).strip("._")
    return cleaned or "unknown"


class TikTokRecorder:
    def __init__(self, config: RecorderConfig):
        self.tiktok = TikTokAPI(
            proxy=config.proxy,
            cookies=config.cookies,
            tikrec_url=config.tikrec_url,
        )

        self.url = config.url
        self.user = config.user
        self.room_id = config.room_id
        self.mode = config.mode
        self.automatic_interval = config.automatic_interval
        self.duration = config.duration
        self.output = config.output
        self.bitrate = config.bitrate
        self.ffmpeg_path = config.ffmpeg_path
        self.ffmpeg_record = config.ffmpeg_record
        self.audio_only = config.audio_only
        self.skip_convert = config.skip_convert
        self.keep_flv = config.keep_flv
        self.chat_log = config.chat_log
        self.cookies = config.cookies
        self.proxy = config.proxy
        self.use_telegram = config.use_telegram
        self._stop = Event()

    @staticmethod
    def _is_waf_error(exc: BaseException) -> bool:
        text = str(exc)
        return str(TikTokError.WAF_BLOCKED) in text

    def _notify(self, text: str) -> None:
        if not self.use_telegram:
            return
        try:
            from upload.telegram import Telegram

            Telegram().notify(text)
        except Exception:
            logger.warning("Telegram notify failed.")

    def _wait_or_stop(self, seconds: float) -> bool:
        """Sleep unless stop is set. Returns True when the recorder should exit."""
        return self._stop.wait(timeout=seconds)

    def _setup(self):
        """Resolve user/room data and validate prerequisites via network calls."""
        if self.mode == Mode.FOLLOWERS:
            self.check_country_blacklisted()

            self.sec_uid = self.tiktok.get_sec_uid()
            if self.sec_uid is None:
                raise TikTokRecorderError("Failed to retrieve sec_uid.")

            logger.info("Followers mode activated\n")
        else:
            if self.url:
                self.user, self.room_id = self.tiktok.get_room_and_user_from_url(
                    self.url
                )

            if not self.user:
                self.user = self.tiktok.get_user_from_room_id(self.room_id)

            if not self.room_id:
                self.room_id = self.tiktok.get_room_id_from_user(self.user)

            self.check_country_blacklisted()

            logger.info(f"USERNAME: {self.user}" + ("\n" if not self.room_id else ""))
            if self.room_id:
                logger.info(
                    f"ROOM_ID:  {self.room_id}"
                    + ("\n" if not self.tiktok.is_room_alive(self.room_id) else "")
                )

    def run(self):
        """
        Resolves prerequisites and runs the recorder in the selected mode.

        If the mode is MANUAL, it checks if the user is currently live and
        if so, starts recording.

        If the mode is AUTOMATIC, it continuously checks if the user is live
        and if not, waits for the specified timeout before rechecking.
        If the user is live, it starts recording.

        if the mode is FOLLOWERS, it continuously checks the followers of
        the authenticated user. If any follower is live, it starts recording
        their live stream in a separate process.
        """
        self._setup()

        if self.mode == Mode.MANUAL:
            self.manual_mode()

        elif self.mode == Mode.AUTOMATIC:
            self.automatic_mode()

        elif self.mode == Mode.FOLLOWERS:
            self.followers_mode()

    def manual_mode(self):
        if not self.tiktok.is_room_alive(self.room_id):
            raise UserLiveError(f"@{self.user}: {TikTokError.USER_NOT_CURRENTLY_LIVE}")

        self.start_recording(self.user, self.room_id)

    def automatic_mode(self):
        try:
            self._automatic_loop()
        except KeyboardInterrupt:
            self._stop.set()
            raise

    def _automatic_loop(self):
        while not self._stop.is_set():
            try:
                self.room_id = self.tiktok.get_room_id_from_user(self.user)
                self.manual_mode()
                if self._stop.is_set():
                    return
                logger.info(
                    f"Waiting {self.automatic_interval} minutes before recheck\n"
                )
                if self._wait_or_stop(self.automatic_interval * TimeOut.ONE_MINUTE):
                    return

            except (UserLiveError, LiveNotFound) as ex:
                if self._is_waf_error(ex):
                    logger.warning(
                        "TikTok WAF blip while checking live status. Retrying shortly."
                    )
                    if self._wait_or_stop(TimeOut.WAF_RETRY):
                        return
                    continue
                logger.info(ex)
                logger.info(
                    f"Waiting {self.automatic_interval} minutes before recheck\n"
                )
                if self._wait_or_stop(self.automatic_interval * TimeOut.ONE_MINUTE):
                    return

            except _RETRYABLE_HTTP:
                logger.error(Error.CONNECTION_CLOSED_AUTOMATIC)
                if self._wait_or_stop(TimeOut.CONNECTION_CLOSED * TimeOut.ONE_MINUTE):
                    return

    def _join_follower_recordings(self, active_recordings: dict) -> None:
        for follower, thread in list(active_recordings.items()):
            if thread.is_alive():
                logger.info(f"Waiting for @{follower} recording to finish...")
                thread.join(timeout=TimeOut.FOLLOWER_JOIN)
                if thread.is_alive():
                    logger.warning(
                        f"@{follower} recording did not stop within "
                        f"{TimeOut.FOLLOWER_JOIN} seconds."
                    )
            del active_recordings[follower]

    def followers_mode(self):
        active_recordings = {}

        try:
            self._followers_loop(active_recordings)
        except KeyboardInterrupt:
            logger.info("Stop signal received. Waiting for recordings to finish...")
            self._stop.set()
            self._join_follower_recordings(active_recordings)
            raise

    def _run_follower_recording(self, follower: str, room_id: str) -> None:
        try:
            self.start_recording(follower, room_id)
        except (UserLiveError, LiveNotFound) as exc:
            logger.info(f"@{follower}: {exc}")
        except TikTokRecorderError as exc:
            logger.error(f"@{follower}: {exc}")
        except Exception as exc:
            logger.error(f"@{follower} recording failed: {exc}", exc_info=True)

    def _followers_loop(self, active_recordings: dict) -> None:
        while not self._stop.is_set():
            try:
                followers = self.tiktok.get_followers_list(self.sec_uid)

                for follower in followers:
                    if self._stop.is_set():
                        return
                    if follower in active_recordings:
                        if not active_recordings[follower].is_alive():
                            logger.info(f"Recording of @{follower} finished.")
                            del active_recordings[follower]
                        else:
                            continue

                    try:
                        room_id = self.tiktok.get_room_id_from_user(follower)

                        if not room_id or not self.tiktok.is_room_alive(room_id):
                            continue

                        logger.info(f"@{follower} is live. Starting recording...")

                        thread = Thread(
                            target=self._run_follower_recording,
                            args=(follower, room_id),
                            daemon=False,
                        )
                        thread.start()
                        active_recordings[follower] = thread

                        if self._wait_or_stop(2.5):
                            return

                    except (UserLiveError, LiveNotFound) as e:
                        if self._is_waf_error(e):
                            logger.warning(
                                "TikTok WAF blip while checking a follower. "
                                "Retrying shortly."
                            )
                            if self._wait_or_stop(TimeOut.WAF_RETRY):
                                return
                        else:
                            logger.info(f"@{follower}: {e}")
                        continue

                    except TikTokRecorderError as e:
                        logger.error(f"Error while processing @{follower}: {e}")
                        continue

                    except Exception as e:
                        logger.error(
                            f"Unexpected error processing @{follower}: {e}",
                            exc_info=True,
                        )
                        continue

                logger.info(
                    f"Waiting {self.automatic_interval} minutes for the next check..."
                )
                if self._wait_or_stop(self.automatic_interval * TimeOut.ONE_MINUTE):
                    return

            except (UserLiveError, LiveNotFound) as ex:
                if self._is_waf_error(ex):
                    logger.warning(
                        "TikTok WAF blip while listing followers. Retrying shortly."
                    )
                    if self._wait_or_stop(TimeOut.WAF_RETRY):
                        return
                    continue
                logger.info(ex)
                logger.info(
                    f"Waiting {self.automatic_interval} minutes before recheck\n"
                )
                if self._wait_or_stop(self.automatic_interval * TimeOut.ONE_MINUTE):
                    return

            except TikTokRecorderError as ex:
                logger.error(ex)
                if self._wait_or_stop(self.automatic_interval * TimeOut.ONE_MINUTE):
                    return

            except _RETRYABLE_HTTP:
                logger.error(Error.CONNECTION_CLOSED_AUTOMATIC)
                if self._wait_or_stop(TimeOut.CONNECTION_CLOSED * TimeOut.ONE_MINUTE):
                    return

    def _uses_ffmpeg(self) -> bool:
        return self.ffmpeg_record or self.audio_only

    def _maybe_start_chat_logger(self, user: str, stamp: str):
        if not self.chat_log:
            return None
        from core.chat_logger import ChatLogger

        path = self._build_output_path(user, stamp=stamp, suffix=".txt")
        logger_thread = ChatLogger(
            user,
            path,
            cookies=self.cookies,
            proxy=self.proxy,
        )
        logger_thread.start()
        return logger_thread

    def _build_output_path(
        self,
        user: str,
        *,
        flv_dump: bool = True,
        stamp: str | None = None,
        suffix: str | None = None,
    ) -> str:
        safe_user = sanitize_username(user)
        stamp = stamp or time.strftime("%Y.%m.%d_%H-%M-%S", time.localtime())
        if suffix is None:
            if self.audio_only:
                suffix = ".m4a"
            elif flv_dump:
                suffix = "_flv.mp4"
            else:
                suffix = ".mp4"
        filename = f"TK_{safe_user}_{stamp}{suffix}"
        if not self.output:
            return filename

        out_dir = Path(self.output).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        path = (out_dir / filename).resolve()
        if not path.is_relative_to(out_dir):
            raise TikTokRecorderError(
                "Refusing to write a recording outside the output directory."
            )
        return str(path)

    def _finish_recording(
        self, output: str, interrupted: bool, user: str | None = None
    ) -> None:
        logger.info(f"Recording finished: {Path(output).resolve()}\n")
        upload_path = output
        if not self._uses_ffmpeg() and not self.skip_convert:
            converted = VideoManagement.convert_flv_to_mp4(
                output, self.bitrate, self.ffmpeg_path, keep_flv=self.keep_flv
            )
            upload_path = converted or output
        if user:
            self._notify(f"@{sanitize_username(user)} recording finished.")
        if self.use_telegram:
            if Path(upload_path).exists():
                from upload.telegram import Telegram

                Telegram().upload(str(Path(upload_path).resolve()))
            else:
                logger.error("Telegram upload skipped: output file is missing.")
        if interrupted:
            raise KeyboardInterrupt

    def _record_with_ffmpeg(
        self, user, room_id, live_urls: list[str], stamp: str | None = None
    ) -> None:
        output = self._build_output_path(user, flv_dump=False, stamp=stamp)
        recording_started = time.time()
        interrupted = False
        completed = False

        for index, live_url in enumerate(live_urls, start=1):
            if self._stop.is_set():
                break
            remaining = None
            if self.duration:
                remaining = self.duration - int(time.time() - recording_started)
                if remaining < 1:
                    break
                logger.info(
                    f"Started ffmpeg recording for {remaining} seconds "
                    f"(stream {index}/{len(live_urls)})"
                )
            else:
                logger.info(
                    f"Started ffmpeg recording (stream {index}/{len(live_urls)})..."
                )

            def should_stop() -> bool:
                if self._stop.is_set():
                    return True
                if self.duration and (time.time() - recording_started) >= self.duration:
                    return True
                try:
                    return not self.tiktok.is_room_alive(room_id)
                except Exception:
                    return False

            try:
                completed = VideoManagement.record_live_with_ffmpeg(
                    live_url,
                    output,
                    ffmpeg_path=self.ffmpeg_path or "ffmpeg",
                    proxy=self.proxy,
                    duration=remaining,
                    bitrate=self.bitrate,
                    audio_only=self.audio_only,
                    should_stop=should_stop,
                )
            except KeyboardInterrupt:
                logger.info("Recording stopped by user.")
                self._stop.set()
                interrupted = True
                completed = Path(output).is_file() and (
                    Path(output).stat().st_size >= MIN_RECORDING_BYTES
                )
                break

            if completed:
                break
            logger.warning(
                f"Stream {index}/{len(live_urls)} produced no usable ffmpeg output. "
                "Trying another CDN/quality..."
            )

        if not completed:
            Path(output).unlink(missing_ok=True)
            if interrupted:
                raise KeyboardInterrupt
            raise LiveNotFound(TikTokError.RETRIEVE_LIVE_URL)

        self._finish_recording(output, interrupted, user)

    def start_recording(self, user, room_id):
        """
        Start recording live
        """
        live_urls = self.tiktok.get_live_url_candidates(
            room_id, user=user, audio_only=self.audio_only
        )
        if not live_urls:
            raise LiveNotFound(TikTokError.RETRIEVE_LIVE_URL)

        self._notify(f"@{sanitize_username(user)} is live. Recording started.")
        stamp = time.strftime("%Y.%m.%d_%H-%M-%S", time.localtime())
        chat = self._maybe_start_chat_logger(user, stamp)
        try:
            self._record_session(user, room_id, live_urls, stamp)
        finally:
            if chat:
                chat.stop()

    def _record_session(self, user, room_id, live_urls: list[str], stamp: str) -> None:
        if self._uses_ffmpeg():
            self._record_with_ffmpeg(user, room_id, live_urls, stamp=stamp)
            return

        output = self._build_output_path(user, stamp=stamp)

        min_stream_bytes = 4096
        recording_started = time.time()
        interrupted = False
        completed = False
        for index, live_url in enumerate(live_urls, start=1):
            if self._stop.is_set():
                break
            if self.duration and (time.time() - recording_started) >= self.duration:
                break

            if self.duration:
                logger.info(
                    f"Started recording for {self.duration} seconds "
                    f"(stream {index}/{len(live_urls)})"
                )
            else:
                logger.info(f"Started recording (stream {index}/{len(live_urls)})...")

            buffer_size = 512 * 1024  # 512 KB buffer
            buffer = bytearray()
            bytes_written = 0

            logger.info("[PRESS CTRL + C ONCE TO STOP]")
            with open(output, "wb") as out_file:
                stop_recording = False
                stream_ended = False
                while not stop_recording:
                    try:
                        if self._stop.is_set():
                            logger.info("Recording stopped by user.")
                            break

                        if (
                            self.duration
                            and (time.time() - recording_started) >= self.duration
                        ):
                            stop_recording = True
                            break

                        if not self.tiktok.is_room_alive(room_id):
                            logger.info("User is no longer live. Stopping recording.")
                            break

                        for chunk in self.tiktok.download_live_stream(live_url):
                            if self._stop.is_set():
                                stop_recording = True
                                break
                            buffer.extend(chunk)
                            bytes_written += len(chunk)
                            if len(buffer) >= buffer_size:
                                out_file.write(buffer)
                                buffer.clear()

                            if (
                                self.duration
                                and (time.time() - recording_started) >= self.duration
                            ):
                                stop_recording = True
                                break
                        else:
                            stream_ended = True

                        if stream_ended and bytes_written < min_stream_bytes:
                            break

                    except ConnectionError:
                        if self.mode == Mode.AUTOMATIC:
                            logger.error(Error.CONNECTION_CLOSED_AUTOMATIC)
                            if self._wait_or_stop(
                                TimeOut.CONNECTION_CLOSED * TimeOut.ONE_MINUTE
                            ):
                                stop_recording = True
                        elif self._wait_or_stop(TimeOut.NETWORK_RETRY):
                            stop_recording = True

                    except _RETRYABLE_HTTP as ex:
                        logger.warning(f"Network hiccup, retrying: {type(ex).__name__}")
                        if self._wait_or_stop(TimeOut.NETWORK_RETRY):
                            stop_recording = True

                    except KeyboardInterrupt:
                        logger.info("Recording stopped by user.")
                        self._stop.set()
                        stop_recording = True
                        interrupted = True

                    except Exception as ex:
                        logger.error(
                            f"Unexpected error during recording: {ex}",
                            exc_info=True,
                        )
                        stop_recording = True

                    finally:
                        if buffer:
                            out_file.write(buffer)
                            buffer.clear()
                        out_file.flush()

            if bytes_written >= min_stream_bytes:
                completed = True
                break

            logger.warning(
                f"Stream {index}/{len(live_urls)} returned only {bytes_written} bytes. "
                "Trying another CDN/quality..."
            )

        if not completed:
            Path(output).unlink(missing_ok=True)
            if interrupted:
                raise KeyboardInterrupt
            raise LiveNotFound(TikTokError.RETRIEVE_LIVE_URL)

        self._finish_recording(output, interrupted, user)

    def check_country_blacklisted(self):
        is_blacklisted = self.tiktok.is_country_blacklisted()
        if not is_blacklisted:
            return False

        if self.room_id is None:
            raise TikTokRecorderError(TikTokError.COUNTRY_BLACKLISTED)

        if self.mode == Mode.AUTOMATIC:
            raise TikTokRecorderError(TikTokError.COUNTRY_BLACKLISTED_AUTO_MODE)

        elif self.mode == Mode.FOLLOWERS:
            raise TikTokRecorderError(TikTokError.COUNTRY_BLACKLISTED_FOLLOWERS_MODE)

        return is_blacklisted
