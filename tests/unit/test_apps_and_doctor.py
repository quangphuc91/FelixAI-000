"""Tests for apps.py AI client config editor and doctor.py diagnostics & redaction."""

import json
import math

import pytest

from solidworks_mcp import apps, doctor


# ---------------------------------------------------------------- apps.py

def test_apps_register_and_unregister_preserves_other_servers(tmp_path):
    cfg = tmp_path / "claude_desktop_config.json"
    install_dir = str(tmp_path / "install")
    cfg.write_text(
        json.dumps({"mcpServers": {"other": {"command": "node", "args": ["srv.js"]}}, "theme": "dark"}),
        encoding="utf-8",
    )

    msg = apps.register(str(cfg), install_dir)
    assert "added" in msg
    data = json.loads(cfg.read_text(encoding="utf-8"))
    assert data["theme"] == "dark"
    assert data["mcpServers"]["other"]["command"] == "node"
    assert data["mcpServers"]["solidworks"]["command"] == apps.server_command(install_dir)

    # Re-registering same install is unchanged
    assert "unchanged" in apps.register(str(cfg), install_dir)

    # Unregister removes only ours and keeps other servers
    assert "removed" in apps.unregister(str(cfg), install_dir)
    after = json.loads(cfg.read_text(encoding="utf-8"))
    assert "solidworks" not in after["mcpServers"]
    assert "other" in after["mcpServers"]


def test_apps_refuses_foreign_solidworks_entry_without_force(tmp_path):
    cfg = tmp_path / "mcp_config.json"
    install_dir = str(tmp_path / "our_install")
    foreign = str(tmp_path / "other_dev" / "server.exe")
    cfg.write_text(json.dumps({"mcpServers": {"solidworks": {"command": foreign, "args": []}}}), encoding="utf-8")

    msg = apps.register(str(cfg), install_dir, force=False)
    assert "kept" in msg
    assert json.loads(cfg.read_text(encoding="utf-8"))["mcpServers"]["solidworks"]["command"] == foreign

    msg_force = apps.register(str(cfg), install_dir, force=True)
    assert "updated" in msg_force
    assert json.loads(cfg.read_text(encoding="utf-8"))["mcpServers"]["solidworks"]["command"] == apps.server_command(
        install_dir
    )


def test_apps_skips_jsonc_file_with_comments_without_corrupting_it(tmp_path):
    cfg = tmp_path / "settings.json"
    original = '// user comment\n{"mcpServers": {}}\n'
    cfg.write_text(original, encoding="utf-8")

    msg = apps.register(str(cfg), str(tmp_path / "install"))
    assert "skipped" in msg
    assert cfg.read_text(encoding="utf-8") == original


@pytest.mark.xfail(
    strict=True,
    reason="M2 bug: apps.gemini_installed() and antigravity_installed() both treat shared ~/.gemini dir as proof of install",
)
def test_apps_gemini_installed_does_not_false_positive_from_antigravity_only(tmp_path):
    # Only Antigravity's .gemini/config/mcp_config.json exists, no gemini CLI on PATH
    (tmp_path / ".gemini" / "config").mkdir(parents=True)
    env = {"USERPROFILE": str(tmp_path), "LOCALAPPDATA": str(tmp_path / "local"), "PATH": ""}
    assert apps.gemini_installed(env) is False


# ---------------------------------------------------------------- doctor.py

def test_doctor_redact_scrubs_user_paths_username_and_computername():
    env = {
        "LOCALAPPDATA": r"C:\Users\alice\AppData\Local",
        "APPDATA": r"C:\Users\alice\AppData\Roaming",
        "USERPROFILE": r"C:\Users\alice",
        "TEMP": r"C:\Users\alice\AppData\Local\Temp",
        "TMP": r"C:\Users\alice\AppData\Local\Temp",
        "USERNAME": "alice",
        "COMPUTERNAME": "ALICE-WORKSTATION",
    }
    raw = r"Settings: C:\Users\alice\AppData\Roaming\solidworks-mcp on ALICE-WORKSTATION by alice"
    redacted = doctor.redact(raw, env=env)
    assert "alice" not in redacted.lower()
    assert "ALICE-WORKSTATION" not in redacted
    assert "%APPDATA%" in redacted
    assert "<computer>" in redacted
    assert "<user>" in redacted


def test_doctor_check_volume_matches_40x20x10_block_minus_6mm_through_hole():
    expected = 40.0 * 20.0 * 10.0 - math.pi * (3.0 ** 2) * 10.0
    assert doctor.check_volume_mm3() == pytest.approx(expected, abs=1e-9)
