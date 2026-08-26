import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from check_updates import check_updates  # noqa: E402


@pytest.mark.unit
def test_check_updates_notifies_without_writing_zip(monkeypatch, tmp_path, capsys):
    class FakeResponse:
        text = 'VERSION = "99.0.0"\nNEW_FEATURES = [\n    "Safer update check.",\n]\n'

        def raise_for_status(self):
            return None

    monkeypatch.setattr(
        "check_updates.requests.get", lambda *args, **kwargs: FakeResponse()
    )
    monkeypatch.chdir(tmp_path)

    assert check_updates() is True
    output = capsys.readouterr().out
    assert "99.0.0" in output
    assert "Auto-apply is disabled" in output
    assert not list(tmp_path.glob("*.zip"))
    assert not (tmp_path / "enums_temp.py").exists()
