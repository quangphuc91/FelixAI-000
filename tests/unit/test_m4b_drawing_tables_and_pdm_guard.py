"""Unit tests for M4B: C:\\AESI PDM read-only guard and AESI drawing tables/stamps/notes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import drawing as dwg
from solidworks_mcp.core import files, settings
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import drawing_tables as dt


def _make_fake_aesi_vault(root: Path) -> Path:
    base = root / "Administration" / "Templates"
    for rel in (
        "Revision Table/AESI Rev Table.sldrevtbt",
        "Weldment Cut List/AESI Weldment Cut List.sldwldtbt",
        "Hole Table/hole table--sizes combined--letters.sldholtbt",
        "Drawing Stamps/CONFIDENTIAL.SLDBLK",
        "Drawing Stamps/CUSTOMER APPROVAL.SLDBLK",
    ):
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("stub", encoding="utf-8")
    return root


class _FakeTable:
    def __init__(self, rows):
        self._rows = rows
        self.RowCount = len(rows)
        self.ColumnCount = len(rows[0])

    def Text(self, r, c):
        return self._rows[r][c]


def test_c_aesi_is_protected_read_only_by_default():
    assert r"C:\AESI" in settings.DEFAULTS["protected_paths"]
    with pytest.raises(ToolError) as exc:
        files.check_writable(r"C:\AESI\Administration\Templates\AESI Part.prtdot", "save")
    assert exc.value.code == Err.SAVE
    assert r"C:\AESI" in exc.value.message


def test_add_revision_table_uses_aesi_template_and_adds_row(monkeypatch, tmp_path: Path):
    vault = _make_fake_aesi_vault(tmp_path / "AESI")
    settings.set_override(standards_root=str(vault))

    table = _FakeTable([["REV", "DESCRIPTION", "DATE"], ["A", "", "2026-12-06"]])
    calls = {}

    def fake_insert(drawing, x, y, template="", shape=3, anchor=2, use_anchor=False):
        calls["template"] = template
        calls["shape"] = shape
        return table

    def fake_set_cell(tbl, r, c, txt):
        tbl._rows[r][c] = txt

    monkeypatch.setattr(dt.sw.drawing_tables, "sw_sheet_tables_by_type", lambda d, t: [])
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_insert_revision_table", fake_insert)
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_add_revision_row", lambda t, r: 1)
    monkeypatch.setattr(dt.sw.drawing, "sw_set_cell", fake_set_cell)
    monkeypatch.setattr(dt.sw.drawing, "sw_finish", lambda d: None)
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.4318, 0.2794, "B"))
    monkeypatch.setattr(dwg, "table_box", lambda t: None)

    ctx = SimpleNamespace(doc=object(), app=None)
    res = dt.add_revision_table(ctx, revision="A", description="INITIAL RELEASE", shape="triangle")
    assert res.success
    assert Path(calls["template"]).name == "AESI Rev Table.sldrevtbt"
    assert calls["shape"] == 3
    assert res.data["revision_added"] == "A"
    assert res.data["rows"][0][1] == "INITIAL RELEASE"


def test_add_weldment_cut_list_uses_aesi_template_and_checks_part_view(monkeypatch, tmp_path: Path):
    vault = _make_fake_aesi_vault(tmp_path / "AESI")
    settings.set_override(standards_root=str(vault))

    table = _FakeTable([["ITEM NO.", "QTY.", "DESCRIPTION", "LENGTH"], ["1", "2", "A500 TUBE", "12.00"]])
    used_tpl = []

    def fake_insert(view, x, y, configuration="", template="", anchor=2, use_anchor=False, extra_configs=None):
        used_tpl.append(template)
        return table

    view = SimpleNamespace(Name="Drawing View1", ReferencedConfiguration="Default")
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_sheet_tables_by_type", lambda d, t: [])
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_insert_weldment_table", fake_insert)
    monkeypatch.setattr(dt.sw.weldments, "sw_update_cut_list", lambda d: None)
    monkeypatch.setattr(dt.sw.drawing, "sw_finish", lambda d: None)
    monkeypatch.setattr(dwg, "views", lambda d: [view])
    monkeypatch.setattr(dwg, "view_model", lambda v: (SimpleNamespace(GetConfigurationNames=["Default<As Welded>"]), 1, "frame.SLDPRT"))
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.4318, 0.2794, "B"))
    monkeypatch.setattr(dwg, "table_box", lambda t: None)

    ctx = SimpleNamespace(doc=object(), app=None)
    res = dt.add_weldment_cut_list(ctx)
    assert res.success
    assert Path(used_tpl[0]).name == "AESI Weldment Cut List.sldwldtbt"
    assert res.data["items"] == 1


def test_add_hole_table_picks_lower_left_origin_and_circles(monkeypatch, tmp_path: Path):
    vault = _make_fake_aesi_vault(tmp_path / "AESI")
    settings.set_override(standards_root=str(vault))

    p_top = {"id": "P1", "at": (0.05, 0.08), "_obj": object()}
    p_ll = {"id": "P2", "at": (0.0, 0.0), "_obj": object()}
    c1 = {"id": "E1", "kind": "circle", "center": (0.02, 0.02), "radius": 0.005, "_obj": object()}
    l1 = {"id": "E2", "kind": "line", "start": (0.0, 0.0), "end": (0.05, 0.0), "_obj": object()}
    view = SimpleNamespace(Name="Drawing View1")
    table = _FakeTable([["TAG", "X LOC", "Y LOC", "SIZE"], ["A1", "0.787", "0.787", "1/4"]])
    captured = {}

    def fake_hole_table(drawing, target, origin_obj, origin_xy, hole_items, x, y, start_value="A", template="", anchor=2):
        captured["origin_obj"] = origin_obj
        captured["holes"] = len(hole_items)
        captured["template"] = template
        return table

    monkeypatch.setattr(dwg, "find_view", lambda d, v, t: view)
    monkeypatch.setattr(dwg, "view_entities", lambda v: ([c1, l1], [p_top, p_ll]))
    monkeypatch.setattr(dwg, "view_frame", lambda v: {"origin": (0.1, 0.1), "scale": 1.0, "rot": None, "pos": (0.1, 0.1), "angle": 0.0})
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.4318, 0.2794, "B"))
    monkeypatch.setattr(dwg, "table_box", lambda t: None)
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_insert_hole_table", fake_hole_table)
    monkeypatch.setattr(dt.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=object(), app=None)
    res = dt.add_hole_table(ctx, view="Drawing View1")
    assert res.success
    assert captured["origin_obj"] is p_ll["_obj"]
    assert captured["holes"] == 1
    assert Path(captured["template"]).name == "hole table--sizes combined--letters.sldholtbt"
    assert res.data["origin_point"] == "P2"


def test_add_drawing_stamp_and_note(monkeypatch, tmp_path: Path):
    vault = _make_fake_aesi_vault(tmp_path / "AESI")
    settings.set_override(standards_root=str(vault))

    inserted_blocks = []
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.4318, 0.2794, "B"))
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_insert_block",
                        lambda app, d, path, x, y, scale=1.0, angle_deg=0.0: inserted_blocks.append(path) or object())
    monkeypatch.setattr(dt.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=object(), app=None)
    res_stamp = dt.add_drawing_stamp(ctx, name="CONFIDENTIAL")
    assert res_stamp.success
    assert Path(inserted_blocks[0]).name == "CONFIDENTIAL.SLDBLK"

    with pytest.raises(ToolError) as exc:
        dt.add_drawing_stamp(ctx, name="NONEXISTENT")
    assert exc.value.code == Err.NOT_FOUND
    assert "CONFIDENTIAL" in exc.value.message

    note_calls = []
    monkeypatch.setattr(dt.sw.drawing_tables, "sw_insert_note",
                        lambda d, txt, x, y, view=None, attach_obj=None, height_m=None: note_calls.append((txt, height_m)) or object())
    res_note = dt.add_drawing_note(ctx, text="BREAK ALL SHARP EDGES .015 MAX", height=0.125, unit="inch")
    assert res_note.success
    assert note_calls[0][0] == "BREAK ALL SHARP EDGES .015 MAX"
    assert note_calls[0][1] == pytest.approx(0.125 * 0.0254, abs=1e-6)
