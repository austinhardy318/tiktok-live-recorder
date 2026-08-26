import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import ffmpeg

from utils.enums import TimeOut
from utils.logger_manager import logger

FFMPEG_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.6478.127 Safari/537.36"
)
FFMPEG_SCALE_FILTER = (
    "scale=1920:1080:force_original_aspect_ratio=decrease,"
    "pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1"
)
MIN_RECORDING_BYTES = 4096


def build_ffmpeg_record_command(
    live_url: str,
    output: str,
    *,
    ffmpeg_path: str = "ffmpeg",
    proxy: str | None = None,
    duration: int | None = None,
    bitrate: str | None = None,
    audio_only: bool = False,
) -> list[str]:
    """Build an ffmpeg argv that pulls a live URL and transcodes to 1080p."""
    cmd = [
        ffmpeg_path or "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-fflags",
        "+genpts+discardcorrupt",
        "-reconnect",
        "1",
        "-reconnect_streamed",
        "1",
        "-reconnect_on_network_error",
        "1",
        "-reconnect_delay_max",
        "4",
        "-rw_timeout",
        "30000000",
        "-user_agent",
        FFMPEG_USER_AGENT,
        "-referer",
        "https://www.tiktok.com/",
    ]
    if proxy:
        cmd.extend(["-http_proxy", proxy])
    cmd.extend(["-i", live_url])
    if duration:
        cmd.extend(["-t", str(int(duration))])
    if audio_only:
        cmd.extend(["-vn", "-c:a", "aac", "-b:a", "128k", "-y", output])
        return cmd
    cmd.extend(
        [
            "-vf",
            FFMPEG_SCALE_FILTER,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
        ]
    )
    if bitrate:
        cmd.extend(["-b:v", bitrate])
    else:
        cmd.extend(["-crf", "23"])
    cmd.extend(
        [
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+frag_keyframe+empty_moov+default_base_moof",
            "-y",
            output,
        ]
    )
    return cmd


def stop_ffmpeg_process(proc: subprocess.Popen) -> None:
    """Ask ffmpeg to finalize, then terminate if it does not exit."""
    try:
        if proc.stdin:
            proc.stdin.write(b"q")
            proc.stdin.flush()
            proc.stdin.close()
        proc.wait(timeout=TimeOut.FFMPEG_STOP)
        return
    except (BrokenPipeError, OSError, subprocess.TimeoutExpired):
        pass
    proc.terminate()
    try:
        proc.wait(timeout=TimeOut.FFMPEG_STOP)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def format_ffmpeg_error(error: BaseException) -> str:
    """Decode ffmpeg.Error.stderr when present; never raise on None."""
    stderr = getattr(error, "stderr", None)
    if isinstance(stderr, bytes):
        return stderr.decode(errors="replace")
    if isinstance(stderr, str) and stderr:
        return stderr
    return str(error)


class VideoManagement:
    @staticmethod
    def wait_for_file_release(file, timeout=10):
        """
        Wait until the file is released (not locked anymore) or timeout is reached.
        """
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                with open(file, "ab"):
                    return True
            except PermissionError:
                time.sleep(0.5)
        return False

    @staticmethod
    def convert_flv_to_mp4(file, bitrate=None, ffmpeg_path=None, keep_flv=False):
        """
        Convert the video from flv format to mp4 format.

        Returns the converted path on success, or None if conversion is skipped.
        """
        logger.info(f"Converting {file} to MP4 format...")

        if not VideoManagement.wait_for_file_release(file):
            logger.error(
                f"File {file} is still locked after waiting. Skipping conversion."
            )
            return None

        output_file = file.replace("_flv.mp4", ".mp4")
        try:
            output_args = {"c": "copy"}

            if bitrate:
                output_args = {
                    "b:v": bitrate,
                    "c:v": "libx264",
                    "c:a": "copy",
                }

            ffmpeg.input(file).output(
                output_file, **output_args
            ).overwrite_output().run(quiet=True, cmd=ffmpeg_path or "ffmpeg")

        except ffmpeg.Error as e:
            logger.error(f"ffmpeg conversion failed: {format_ffmpeg_error(e)}")
            return None

        if not keep_flv:
            os.remove(file)
        logger.info(f"Finished converting {Path(output_file).resolve()}\n")
        return output_file

    @staticmethod
    def record_live_with_ffmpeg(
        live_url: str,
        output: str,
        *,
        ffmpeg_path: str = "ffmpeg",
        proxy: str | None = None,
        duration: int | None = None,
        bitrate: str | None = None,
        audio_only: bool = False,
        should_stop: Callable[[], bool] | None = None,
    ) -> bool:
        """
        Record a live URL through ffmpeg, transcoding to a fixed 1080p canvas.

        Returns True when the output file has enough bytes to keep.
        Does not log the live URL.
        """
        cmd = build_ffmpeg_record_command(
            live_url,
            output,
            ffmpeg_path=ffmpeg_path,
            proxy=proxy,
            duration=duration,
            bitrate=bitrate,
            audio_only=audio_only,
        )
        if audio_only:
            logger.info("Started ffmpeg live recording (audio only).")
        else:
            logger.info("Started ffmpeg live recording (transcode to 1920x1080).")
        logger.info("[PRESS CTRL + C ONCE TO STOP]")

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        try:
            while proc.poll() is None:
                if should_stop and should_stop():
                    logger.info("Stopping ffmpeg live recording.")
                    stop_ffmpeg_process(proc)
                    break
                time.sleep(TimeOut.FFMPEG_POLL)
        except KeyboardInterrupt:
            stop_ffmpeg_process(proc)
            raise
        finally:
            if proc.poll() is None:
                stop_ffmpeg_process(proc)

        if proc.returncode not in (0, None) and proc.returncode != 255:
            logger.error(f"ffmpeg live recording exited with code {proc.returncode}.")

        path = Path(output)
        if path.is_file() and path.stat().st_size >= MIN_RECORDING_BYTES:
            return True
        path.unlink(missing_ok=True)
        return False
