"""Live SOLIDWORKS integration tests for verifying M3 fixes on a real desktop session.

Run from an interactive Windows desktop terminal (WinSta0\\Default) with SOLIDWORKS open:
    .\\files\\.venv\\Scripts\\pytest.exe tests\\integration -m solidworks -v

These tests NEVER modify or close documents that were already open before the test started.
"""

from pathlib import Path

import pytest

import solidworks_mcp.tools  # noqa: F401
from solidworks_mcp.core import connection as conn_mod
from solidworks_mcp.core import runner, sw
from solidworks_mcp.core.results import Err


pytestmark = pytest.mark.solidworks


def _run_ok(tool_name: str, args: dict):
    res = runner.run(tool_name, args)
    assert res.success, f"{tool_name}({args}) failed [{res.code.name}]: {res.message}"
    return res


@pytest.fixture(scope="module")
def live_sw():
    """Attach to a running SOLIDWORKS instance (never launches a new one)."""
    if not conn_mod.connection.alive() and not conn_mod.connection._attach(start=False):
        pytest.skip("SOLIDWORKS is not reachable in this desktop session's COM ROT")
    return conn_mod.connection.app


@pytest.fixture
def close_created_docs(live_sw):
    """Track and cleanly close only documents created during each test."""
    created = []
    yield created
    for name in reversed(created):
        try:
            sw.documents.sw_close(live_sw, name)
        except Exception:
            pass


def test_live_m3_batch_drawing_dimensions_and_arrange(live_sw, close_created_docs, tmp_path: Path):
    """Verify M3.2a/b: batched add_drawing_dimension(more=...) with single sw_finish and full_name identity."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 50, "y2": 30, "unit": "mm"})
    _run_ok("extrude_sketch", {"depth": 15, "unit": "mm"})

    part_file = tmp_path / "felixai_m3_dim_part.SLDPRT"
    _run_ok("save_document", {"filepath": str(part_file)})
    close_created_docs.append(str(part_file))

    dwg = _run_ok(
        "create_drawing",
        {"projection": "third", "sheet_size": "A3", "model_path": str(part_file)},
    )
    if dwg.data.get("drawing"):
        close_created_docs.append(dwg.data["drawing"])

    views = _run_ok("list_drawing_views", {}).data["views"]
    view_name = views[0]["name"]
    detail = _run_ok("list_drawing_views", {"view": view_name}).data
    lines = [e for e in detail["edges"] if e["kind"] == "line"]
    # Pick one horizontal-ish and one vertical-ish line so both single-edge dimensions succeed
    horiz = next(e for e in lines if abs(e["start"][0] - e["end"][0]) > abs(e["start"][1] - e["end"][1]))
    vert = next(e for e in lines if abs(e["start"][1] - e["end"][1]) > abs(e["start"][0] - e["end"][0]))

    added = _run_ok(
        "add_drawing_dimension",
        {"view": view_name, "first": horiz["id"], "more": [{"first": vert["id"]}]},
    )
    dims = added.data["dimensions"]
    assert len(dims) == 2
    assert all(d.get("full_name") for d in dims)

    arranged = _run_ok("arrange_dimensions", {"view": view_name})
    assert arranged.data["dimensions"] >= 2


def test_live_m3_multi_sheet_bom_isolation(live_sw, close_created_docs, tmp_path: Path):
    """Verify M3.2a: BOM lookup is scoped to active sheet (Sheet 2 can have its own BOM + add_bom_column)."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 25, "y2": 25, "unit": "mm"})
    _run_ok("extrude_sketch", {"depth": 10, "unit": "mm"})
    _run_ok("set_custom_properties", {"properties": {"PartCode": "FX-M3"}})

    part_file = tmp_path / "felixai_m3_bom_part.SLDPRT"
    _run_ok("save_document", {"filepath": str(part_file)})
    close_created_docs.append(str(part_file))

    asm = _run_ok("create_new_assembly", {})
    close_created_docs.append(asm.data["name"])
    _run_ok("add_component", {"filepath": str(part_file), "x": 0, "y": 0, "z": 0, "unit": "mm"})

    asm_file = tmp_path / "felixai_m3_bom_asm.SLDASM"
    _run_ok("save_document", {"filepath": str(asm_file)})
    close_created_docs.append(str(asm_file))

    dwg = _run_ok(
        "create_drawing",
        {"projection": "third", "sheet_size": "A3", "model_path": str(asm_file)},
    )
    if dwg.data.get("drawing"):
        close_created_docs.append(dwg.data["drawing"])

    sheet1 = _run_ok("list_drawing_views", {}).data["active_sheet"]
    # Copy Sheet1 -> Sheet2 BEFORE inserting BOM on Sheet1 so both sheets have assembly views
    _run_ok("add_sheet", {"name": "Sheet2", "copy_from": {"sheet": sheet1}, "activate": False})

    bom1 = _run_ok("add_bom_table", {"bom_type": "top_level"})
    assert bom1.data["items"] >= 1

    # Switch to Sheet2: adding a second BOM and adding a custom column must succeed cleanly
    _run_ok("activate_sheet", {"name": "Sheet2"})
    bom2 = _run_ok("add_bom_table", {"bom_type": "parts_only"})
    assert bom2.data["items"] >= 1

    col = _run_ok("add_bom_column", {"property": "PartCode", "title": "CODE"})
    assert any("FX-M3" in r for r in col.data["rows"])


def test_live_m3_select_edges_zero_tolerance(live_sw, close_created_docs):
    """Verify M3.3: tolerance=0 is honored instead of falling back to 0.5 mm."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 40, "y2": 30, "unit": "mm"})
    _run_ok("extrude_sketch", {"depth": 20, "unit": "mm"})

    # 0.2 mm away from edge (0, 15, 20): passes at default 0.5 mm, MUST fail at tolerance=0
    miss = runner.run(
        "select_edges",
        {"points": [{"x": 0.2, "y": 15.0, "z": 20.0}], "tolerance": 0, "unit": "mm"},
    )
    assert not miss.success and miss.code == Err.SELECTION

    hit = _run_ok(
        "select_edges",
        {"points": [{"x": 0.2, "y": 15.0, "z": 20.0}], "tolerance": 0.5, "unit": "mm"},
    )
    assert hit.data["selected"] == 1


def test_live_m3_linear_pattern_out_of_body_rejected(live_sw, close_created_docs):
    """Verify M3.3: linear_pattern with all new instances outside body is cleanly rejected & deleted."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 40, "y2": 30, "unit": "mm"})
    _run_ok("extrude_sketch", {"depth": 10, "unit": "mm"})

    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_circle", {"x": 10, "y": 15, "radius": 3, "unit": "mm"})
    cut = _run_ok("cut_extrude", {"end_condition": "through_all_both"})
    cut_name = cut.data["feature_name"]

    bad_pat = runner.run(
        "linear_pattern",
        {"features": [cut_name], "direction": "+x", "count": 2, "spacing": 200, "unit": "mm"},
    )
    assert not bad_pat.success and bad_pat.code == Err.FEATURE

    feats = _run_ok("list_features", {}).data["features"]
    assert not any("LPattern" in f.get("name", "") for f in feats)
