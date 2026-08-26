import re

import requests

from utils.enums import Info

URL = "https://raw.githubusercontent.com/Michele0303/tiktok-live-recorder/main/src/utils/enums.py"


def _parse_version(value: str) -> tuple[int, ...]:
    parts = []
    for piece in str(value).split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def check_updates() -> bool:
    """
    Check whether a newer version is published.

    Prints release notes when an update exists. Never downloads a zip or
    overwrites the running install.

    Returns:
        bool: True if a newer version was advertised, False otherwise.
    """
    try:
        response = requests.get(URL, timeout=30)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"Update check failed: {exc}")
        return False

    version_match = re.search(r'VERSION\s*=\s*"([^"]+)"', response.text)
    if not version_match:
        print("Update check failed: remote version string not found.")
        return False

    remote_version = version_match.group(1)
    if _parse_version(remote_version) <= _parse_version(Info.VERSION):
        return False

    new_features_block = re.search(
        r"NEW_FEATURES\s*=\s*\[(.*?)\]",
        response.text,
        re.DOTALL,
    )
    advertised = []
    if new_features_block:
        advertised = re.findall(r'"([^"]+)"', new_features_block.group(1))

    print(f"Current version: {Info.VERSION}")
    print(f"New version available: {remote_version}")
    if advertised:
        print("\nNew features:")
        for feature in advertised:
            print("*", feature)
    print(
        "\nAuto-apply is disabled. Update from GitHub when you are ready:\n"
        "https://github.com/Michele0303/tiktok-live-recorder/releases"
    )
    return True
