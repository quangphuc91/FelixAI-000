"""Tests for core/backup.py and core/autosave.py file-safety guarantees."""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import autosave, backup, com, settings
from solidworks_mcp.core.results import Err, ToolError, ok
from tests.conftest import FakeApp, FakeDoc


def _fake_tool(name: str, needs: str = "part", writes=(), accepted=()):
    return SimpleNamespace(name=name, needs=needs, writes=writes, accepted=set(accepted))


def test_backup_copies_user_file_exclusively_on_first_change(isolated_server_state):
    user_file = isolated_server_state.tmp_path / "customer_bracket.SLDPRT"
    user_file.write_bytes(b"ORIGINAL_CAD_BYTES")

    doc = FakeDoc(title="customer_bracket.SLDPRT", path=str(user_file), doc_type=1, dirty=True)
    app = FakeApp(active_doc=doc)
    ctx = SimpleNamespace(_app=app)
    tool = _fake_tool("extrude_sketch")

    com.call_number[0] += 1
    backup.before(ctx, tool, {})
    res = backup.after(ok("Extruded"), tool, {}, ctx)

    assert "Backed up your original" in res.message
    copies = list(isolated_server_state.backups.glob("customer_bracket*.SLDPRT"))
    assert len(copies) == 1
    assert copies[0].read_bytes() == b"ORIGINAL_CAD_BYTES"

    # Second change does NOT make another copy or repeat the message
    com.call_number[0] += 1
    backup.before(ctx, tool, {})
    res2 = backup.after(ok("Extruded 2"), tool, {}, ctx)
    assert "Backed up" not in res2.message
    assert len(list(isolated_server_state.backups.glob("customer_bracket*.SLDPRT"))) == 1


def test_backup_does_not_copy_read_only_call_on_clean_user_file(isolated_server_state):
    user_file = isolated_server_state.tmp_path / "clean_part.SLDPRT"
    user_file.write_bytes(b"CLEAN")
    doc = FakeDoc(title="clean_part.SLDPRT", path=str(user_file), doc_type=1, dirty=False)
    ctx = SimpleNamespace(_app=FakeApp(active_doc=doc))
    tool = _fake_tool("measure_part")

    com.call_number[0] += 1
    backup.before(ctx, tool, {})
    res = backup.after(ok("Measured"), tool, {}, ctx)
    assert "Backed up" not in res.message
    assert not isolated_server_state.backups.exists()


def test_backup_copies_existing_user_file_before_overwrite_replace(isolated_server_state):
    existing = isolated_server_state.tmp_path / "existing.step"
    existing.write_bytes(b"OLD_STEP")
    tool = _fake_tool("export_step", needs="any", writes=("filepath",))

    com.call_number[0] += 1
    backup.before(None, tool, {"filepath": str(existing)})
    res = backup.after(ok("Exported"), tool, {"filepath": str(existing)}, None)

    assert "Backed up" in res.message
    copies = list(isolated_server_state.backups.glob("existing*.step"))
    assert len(copies) == 1
    assert copies[0].read_bytes() == b"OLD_STEP"


def test_backup_refuses_replace_when_backup_destination_is_protected(isolated_server_state):
    existing = isolated_server_state.tmp_path / "existing.step"
    existing.write_bytes(b"OLD_STEP")
    # Protect the backup directory so copying fails
    settings.set_override(protected_paths=[str(isolated_server_state.backups)])
    tool = _fake_tool("export_step", needs="any", writes=("filepath",))

    com.call_number[0] += 1
    with pytest.raises(ToolError) as exc:
        backup.before(None, tool, {"filepath": str(existing)})
    assert exc.value.code == Err.SAVE
    assert "Couldn't back up" in exc.value.message


def test_autosave_saves_server_created_part_and_respects_guards(isolated_server_state):
    part_path = isolated_server_state.tmp_path / "my_new_part.SLDPRT"
    doc = FakeDoc(title="my_new_part.SLDPRT", path=str(part_path), doc_type=1, dirty=True)
    ctx = SimpleNamespace(_app=FakeApp(active_doc=doc))

    # Simulate server creating the file via save_document (did not exist before)
    save_tool = _fake_tool("save_document", needs="any", writes=("filepath",))
    com.call_number[0] += 1
    backup.before(ctx, save_tool, {"filepath": str(part_path)})
    part_path.write_bytes(b"SAVED_V0")
    backup.after(ok("Saved"), save_tool, {"filepath": str(part_path)}, ctx)

    # First changing call on our part -> auto-saves with version copy
    settings.set_override(auto_save=True, auto_save_minutes=5, auto_save_versions=True)
    change_tool = _fake_tool("extrude_sketch")
    com.call_number[0] += 1
    backup.before(ctx, change_tool, {})
    res = backup.after(ok("Extruded"), change_tool, {}, ctx)
    res = autosave.after(res, change_tool, {}, ctx)

    assert res.data["auto_save"] == "saved"
    assert res.data["auto_saved"] == str(part_path)
    assert doc.saved_count == 1
    assert Path(res.data["auto_saved_version"]).name == "my_new_part_v1.SLDPRT"

    # Immediate second change before 5 minutes -> "not due"
    doc._dirty = True
    com.call_number[0] += 1
    backup.before(ctx, change_tool, {})
    res2 = backup.after(ok("Fillet"), change_tool, {}, ctx)
    res2 = autosave.after(res2, change_tool, {}, ctx)
    assert res2.data["auto_save"] == "not due"
    assert doc.saved_count == 1


def test_autosave_never_saves_assemblies_or_open_sketches(isolated_server_state):
    asm_path = isolated_server_state.tmp_path / "our_asm.SLDASM"
    asm_doc = FakeDoc(title="our_asm.SLDASM", path=str(asm_path), doc_type=2, dirty=True)
    ctx = SimpleNamespace(_app=FakeApp(active_doc=asm_doc))

    save_tool = _fake_tool("save_document", needs="any", writes=("filepath",))
    com.call_number[0] += 1
    backup.before(ctx, save_tool, {"filepath": str(asm_path)})
    asm_path.write_bytes(b"ASM")
    backup.after(ok("Saved"), save_tool, {"filepath": str(asm_path)}, ctx)

    mate_tool = _fake_tool("add_mate", needs="assembly")
    com.call_number[0] += 1
    backup.before(ctx, mate_tool, {})
    res = backup.after(ok("Mated"), mate_tool, {}, ctx)
    res = autosave.after(res, mate_tool, {}, ctx)

    assert "not for assemblies" in res.data["auto_save"]
    assert asm_doc.saved_count == 0
