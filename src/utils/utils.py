import json
import os
from pathlib import Path

from utils.custom_exceptions import TikTokRecorderError
from utils.enums import Info


def banner() -> None:
    """
    Prints a banner with the name of the tool and its version number.
    """
    print(Info.BANNER, flush=True)


def _config_path(env_var: str, filename: str) -> Path:
    override = os.environ.get(env_var)
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / filename


def _load_json_config(
    env_var: str, filename: str, label: str, *, required: bool = True
) -> dict:
    config_path = _config_path(env_var, filename)
    try:
        with open(config_path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError as exc:
        if not required:
            return {}
        raise TikTokRecorderError(
            f"{label} file not found: {config_path}. "
            f"Set {env_var} or place {filename} next to the app."
        ) from exc
    except (IsADirectoryError, PermissionError) as exc:
        if config_path.is_dir():
            raise TikTokRecorderError(
                f"{label} path is a directory: {config_path}. "
                "Docker creates that directory when the host file is missing. "
                "Remove the volume or add a real JSON file."
            ) from exc
        raise
    except json.JSONDecodeError as exc:
        raise TikTokRecorderError(
            f"{label} file is not valid JSON: {config_path}"
        ) from exc
    if not isinstance(data, dict):
        raise TikTokRecorderError(f"{label} file must contain a JSON object.")
    return data


def read_cookies():
    """Loads cookies.json (or COOKIES_PATH). Missing file means no session."""
    return _load_json_config("COOKIES_PATH", "cookies.json", "Cookies", required=False)


def read_telegram_config():
    """Loads telegram.json (or TELEGRAM_CONFIG_PATH)."""
    config = _load_json_config(
        "TELEGRAM_CONFIG_PATH", "telegram.json", "Telegram config"
    )
    if not config.get("api_id") or not config.get("api_hash"):
        raise TikTokRecorderError(
            "telegram.json is missing api_id or api_hash. See docs/GUIDE.md for setup."
        )
    if not str(config.get("chat_id") or "").strip():
        raise TikTokRecorderError(
            "telegram.json is missing chat_id. See docs/GUIDE.md for setup."
        )
    return config


def is_termux() -> bool:
    """Return True when running inside Termux (PREFIX / TERMUX_VERSION)."""
    prefix = os.environ.get("PREFIX", "")
    return bool(
        os.environ.get("TERMUX_VERSION")
        or prefix.endswith("com.termux")
        or "com.termux" in prefix
    )


def is_windows() -> bool:
    """
    Checks if the script is running on Windows.

    Returns:
        bool: True if running on Windows, False otherwise.
    """
    import platform

    return platform.system().lower() == "windows"


def is_linux() -> bool:
    """
    Checks if the script is running on Linux.

    Returns:
        bool: True if running on Linux, False otherwise.
    """
    import platform

    return platform.system().lower() == "linux"
