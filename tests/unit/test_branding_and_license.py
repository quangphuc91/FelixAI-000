"""Tests enforcing FelixAI brand independence and MIT license preservation."""

import json
from pathlib import Path

from solidworks_mcp.core import backup, headless, results


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_branding_points_to_felixai_not_upstream():
    assert "FelixAI" in results.SUPPORT_LINE
    assert "quangphuc91/FelixAI" in results.SUPPORT_LINE
    assert "adinomyerson" not in results.SUPPORT_LINE
    assert "FelixAI" in headless.MESSAGE
    assert backup.FOLDER_NAME == "FelixAI backups"
    assert backup.LEGACY_FOLDER_NAME == "FullyDefined backups"

    glama = json.loads((REPO_ROOT / "glama.json").read_text(encoding="utf-8"))
    assert glama["maintainers"] == ["quangphuc91"]


def test_original_mit_license_and_copyright_are_preserved():
    text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in text
    assert "Copyright (c) 2026 Adino Myerson" in text
