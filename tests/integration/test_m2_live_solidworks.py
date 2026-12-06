"""Live SOLIDWORKS integration tests for verifying M2 fixes on a real desktop session.

Run from an interactive Windows desktop terminal (WinSta0\\Default) with SOLIDWORKS open:
    .\\files\\.venv\\Scripts\\pytest.exe tests\\integration -m solidworks -v

These tests NEVER modify or close documents that were already open before the test started.
"""

import math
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


def test_live_m2_save_as_and_step_export(live_sw, close_created_docs, tmp_path: Path):
    """Verify P0 sw_save_as (Extension.SaveAs silent) and P2 export_step mtime check."""
    part = _run_ok("create_new_part", {})
    part_title = part.data["name"]
    close_created_docs.append(part_title)

    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 30, "y2": 20, "unit": "mm"})
    _run_ok("extrude_sketch", {"depth": 10, "unit": "mm"})

    part_file = tmp_path / "felixai_m2_box.SLDPRT"
    saved = _run_ok("save_document", {"filepath": str(part_file)})
    assert saved.data["method"] == "Extension.SaveAs"
    assert part_file.is_file() and part_file.stat().st_size > 0
    close_created_docs.append(str(part_file))

    step_file = tmp_path / "felixai_m2_box.step"
    exp1 = _run_ok("export_step", {"filepath": str(step_file), "protocol": "AP214"})
    assert exp1.data["solid_bodies"] == 1
    assert exp1.data["protocol"] == "AP214"

    # Re-export over existing file verifies stamp_before mtime validation passes on fresh write
    exp2 = _run_ok("export_step", {"filepath": str(step_file), "protocol": "AP214"})
    assert exp2.data["solid_bodies"] == 1


def test_live_m2_angled_slot_drawn_dimension_in_degrees(live_sw, close_created_docs):
    """Verify P1 draw_slot angled DrawnN dimension reports degrees (not rad*1000 mm)."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])

    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_slot", {"x": 0, "y": 0, "centre_distance": 30, "width": 10, "angle": 30, "unit": "mm"})
    closed = _run_ok("close_sketch", {})

    dims = closed.data.get("size_dimensions", [])
    angle_dims = [d for d in dims if d.get("unit") == "deg"]
    assert angle_dims, f"Expected angular DrawnN dimension in deg, got: {dims}"
    assert angle_dims[0]["value"] == pytest.approx(30.0, abs=0.2)


def test_live_m2_materials_lookup(live_sw):
    """Verify P1 materials cache & XML entity unescaping against live SOLIDWORKS databases."""
    res = _run_ok("list_materials", {"search": "304"})
    mats = res.data.get("materials", [])
    assert len(mats) > 0
    assert all("&amp;" not in m.get("name", "") and "&amp;" not in m.get("category", "") for m in mats)


def test_live_m2_drawing_bottom_right_main_view_and_move(live_sw, close_created_docs, tmp_path: Path):
    """Verify P1 _corner_holds_a_view (3rd angle + end_view='left') and move_drawing_view refresh."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 60, "y2": 40, "unit": "mm"})
    _run_ok("extrude_sketch", {"depth": 20, "unit": "mm"})

    part_file = tmp_path / "felixai_m2_dwg_part.SLDPRT"
    _run_ok("save_document", {"filepath": str(part_file)})
    close_created_docs.append(str(part_file))

    dwg = _run_ok(
        "create_drawing",
        {"projection": "third", "end_view": "left", "sheet_size": "A3", "model_path": str(part_file)},
    )
    dwg_title = dwg.data.get("drawing")
    if dwg_title:
        close_created_docs.append(dwg_title)

    tb = _run_ok("set_title_block", {"title": "FelixAI M2 Verify"})
    assert not tb.data.get("overlaps"), f"Title block overlapped a view: {tb.data.get('overlaps')}"

    views = _run_ok("list_drawing_views", {}).data.get("views", [])
    assert len(views) >= 3
    first_view = views[0]["name"]
    x0, y0, x1, y1 = views[0]["on_sheet_mm"]
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    _run_ok("move_drawing_view", {"view": first_view, "x_sheet": cx + 5.0, "y_sheet": cy, "unit": "mm"})
