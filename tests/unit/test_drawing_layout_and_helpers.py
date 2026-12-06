"""Unit tests for M3.1b: core/drawing_layout.py, drawing.to_mm, and model.require_closed_sketch."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import api, drawing, drawing_layout, model
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import annotations, drawings


def test_core_api_exports_drawing_layout_and_shared_constants():
    assert api.drawing_layout is drawing_layout
    assert drawings._corner_holds_a_view is drawing_layout.corner_holds_a_view
    assert drawings._mm is drawing.to_mm
    assert annotations._mm is drawing.to_mm
    # TITLE_CORNER keeps title block (margin + sum(col_widths) + 2 mm spare) free
    expected_right = drawing_layout.TITLE_BLOCK_MARGIN_M + sum(drawing_layout.TITLE_BLOCK_COL_WIDTHS_M) + 0.002
    assert math.isclose(drawing_layout.TITLE_CORNER[0], expected_right, abs_tol=1e-9)


def test_to_mm_validates_unit_even_when_value_is_none():
    assert drawing.to_mm(None, None) is None
    assert drawing.to_mm(None, "mm") is None
    assert drawing.to_mm(1.0, "inch") == pytest.approx(25.4)
    assert drawing.to_mm(2.0, "cm") == pytest.approx(20.0)
    assert drawing.to_mm(True, "mm") is True

    with pytest.raises(ToolError) as exc:
        drawing.to_mm(None, "bogus")
    assert exc.value.code == Err.INPUT


def test_drawing_layout_axis_plan_and_slots():
    toward = drawing_layout.axis_vector({"x": 0, "y": -10, "z": 0}, "front_direction")
    up = drawing_layout.axis_vector((0, 0, 5), "up")
    assert toward == (0, -1, 0)
    assert up == (0, 0, 1)

    view_name, angle = drawing_layout.main_view_plan(toward, up)
    assert view_name == "*Bottom"
    assert math.isclose(angle, 0.0, abs_tol=1e-9)

    plan = {"toward": (0, 0, 1), "up": (0, 1, 0), "right": (1, 0, 0), "w": 0.1, "h": 0.08, "d": 0.05}
    assert drawing_layout.slots(plan, first_angle=True, end_view=None) == ("right", "below")
    assert drawing_layout.slots(plan, first_angle=False, end_view="left") == ("left", "above")
    assert drawing_layout.corner_holds_a_view("right", "below") is False
    assert drawing_layout.corner_holds_a_view("left", "above") is True

    with pytest.raises(ToolError) as exc:
        drawing_layout.slots(plan, first_angle=True, end_view="front")
    assert exc.value.code == Err.INPUT


def test_drawing_layout_packed_places_first_and_third_angle():
    plan = {"w": 0.1, "h": 0.06, "d": 0.04}
    p1 = drawing_layout.packed_places(plan, 1.0, "first", sheet_h=0.297, margin=0.012, pad=0.006, gap=0.012)
    p3 = drawing_layout.packed_places(plan, 1.0, "third", sheet_h=0.297, margin=0.012, pad=0.006, gap=0.012)
    # First angle: main above third; third angle: main below third
    assert p1["main"][1] > p1["third"][1]
    assert p3["main"][1] < p3["third"][1]
    # End view is to the right of main in both packed layouts
    assert p1["end"][0] > p1["main"][0]
    assert p3["end"][0] > p3["main"][0]


def test_require_closed_sketch_handles_open_closed_and_error():
    closed_doc = SimpleNamespace(SketchManager=SimpleNamespace(ActiveSketch=None))
    assert model.has_active_sketch(closed_doc) is False
    model.require_closed_sketch(closed_doc)

    open_doc = SimpleNamespace(SketchManager=SimpleNamespace(ActiveSketch=object()))
    assert model.has_active_sketch(open_doc) is True
    with pytest.raises(ToolError) as exc:
        model.require_closed_sketch(open_doc, "Custom sketch msg")
    assert exc.value.code == Err.SKETCH
    assert "Custom sketch msg" in exc.value.message

    broken_doc = SimpleNamespace()
    assert model.has_active_sketch(broken_doc) is False
    model.require_closed_sketch(broken_doc)
