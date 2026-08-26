import multiprocessing
import os
import signal
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _install_stop_signals():
    def _stop(signum, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)


def record_user(config):
    from core.tiktok_recorder import TikTokRecorder
    from utils.custom_exceptions import LiveNotFound, UserLiveError
    from utils.logger_manager import logger, set_log_directory

    if config.output:
        set_log_directory(config.output)

    _install_stop_signals()
    try:
        TikTokRecorder(config).run()
    except (UserLiveError, LiveNotFound) as e:
        logger.error(str(e))
    except KeyboardInterrupt:
        logger.info("Recording stopped by user.")
    except Exception as e:
        logger.error(f"{e}", exc_info=True)
        raise


def _build_config(args, mode, cookies, user=None):
    from utils.recorder_config import RecorderConfig

    return RecorderConfig(
        url=args.url,
        user=user,
        room_id=args.room_id,
        mode=mode,
        automatic_interval=args.automatic_interval,
        cookies=cookies,
        proxy=args.proxy,
        output=args.output,
        duration=args.duration,
        use_telegram=args.telegram,
        bitrate=args.bitrate,
        ffmpeg_path=args.ffmpeg_path,
        ffmpeg_record=args.ffmpeg_record,
        audio_only=args.audio_only,
        skip_convert=args.skip_convert,
        keep_flv=args.keep_flv,
        tikrec_url=args.tikrec_url,
        chat_log=args.chat_log,
    )


def run_recordings(args, mode, cookies):
    if isinstance(args.user, list):
        processes = []
        for user in args.user:
            config = _build_config(args, mode, cookies, user=user)
            p = multiprocessing.Process(target=record_user, args=(config,))
            p.start()
            processes.append(p)
        exit_codes = []
        try:
            for p in processes:
                p.join()
                exit_codes.append(p.exitcode)
        except KeyboardInterrupt:
            print("\n[!] Stop signal received.")
            try:
                for p in processes:
                    if p.is_alive():
                        p.terminate()
                    p.join()
            except KeyboardInterrupt:
                print("\n[!] Forcefully terminating all processes.")
                for p in processes:
                    if p.is_alive():
                        p.terminate()
            return
        if any(code not in (0, None) for code in exit_codes):
            raise SystemExit(1)
    else:
        config = _build_config(args, mode, cookies, user=args.user)
        record_user(config)


def main():
    from check_updates import check_updates
    from utils.args_handler import validate_and_parse_args
    from utils.custom_exceptions import TikTokRecorderError
    from utils.dependencies import check_ffmpeg
    from utils.logger_manager import logger
    from utils.utils import read_cookies, read_telegram_config

    _install_stop_signals()
    try:
        args, mode = validate_and_parse_args()

        check_ffmpeg(args.ffmpeg_path or "ffmpeg")

        if args.update_check is True:
            logger.info("Checking for updates...\n")
            check_updates()
        else:
            logger.info("Skipped update check\n")

        cookies = read_cookies()
        if args.telegram:
            read_telegram_config()

        run_recordings(args, mode, cookies)

    except KeyboardInterrupt:
        logger.info("Stopped by user.")

    except TikTokRecorderError as ex:
        logger.error(f"Application Error: {ex}")
        raise SystemExit(1) from ex

    except Exception as ex:
        logger.critical(f"Generic Error: {ex}", exc_info=True)
        raise SystemExit(1) from ex


if __name__ == "__main__":
    from utils.utils import banner

    banner()

    from utils.dependencies import check_and_install_dependencies

    check_and_install_dependencies()

    multiprocessing.freeze_support()

    main()
