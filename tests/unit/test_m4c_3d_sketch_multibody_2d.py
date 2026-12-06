"""Unit tests for M4C: 3D Sketch, Multi-Body Booleans, and Advanced 2D Sketch tools."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from solidworks_mcp.core import geometry, model, sketch as sk
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import cad_advanced as ca
from solidworks_mcp.tools import sketches


# ---------------------------------------------------------------- 3D Sketch

def test_create_draw_and_close_3d_sketch(monkeypatch):
    state = {"open": None, "lines": []}

    class _Fake3DSketch:
        Name = "3DSketch1"

        def Is3D(self):
            return True

    def fake_toggle(doc):
        state["open"] = None if state["open"] is not None else _Fake3DSketch()

    monkeypatch.setattr(model, "has_active_sketch", lambda doc: state["open"] is not None)
    monkeypatch.setattr(sk, "open_sketch", lambda doc: state["open"])
    monkeypatch.setattr(sk, "active_sketch", lambda doc: state["open"])
    monkeypatch.setattr(ca.sw.common, "sw_clear_selection", lambda doc: None)
    monkeypatch.setattr(ca.sw.cad_advanced, "sw_insert_3d_sketch", fake_toggle)
    monkeypatch.setattr(ca.sw.cad_advanced, "sw_3d_line", lambda doc, a, b: state["lines"].append((a, b)) or object())

    ctx = SimpleNamespace(doc=object(), to_m=lambda v, u: float(v) * 0.0254, from_m=lambda v, u: float(v) / 0.0254)

    r1 = ca.create_3d_sketch(ctx)
    assert r1.success and r1.data["sketch"] == "3DSketch1"

    r2 = ca.draw_3d_line(ctx, 0, 0, 0, 10, 0, 0, unit="inch")
    assert r2.success and r2.data["length"] == pytest.approx(10.0)

    r3 = ca.draw_3d_polyline(
        ctx,
        points=[{"x": 0, "y": 0, "z": 0}, {"x": 0, "y": 10, "z": 0}, {"x": 12, "y": 10, "z": 0}],
        closed=True,
        unit="inch",
    )
    assert r3.success and r3.data["segments"] == 3

    # close_sketch handles 3D sketch cleanly without running 2D solver
    r4 = sketches.close_sketch(ctx)
    assert r4.success and r4.data["is_3d"] is True
    assert state["open"] is None


def test_draw_3d_line_refuses_when_2d_sketch_is_open(monkeypatch):
    class _Fake2DSketch:
        Name = "Sketch1"

        def Is3D(self):
            return False

    monkeypatch.setattr(sk, "active_sketch", lambda doc: _Fake2DSketch())
    ctx = SimpleNamespace(doc=object(), to_m=lambda v, u: float(v), from_m=lambda v, u: float(v))
    with pytest.raises(ToolError) as exc:
        ca.draw_3d_line(ctx, 0, 0, 0, 1, 0, 0)
    assert exc.value.code == Err.SKETCH


# ---------------------------------------------------------------- Multi-Body Booleans

def test_combine_bodies_and_delete_keep_bodies(monkeypatch):
    assert ca._BODY_OPS == {"common": 15901, "subtract": 15902, "add": 15903}

    bodies = [SimpleNamespace(Name="Boss-Extrude1"), SimpleNamespace(Name="Boss-Extrude2")]
    calls = []

    def fake_combine(doc, op_code, main_name, tool_names):
        calls.append((op_code, main_name, list(tool_names)))
        bodies[:] = [SimpleNamespace(Name="Combine1")]
        return SimpleNamespace(Name="Combine1", GetErrorCode=0)

    monkeypatch.setattr(model, "has_active_sketch", lambda doc: False)
    monkeypatch.setattr(geometry, "solid_bodies", lambda doc: list(bodies))
    monkeypatch.setattr(model, "volume_mm3", lambda doc: 5000.0)
    monkeypatch.setattr(model, "rebuild", lambda doc: True)
    monkeypatch.setattr(model, "feature_error", lambda feat: False)
    monkeypatch.setattr(ca.sw.cad_advanced, "sw_combine_bodies", fake_combine)

    ctx = SimpleNamespace(doc=object())
    with pytest.raises(ToolError) as exc:
        ca.combine_bodies(ctx, operation="subtract")
    assert exc.value.code == Err.INPUT

    res = ca.combine_bodies(ctx, operation="subtract", main_body="Boss-Extrude1", tool_bodies=["Boss-Extrude2"])
    assert res.success
    assert calls == [(15902, "Boss-Extrude1", ["Boss-Extrude2"])]
    assert res.data["solid_bodies"] == 1

    # Delete/Keep bodies refuses deleting all remaining bodies
    with pytest.raises(ToolError) as exc_del:
        ca.delete_keep_bodies(ctx, bodies=["Combine1"], keep=False)
    assert exc_del.value.code == Err.INPUT

    # Keep=True with 2 bodies succeeds
    bodies[:] = [SimpleNamespace(Name="BodyA"), SimpleNamespace(Name="BodyB")]
    monkeypatch.setattr(
        ca.sw.cad_advanced,
        "sw_delete_keep_bodies",
        lambda doc, names, keep: (bodies.__setitem__(slice(None), [SimpleNamespace(Name="BodyA")]),
                                  SimpleNamespace(Name="Body-Delete/Keep1"))[1],
    )
    res_keep = ca.delete_keep_bodies(ctx, bodies=["BodyA"], keep=True)
    assert res_keep.success and res_keep.data["solid_bodies"] == 1


# ---------------------------------------------------------------- Advanced 2D Sketch

def test_offset_and_mirror_sketch_entities(monkeypatch):
    class _FakeSeg:
        def __init__(self, seg_type=0):
            self._type = seg_type

        def GetType(self):
            return self._type

    class _Fake2D:
        Name = "Sketch1"

        def Is3D(self):
            return False

    segs = [_FakeSeg(0), _FakeSeg(0)]
    monkeypatch.setattr(sk, "active_sketch", lambda doc: _Fake2D())
    monkeypatch.setattr(sk, "segments", lambda doc, s: list(segs))
    monkeypatch.setattr(sk, "count", lambda doc, s: len(segs))
    monkeypatch.setattr(sk, "new_entity_ids", lambda doc, s, before, data: "")

    def fake_offset(doc, chosen, offset_m, **kw):
        segs.append(_FakeSeg(0))
        return True

    def fake_mirror(doc, chosen, mirror_obj):
        segs.append(_FakeSeg(0))
        return True

    monkeypatch.setattr(ca.sw.cad_advanced, "sw_sketch_offset", fake_offset)
    monkeypatch.setattr(ca.sw.cad_advanced, "sw_sketch_mirror", fake_mirror)

    ctx = SimpleNamespace(doc=object(), to_m=lambda v, u: float(v) * 0.0254, from_m=lambda v, u: float(v) / 0.0254)
    r_off = ca.offset_sketch_entities(ctx, offset=0.25, unit="inch")
    assert r_off.success and r_off.data["created"] == 1

    with pytest.raises(ToolError) as exc_self:
        ca.mirror_sketch_entities(ctx, entities=[1], about=1)
    assert exc_self.value.code == Err.INPUT

    r_mir = ca.mirror_sketch_entities(ctx, entities=[2], about=1)
    assert r_mir.success and r_mir.data["created"] == 1
