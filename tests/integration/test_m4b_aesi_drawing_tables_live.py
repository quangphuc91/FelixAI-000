"""Live SOLIDWORKS 2022 integration tests for M4B: AESI Rev Table, Cut List, Hole Table, Stamp & Note.

Run from an interactive Windows desktop terminal (WinSta0\\Default) with SOLIDWORKS open:
    .\\files\\.venv\\Scripts\\pytest.exe tests\\integration\\test_m4b_aesi_drawing_tables_live.py -m solidworks -v

Strictly read-only with respect to C:\\AESI (all temporary files saved under pytest tmp_path).
"""

import os
from pathlib import Path

import pytest

import solidworks_mcp.tools  # noqa: F401
from solidworks_mcp.core import connection as conn_mod
from solidworks_mcp.core import runner, sw


pytestmark = pytest.mark.solidworks


def _run_ok(tool_name: str, args: dict):
    res = runner.run(tool_name, args)
    assert res.success, f"{tool_name}({args}) failed [{res.code.name}]: {res.message}"
    return res


@pytest.fixture(scope="module")
def live_sw():
    if not conn_mod.connection.alive() and not conn_mod.connection._attach(start=False):
        pytest.skip("SOLIDWORKS is not reachable in this desktop session's COM ROT")
    return conn_mod.connection.app


@pytest.fixture
def close_created_docs(live_sw):
    created = []
    yield created
    for name in reversed(created):
        try:
            sw.documents.sw_close(live_sw, name)
        except Exception:
            pass


def test_live_m4b_rev_table_hole_table_stamp_and_note(live_sw, close_created_docs, tmp_path: Path):
    """Verify add_revision_table, add_hole_table, add_drawing_stamp, and add_drawing_note on AESI B drawing."""
    if not os.path.isdir(r"C:\AESI\Administration\Templates"):
        pytest.skip("C:\\AESI PDM vault not present on this workstation")

    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 4, "y2": 3, "unit": "inch"})
    _run_ok("extrude_sketch", {"depth": 0.5, "unit": "inch"})
    _run_ok("hole_wizard", {"hole_type": "simple", "size": "1/4", "x": 1.0, "y": 1.5, "z": 0.5, "unit": "inch"})
    _run_ok("hole_wizard", {"hole_type": "simple", "size": "1/4", "x": 3.0, "y": 1.5, "z": 0.5, "unit": "inch"})

    part_file = tmp_path / "felixai_m4b_plate.SLDPRT"
    _run_ok("save_document", {"filepath": str(part_file)})
    close_created_docs.append(str(part_file))

    dwg = _run_ok("create_drawing", {"model_path": str(part_file)})
    if dwg.data.get("drawing"):
        close_created_docs.append(dwg.data["drawing"])

    rev = _run_ok("add_revision_table", {"revision": "A", "description": "INITIAL RELEASE"})
    # AESI Drawing - B.drwdot already includes an AESI revision table, so updating it in-place is expected
    assert rev.data.get("revision_added") == "A"
    if rev.data.get("created"):
        assert "aesi rev table" in rev.data.get("template", "").lower()

    views = _run_ok("list_drawing_views", {}).data["views"]
    # Find the view showing the 2 circular holes
    hole_view = None
    for v in views:
        detail = _run_ok("list_drawing_views", {"view": v["name"]}).data
        if any(e["kind"] == "circle" for e in detail["edges"]):
            hole_view = v["name"]
            break
    assert hole_view is not None, "Expected at least one drawing view showing circular holes"

    ht = _run_ok("add_hole_table", {"view": hole_view, "x_sheet": 14.5, "y_sheet": 6.0, "unit": "inch"})
    assert ht.data["entries"] >= 1
    assert "hole table" in ht.data.get("template", "").lower()

    stamp = _run_ok("add_drawing_stamp", {"name": "CONFIDENTIAL", "x_sheet": 8.5, "y_sheet": 9.8, "unit": "inch"})
    assert stamp.data["stamp"] == "CONFIDENTIAL"

    note = _run_ok("add_drawing_note", {
        "text": "NOTES:\n1. BREAK ALL SHARP EDGES .015 MAX\n2. ALL DIMENSIONS IN INCHES",
        "x_sheet": 1.0, "y_sheet": 9.5, "height": 0.125, "unit": "inch",
    })
    assert "BREAK ALL SHARP EDGES" in note.data["text"]


def test_live_m4b_weldment_cut_list_table(live_sw, close_created_docs, tmp_path: Path):
    """Verify add_weldment_cut_list uses AESI Weldment Cut List.sldwldtbt on an INCH tube frame drawing."""
    if not os.path.isdir(r"C:\AESI\Weldment Profiles\INCH\A500 ST TUBE"):
        pytest.skip("C:\\AESI\\Weldment Profiles\\INCH\\A500 ST TUBE not present on this workstation")

    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Top"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 12, "y2": 8, "unit": "inch"})
    _run_ok("close_sketch", {})
    _run_ok("structural_member", {
        "sketch": "Sketch1", "standard": "INCH", "type": "A500 ST TUBE", "size": "1.5x1.5x0.125", "corner": "miter",
    })

    part_file = tmp_path / "felixai_m4b_frame.SLDPRT"
    _run_ok("save_document", {"filepath": str(part_file)})
    close_created_docs.append(str(part_file))

    dwg = _run_ok("create_drawing", {"model_path": str(part_file)})
    if dwg.data.get("drawing"):
        close_created_docs.append(dwg.data["drawing"])

    cl = _run_ok("add_weldment_cut_list", {})
    assert cl.data["items"] >= 1
    assert "aesi weldment cut list" in cl.data.get("template", "").lower()
