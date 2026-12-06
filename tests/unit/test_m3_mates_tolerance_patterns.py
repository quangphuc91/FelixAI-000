"""Unit tests for M3.3: angle-mate rollback/alignment, tolerance=0, and pattern feature checks."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import geometry, model, selecting
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import inspection, mates, patterns, selection


# ---------------------------------------------------------------- Mates (angle rollback & alignment-only edit)

class _FakeAngleFeat:
    def __init__(self, angle_rad: float, align: int = 0):
        self.Name = "Angle1"
        self._angle = angle_rad
        self._align = align

    def GetSpecificFeature2(self):
        feat = self

        class _Mate:
            Type = 6  # angle
            Alignment = feat._align
            DisplayDimension = None

        return _Mate()

    def GetDefinition(self):
        return SimpleNamespace(
            Angle=self._angle,
            FlipDimension=False,
            MateAlignment=self._align,
        )

    def GetErrorCode(self):
        return 0


def test_edit_mate_angle_alignment_only_skips_on_other_side(monkeypatch):
    feat = _FakeAngleFeat(math.radians(30.0), align=0)
    applied = []

    def fake_modify(asm, f, values):
        applied.append(dict(values))
        feat._align = values["MateAlignment"]
        return True

    # Simulate component turning 60 deg when MateAlignment flips (would fool on_other_side into flipping FlipDimension!)
    monkeypatch.setattr(mates.assembly, "find_mate", lambda asm, name: ("Angle1", feat))
    monkeypatch.setattr(mates, "_suppressed", lambda f: False)
    monkeypatch.setattr(mates, "_largest_turn_deg", lambda asm, pos: 60.0)
    monkeypatch.setattr(mates.assembly, "positions", lambda asm: {})
    monkeypatch.setattr(mates.assembly, "mate_problems", lambda asm: set())
    monkeypatch.setattr(mates.assembly, "moved_since", lambda asm, pos, unit: [{"name": "Part2-1", "origin_in_assembly": [0, 0, 0]}])
    monkeypatch.setattr(mates, "_mate_row", lambda name, f, unit: {"name": name, "type": "angle", "alignment": "anti_aligned"})
    monkeypatch.setattr(mates.sw.mates, "sw_modify_mate", fake_modify)
    monkeypatch.setattr(mates.sw.common, "sw_clear_selection", lambda asm: None)

    ctx = SimpleNamespace(doc=object(), app=None, to_m=lambda v, u: v, from_m=lambda v, u: v)
    res = mates.edit_mate(ctx, "Angle1", flip_alignment=True)
    assert res.success
    # Only ONE sw_modify_mate call (no spurious FlipDimension=True correction!)
    assert len(applied) == 1
    assert applied[0]["MateAlignment"] == 1
    assert applied[0]["FlipDimension"] is False


def test_edit_mate_angle_side_wrong_restores_flip_dimension_flag(monkeypatch):
    feat = _FakeAngleFeat(math.radians(30.0), align=0)
    applied = []

    def fake_modify(asm, f, values):
        applied.append(dict(values))
        return True

    # Turn stays 0 deg -> on_other_side() stays False even though flip_dimension=True -> side_wrong triggers restore_old()
    monkeypatch.setattr(mates.assembly, "find_mate", lambda asm, name: ("Angle1", feat))
    monkeypatch.setattr(mates, "_suppressed", lambda f: False)
    monkeypatch.setattr(mates, "_largest_turn_deg", lambda asm, pos: 0.0)
    monkeypatch.setattr(mates.assembly, "positions", lambda asm: {})
    monkeypatch.setattr(mates.assembly, "mate_problems", lambda asm: set())
    monkeypatch.setattr(mates.sw.mates, "sw_modify_mate", fake_modify)
    monkeypatch.setattr(mates.sw.common, "sw_clear_selection", lambda asm: None)

    ctx = SimpleNamespace(doc=object(), app=None, to_m=lambda v, u: v, from_m=lambda v, u: v)
    with pytest.raises(ToolError) as exc:
        mates.edit_mate(ctx, "Angle1", flip_dimension=True)
    assert exc.value.code == Err.FEATURE
    # 1st call: initial apply(FlipDimension=True), 2nd: retry(FlipDimension=True), 3rd: restore_old(FlipDimension=True)
    assert len(applied) == 3
    assert applied[-1]["FlipDimension"] is True
    assert applied[-1]["Angle"] == pytest.approx(math.radians(30.0))


# ---------------------------------------------------------------- tolerance=0

def test_tolerance_m_accepts_zero_and_rejects_invalid():
    assert selecting.tolerance_m(None) == geometry.PICK_TOLERANCE_M
    assert selecting.tolerance_m(0, "mm") == 0.0
    assert selecting.tolerance_m(0.0, "inch") == 0.0
    assert selecting.tolerance_m(2.5, "mm") == pytest.approx(0.0025)

    for bad in (-0.1, True, False, float("nan"), float("inf"), "0"):
        with pytest.raises(ToolError) as exc:
            selecting.tolerance_m(bad)
        assert exc.value.code == Err.INPUT


def test_select_edges_and_measure_distance_honor_zero_tolerance(monkeypatch):
    fake_edge = object()
    monkeypatch.setattr(geometry, "all_edges", lambda doc: [fake_edge])
    # Nearest edge is 0.1 mm (0.0001 m) away: within default 0.5 mm, OUTSIDE tolerance=0!
    monkeypatch.setattr(geometry, "distance_to", lambda e, p: 0.0001)
    monkeypatch.setattr(inspection, "doc_type", lambda doc: 1)

    ctx = SimpleNamespace(doc=object(), to_m=lambda v, u: float(v) * 0.001, from_m=lambda v, u: float(v) * 1000.0)

    with pytest.raises(ToolError) as exc_sel:
        selection.select_edges(ctx, points=[{"x": 0, "y": 0, "z": 0}], tolerance=0, unit="mm")
    assert exc_sel.value.code == Err.SELECTION
    assert "0.000mm" in exc_sel.value.message

    with pytest.raises(ToolError) as exc_meas:
        inspection.measure_distance(
            ctx,
            point1={"x": 0, "y": 0, "z": 0},
            point2={"x": 10, "y": 0, "z": 0},
            between="edges",
            tolerance=0,
            unit="mm",
        )
    assert exc_meas.value.code == Err.SELECTION


# ---------------------------------------------------------------- Patterns

def test_dead_feature_deletes_feature_with_rebuild_error_even_if_volume_changed(monkeypatch):
    deleted = []
    feat = SimpleNamespace(Name="LPattern1", GetErrorCode=2)
    monkeypatch.setattr(model, "delete_feature", lambda doc, f: deleted.append(f) or True)
    monkeypatch.setattr(model, "volume_mm3", lambda doc: 1500.0)  # changed from 1000.0

    data = {}
    assert patterns._dead_feature(object(), feat, 1000.0, data) is True
    assert data.get("rebuild_error") is True
    assert deleted == [feat]


def test_body_feature_names_skips_sheet_metal_weldment_and_folder_types():
    class _Node:
        def __init__(self, name, kind, nxt=None):
            self.Name = name
            self._kind = kind
            self._next = nxt

        def GetTypeName2(self):
            return self._kind

        def GetNextFeature(self):
            return self._next

    nodes = [
        ("Sheet-Metal", "SheetMetal"),
        ("Base-Flange1", "SMBaseFlange"),
        ("Cut-Extrude1", "ICE"),
        ("Flat-Pattern", "FlatPattern"),
        ("Weldment", "WeldmentFeature"),
        ("Cut list", "CutListFolder"),
        ("Folder1", "FtrFolder"),
        ("Design Table", "DesignTableFeature"),
        ("Mates", "MateGroup"),
    ]
    head = None
    for name, kind in reversed(nodes):
        head = _Node(name, kind, head)

    doc = SimpleNamespace(FirstFeature=lambda: head)
    # Note: value() checks MethodType on bound methods; wrap doc properly
    class _Doc:
        def FirstFeature(self):
            return head

    names = patterns._body_feature_names(_Doc())
    assert names == ["Base-Flange1", "Cut-Extrude1"]
    assert patterns._resolve_features(_Doc(), None) == ["Cut-Extrude1"]
