from importlib.metadata import version
from pathlib import Path

import pytest


@pytest.mark.parametrize("package", ["google-adk", "google-genai"])
def test_google_sdk_versions_match_direct_declarations_and_lock(package):
    root = Path(__file__).resolve().parents[1]
    installed = f"{package}=={version(package)}"
    direct = (root / "requirements.txt").read_text(encoding="utf-8").splitlines()
    locked = (root / "backend" / "requirements.lock").read_text(encoding="utf-8").splitlines()

    assert installed in direct
    assert any(line.split(maxsplit=1)[0] == installed for line in locked if line.startswith(f"{package}=="))
