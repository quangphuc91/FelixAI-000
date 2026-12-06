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


@pytest.mark.xfail(strict=True, reason="M2 P0 bug: core/assembly.py mate_rows skips mates nested inside FtrFolder and lists folders as mates")
def test_assembly_mate_rows_recurses_into_mate_folders():
    nested_mate = FakeFeature("Coincident1", "MateCoincident", error_code=0)
    folder = FakeFeature("BracketMates", "FtrFolder", subfeatures=[nested_mate])
    mate_group = FakeFeature("Mates", "MateGroup", subfeatures=[folder])
    asm = FakeDoc(title="Asm1.SLDASM", doc_type=2, features=[mate_group])

    rows = core_asm.mate_rows(asm)
    names = [r["name"] for r in rows]
    assert "Coincident1" in names
    assert "BracketMates" not in names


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


@pytest.mark.xfail(strict=True, reason="M2 P1 bug: add_sketch_relation(['origin', 'origin']) raises unhandled StopIteration instead of ToolError")
def test_add_sketch_relation_double_origin_raises_tool_error():
    fake_sketch = SimpleNamespace(Name="Sketch1", GetSketchSegments=lambda: [])
    doc = FakeDoc(title="Part1", doc_type=1, active_sketch=fake_sketch)
    ctx = SimpleNamespace(doc=doc, app=FakeApp(active_doc=doc))

    with pytest.raises(ToolError) as exc:
        sketch_define.add_sketch_relation(ctx, "coincident", ["origin", "origin"])
    assert exc.value.code == Err.INPUT


@pytest.mark.xfail(strict=True, reason="M2 P1 bug: core/sketch.py _last_define is never cleared and is not scoped by document")
def test_sketch_require_defined_does_not_leak_last_define_across_documents():
    def _defined_sketch_doc(title: str):
        sk = SimpleNamespace(Name="Sketch1", GetConstrainedStatus=lambda: 3)
        feat = FakeFeature("Sketch1", "ProfileFeature", specific=sk)
        return FakeDoc(title=title, doc_type=1, features=[feat])

    doc_a = _defined_sketch_doc("PartA.SLDPRT")
    doc_b = _defined_sketch_doc("PartB.SLDPRT")
    core_sketch._last_define.update(sketch="Sketch1", text="its drawn sizes became Drawn1 = 10 mm")

    note_a = core_sketch.require_defined(doc_a, "Sketch1")
    assert "Drawn1" in note_a
    # Reading on a completely different document (or second call) must NOT leak PartA's note!
    assert core_sketch.require_defined(doc_b, "Sketch1") == ""


@pytest.mark.xfail(strict=True, reason="M2 P1 bug: extrude_sketch/cut_extrude schema default 'blind' overrides legacy through_all=True")
def test_cut_extrude_explicit_default_blind_does_not_override_through_all():
    # If an MCP client materializes schema default end_condition='blind' alongside through_all=True,
    # legacy callers expect through_all not to fail asking for depth.
    assert "default" not in features_tool.cut_extrude.__wrapped__.__dict__ if hasattr(features_tool.cut_extrude, "__wrapped__") else True
    from solidworks_mcp.core import registry

    prop = registry.TOOLS["cut_extrude"].schema["properties"]["end_condition"]
    assert "default" not in prop
