"""Unit tests for M4.3: ANSI A-E paper sizes, US scales, AESI sheet format preservation, and BOM template."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import drawing as dwg
from solidworks_mcp.core import settings, sw
from solidworks_mcp.tools import annotations


def test_ansi_paper_sizes_and_us_scales():
    assert dwg.SHEETS["A"] == (0, 0.2794, 0.2159)
    assert dwg.SHEETS["B"] == (2, 0.4318, 0.2794)
    assert dwg.SHEETS["C"] == (3, 0.5588, 0.4318)
    assert dwg.SHEETS["D"] == (4, 0.8636, 0.5588)
    assert dwg.SHEETS["E"] == (5, 1.1176, 0.8636)

    assert dwg._size_name(0.4318, 0.2794) == "B"
    assert dwg._size_name(1.1176, 0.8636) == "E"
    assert dwg._size_name(0.420, 0.297) == "A3"

    assert dwg.scales_for("B") == dwg.US_SCALES
    assert dwg.scales_for("ANSI-E") == dwg.US_SCALES
    assert dwg.scales_for("A3") == dwg.SCALES


def test_sw_set_sheet_preserves_custom_aesi_sheet_format():
    calls = []

    class FakeSheet:
        def GetProperties2(self):
            # paper=2 (B), templateIn=12 (Custom), scale=1:1, first_angle=False (third), 17x11 in
            return [2, 12, 1.0, 1.0, 0, 0.4318, 0.2794]

        def SetScale(self, num, den, a, b):
            calls.append(("SetScale", num, den))

        def SetProperties2(self, paper, tpl_in, num, den, first_angle, w, h, same):
            calls.append(("SetProperties2", paper, tpl_in, num, den, first_angle))

    # Same projection (third-angle) + matching B size -> uses SetScale, leaves .slddrt untouched!
    sw.drawing.sw_set_sheet(FakeSheet(), 2, 1.0, 4.0, False, 0.4318, 0.2794, preserve_format=True)
    assert calls == [("SetScale", 1.0, 4.0)]

    # Projection changed (first-angle) -> calls SetProperties2 with templateIn=12 (NOT 13)
    calls.clear()
    sw.drawing.sw_set_sheet(FakeSheet(), 2, 1.0, 4.0, True, 0.4318, 0.2794, preserve_format=True)
    assert calls == [("SetProperties2", 2, 12, 1.0, 4.0, True)]


def test_sw_new_sheet_attaches_additional_sheet_format(tmp_path: Path):
    fmt = tmp_path / "AESI ADDITIONAL SHEETS - B.slddrt"
    fmt.write_text("stub", encoding="utf-8")
    recorded = []

    class FakeDrawing:
        def NewSheet4(self, *args):
            recorded.append(args)
            return True

    assert sw.drawing.sw_new_sheet(FakeDrawing(), "Sheet2", 2, 1.0, 2.0, False, 0.4318, 0.2794, sheet_format=str(fmt))
    assert recorded[0][2] == 12           # swDwgTemplateCustom
    assert recorded[0][6] == str(fmt)     # sheet format path

    recorded.clear()
    assert sw.drawing.sw_new_sheet(FakeDrawing(), "Sheet3", 8, 1.0, 2.0, True, 0.420, 0.297, sheet_format="")
    assert recorded[0][2] == 13           # swDwgTemplateNone
    assert recorded[0][6] == ""


def test_add_bom_table_uses_aesi_bom_template_automatically(monkeypatch, tmp_path: Path):
    vault = tmp_path / "AESI"
    bom_tpl = vault / "Administration" / "Templates" / "BOM" / "AESI Drawing BOM.sldbomtbt"
    bom_tpl.parent.mkdir(parents=True)
    bom_tpl.write_text("stub", encoding="utf-8")
    settings.set_override(standards_root=str(vault))

    inserted = []

    class FakeTable:
        RowCount = 2
        ColumnCount = 3

        def Text(self, r, c):
            rows = [["ITEM NO.", "PART NUMBER", "QTY."], ["1", "Part1", "1"]]
            return rows[r][c]

    def fake_insert_bom(view, x, y, bom_type, cfg, template=""):
        inserted.append(template)
        return FakeTable()

    view = SimpleNamespace(Name="Drawing View1", ReferencedConfiguration="Default")
    monkeypatch.setattr(dwg, "assembly_view", lambda d, v, t: view)
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.4318, 0.2794, "B"))
    monkeypatch.setattr(dwg, "sheet_tables", lambda d: [])
    monkeypatch.setattr(dwg, "table_box", lambda t: None)
    monkeypatch.setattr(annotations.sw.drawing, "sw_insert_bom", fake_insert_bom)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=object(), app=None)
    res = annotations.add_bom_table(ctx)
    assert res.success
    assert inserted == [str(bom_tpl)]
    assert res.data["template"] == "AESI Drawing BOM.sldbomtbt"
