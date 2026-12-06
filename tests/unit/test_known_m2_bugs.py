"""Strict xfail regression pins for confirmed P0/P1 upstream bugs scheduled for M2.

Every test here is marked @pytest.mark.xfail(strict=True):
- On M1 (unmodified upstream code), these tests reproduce each real bug and pass as XFAIL.
- As each bug is fixed in M2, pytest flags XPASS, prompting removal of xfail to lock in permanent coverage.
"""

from types import SimpleNamespace

import pytest

from solidworks_mcp.core import assembly as core_asm
from solidworks_mcp.core import connection as conn_mod
from solidworks_mcp.core import sketch as core_sketch
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import features as features_tool
from solidworks_mcp.tools import materials as materials_tool
from solidworks_mcp.tools import sketch_define
from tests.conftest import FakeApp, FakeDoc, FakeFeature


def test_assembly_mate_rows_and_error_codes_recurse_into_mate_folders():
    nested_mate = FakeFeature("Coincident1", "MateCoincident", error_code=12)
    folder = FakeFeature("BracketMates", "FtrFolder", subfeatures=[nested_mate])
    mate_group = FakeFeature("Mates", "MateGroup", subfeatures=[folder])
    asm = FakeDoc(title="Asm1.SLDASM", doc_type=2, features=[mate_group])

    rows = core_asm.mate_rows(asm)
    names = [r["name"] for r in rows]
    assert names == ["Coincident1"]
    assert core_asm.mate_error_codes(asm) == {"Coincident1": 12}


@pytest.mark.xfail(strict=True, reason="M2 P1 bug: tools/materials.py permanently caches [] when loaded before SW connects on non-default path")
def test_materials_cache_is_not_poisoned_by_empty_lookup(monkeypatch, tmp_path):
    monkeypatch.setattr(materials_tool, "_cache", None)
    # First call: no database files found
    monkeypatch.setattr(materials_tool, "_database_files", lambda exe: [])
    assert materials_tool._load(None) == []

    # Second call: valid .sldmat file now discoverable after SW connects
    mat_file = tmp_path / "solidworks materials.sldmat"
    mat_file.write_text(
        '<classification name="Steel"><material name="AISI 304"><DENS value="8000"/></material></classification>',
        encoding="utf-8",
    )
    monkeypatch.setattr(materials_tool, "_database_files", lambda exe: [str(mat_file)])
    loaded = materials_tool._load(r"C:\CustomSW\SLDWORKS.exe")
    assert any(m["name"] == "AISI 304" for m in loaded)


def test_add_sketch_relation_double_origin_raises_tool_error():
    fake_sketch = SimpleNamespace(Name="Sketch1", GetSketchSegments=lambda: [])
    doc = FakeDoc(title="Part1", doc_type=1, active_sketch=fake_sketch)
    ctx = SimpleNamespace(doc=doc, app=FakeApp(active_doc=doc))

    with pytest.raises(ToolError) as exc:
        sketch_define.add_sketch_relation(ctx, "coincident", ["origin", "origin"])
    assert exc.value.code == Err.INPUT


def test_sketch_require_defined_does_not_leak_last_define_across_documents():
    def _defined_sketch_doc(title: str):
        sk = SimpleNamespace(Name="Sketch1", GetConstrainedStatus=3)
        feat = FakeFeature("Sketch1", "ProfileFeature", specific=sk)
        return FakeDoc(title=title, doc_type=1, features=[feat])

    doc_a = _defined_sketch_doc("PartA.SLDPRT")
    doc_b = _defined_sketch_doc("PartB.SLDPRT")
    core_sketch._last_define.update(doc="PartA.SLDPRT", sketch="Sketch1", text="its drawn sizes became Drawn1 = 10 mm")

    # Wrong doc does not consume or receive PartA's note
    assert core_sketch.require_defined(doc_b, "Sketch1") == ""
    # Right doc receives it once and consumes it
    note_a = core_sketch.require_defined(doc_a, "Sketch1")
    assert "Drawn1" in note_a
    # Second call on same doc does not repeat stale note
    assert core_sketch.require_defined(doc_a, "Sketch1") == ""


def test_cut_extrude_and_extrude_sketch_omit_default_blind_in_schema():
    from solidworks_mcp.core import registry

    for tool_name in ("extrude_sketch", "cut_extrude"):
        prop = registry.TOOLS[tool_name].schema["properties"]["end_condition"]
        assert "default" not in prop


def test_define_before_closing_formats_angular_drawn_sizes_in_degrees(monkeypatch):
    import math

    sk = SimpleNamespace(Name="Sketch1", GetConstrainedStatus=2)
    doc = FakeDoc(title="SlotPart.SLDPRT", doc_type=1, active_sketch=sk)
    monkeypatch.setattr(core_sketch, "defined", lambda d, s: (False, {"ids": [1], "points": 0}))
    monkeypatch.setattr(core_sketch, "apply_sizes", lambda d, s: [("Drawn1", math.pi / 6, True), ("Drawn2", 0.02, False)])

    core_sketch.define_before_closing(doc, sk)
    assert core_sketch._last_define["doc"] == "SlotPart.SLDPRT"
    assert "Drawn1 = 30.0 deg" in core_sketch._last_define["text"]
    assert "Drawn2 = 20.0 mm" in core_sketch._last_define["text"]
