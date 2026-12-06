"""Tests for core/drawing.py math, tools/drawings.py layout, and tools/sheet_metal.py DXF layer rewriter."""

import math
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import drawing as dwg
from solidworks_mcp.tools import drawings as drawings_tool
from solidworks_mcp.tools import sheet_metal as sm_tool


# ---------------------------------------------------------------- core/drawing.py

@pytest.mark.parametrize(
    "text,expected",
    [
        ("1:2", (1.0, 2.0)),
        ("2:1", (2.0, 1.0)),
        ("1/5", (1.0, 5.0)),
        ("0.5", (0.5, 1.0)),
        ("auto", None),
        ("", None),
        (None, None),
        ("0:1", None),
        ("bad", None),
    ],
)
def test_drawing_parse_scale(text, expected):
    assert dwg.parse_scale(text) == expected


def test_drawing_scale_text():
    assert dwg.scale_text(0.5) == "1:2"
    assert dwg.scale_text(2.0) == "2:1"
    assert dwg.scale_text(1.0) == "1:1"


def test_drawing_view_and_sketch_transforms_with_rotation():
    # View at sheet position (0.20, 0.15), model origin at (0.21, 0.16), scale 0.5, rotated +90 deg
    view = SimpleNamespace(
        Position=[0.20, 0.15],
        Angle=math.pi / 2,
        ModelToViewTransform=SimpleNamespace(
            ArrayData=[
                1, 0, 0,
                0, 1, 0,
                0, 0, 1,
                0.21, 0.16, 0.0,
                0.5, 0, 0, 0,
            ]
        ),
    )
    frame = dwg.view_frame(view)
    assert frame["origin"] == (0.21, 0.16)
    assert frame["scale"] == 0.5

    vx, vy = dwg.to_view(frame, (0.04, 0.02, 0.0))
    assert (vx, vy) == pytest.approx((0.04, 0.02))

    sx, sy = dwg.view_to_sheet(frame, vx, vy)
    assert (sx, sy) == pytest.approx((0.23, 0.17))

    # dx = (0.23 - 0.20)/0.5 = 0.06, dy = (0.17 - 0.15)/0.5 = 0.04; rotate by -90 deg -> (0.04, -0.06)
    u, v = dwg.view_to_sketch(frame, vx, vy)
    assert (u, v) == pytest.approx((0.04, -0.06))


def test_drawing_table_box_handles_all_four_anchors():
    class FakeTable:
        RowCount = 2
        ColumnCount = 2

        def __init__(self, anchor):
            self.AnchorType = anchor

        def GetColumnWidth(self, c):
            return 0.03 if c == 0 else 0.07  # total width = 0.10

        def GetRowHeight(self, r):
            return 0.02  # total height = 0.04

        def GetAnnotation(self):
            class _Ann:
                def GetPosition(self):
                    return (0.20, 0.10, 0.0)

            return _Ann()

    assert dwg.table_box(FakeTable(1)) == pytest.approx((0.20, 0.06, 0.30, 0.10))  # top-left
    assert dwg.table_box(FakeTable(2)) == pytest.approx((0.10, 0.06, 0.20, 0.10))  # top-right
    assert dwg.table_box(FakeTable(3)) == pytest.approx((0.20, 0.10, 0.30, 0.14))  # bottom-left
    assert dwg.table_box(FakeTable(4)) == pytest.approx((0.10, 0.10, 0.20, 0.14))  # bottom-right


def test_corner_holds_a_view_detects_bottom_right_main_view():
    # Only (right, below) leaves the isometric free cell in bottom-right; every other combo puts a view there.
    assert drawings_tool._corner_holds_a_view("right", "below") is False
    assert drawings_tool._corner_holds_a_view("left", "above") is True
    assert drawings_tool._corner_holds_a_view("left", "below") is True
    assert drawings_tool._corner_holds_a_view("right", "above") is True


def test_dangling_dimensions_reports_angular_value_in_degrees():
    angle_rad = math.pi / 4  # 45 degrees
    fake_dim = SimpleNamespace(FullName="D1@Sketch1", SystemValue=angle_rad)

    class FakeDisplay:
        Type2 = 3  # angular

        def GetAnnotation(self):
            return SimpleNamespace(IsDangling=True)

        def GetDimension2(self, idx):
            return fake_dim

    fake_view = SimpleNamespace(Name="Drawing View1", GetDisplayDimensions=[FakeDisplay()])
    fake_drawing = SimpleNamespace(Sheet=lambda name: SimpleNamespace(GetViews=[fake_view]))

    rows = dwg.dangling_dimensions(fake_drawing, "Sheet1")
    assert len(rows) == 1
    assert rows[0]["value"] == pytest.approx(45.0)
    assert rows[0]["unit"] == "deg"


# ---------------------------------------------------------------- Pure-Python DXF Layer Rewriter

def _minimal_dxf(entities_block: str, insunits: int = 4) -> str:
    return (
        "0\nSECTION\n2\nHEADER\n"
        "9\n$HANDSEED\n5\n200\n"
        f"9\n$INSUNITS\n70\n{insunits}\n"
        "0\nENDSEC\n"
        "0\nSECTION\n2\nTABLES\n"
        "0\nTABLE\n2\nLAYER\n5\n2\n100\nAcDbSymbolTable\n70\n1\n"
        "0\nLAYER\n5\n10\n100\nAcDbSymbolTableRecord\n100\nAcDbLayerTableRecord\n2\n0\n70\n0\n62\n7\n6\nCONTINUOUS\n"
        "0\nENDTAB\n"
        "0\nENDSEC\n"
        "0\nSECTION\n2\nENTITIES\n"
        f"{entities_block}"
        "0\nENDSEC\n0\nEOF\n"
    )


def test_dxf_final_moves_bend_lines_and_notes_to_bend_layer():
    cut_line = "0\nLINE\n8\n0\n10\n0.0\n20\n0.0\n11\n100.0\n21\n0.0\n"
    bend_line = "0\nLINE\n8\n0\n10\n50.0\n20\n0.0\n11\n50.0\n21\n40.0\n"
    bend_note = "0\nMTEXT\n8\n0\n10\n50.0\n20\n20.0\n1\nUP 90 R2\n"

    dxf_plain = _minimal_dxf(cut_line)
    dxf_with_bends = _minimal_dxf(cut_line + bend_line + bend_note)

    out, moved_lines, moved_notes = sm_tool._final_dxf(dxf_with_bends, dxf_plain)
    assert moved_lines == 1
    assert moved_notes == 1
    assert "BEND\n" in out
    # Cut line remains on layer 0
    assert "0\nLINE\n8\n0\n10\n0.0\n" in out
    # $HANDSEED incremented from 0x200 to 0x201 and layer count from 1 to 2
    assert "9\n$HANDSEED\n5\n201\n" in out
    assert "100\nAcDbSymbolTable\n70\n2\n" in out


def test_dxf_unit_reader_maps_insunits(tmp_path):
    p_mm = tmp_path / "a.dxf"
    p_mm.write_text(_minimal_dxf("", insunits=4), encoding="latin-1")
    assert sm_tool._dxf_unit(str(p_mm)) == "mm"

    p_in = tmp_path / "b.dxf"
    p_in.write_text(_minimal_dxf("", insunits=1), encoding="latin-1")
    assert sm_tool._dxf_unit(str(p_in)) == "inch"
