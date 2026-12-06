"""Live SOLIDWORKS 2022 integration tests for M4C: 3D Sketch + AESI Weldment, Multi-Body Booleans, 2D Sketch ops.

Run from an interactive Windows desktop terminal (WinSta0\\Default) with SOLIDWORKS open:
    .\\files\\.venv\\Scripts\\pytest.exe tests\\integration\\test_m4c_cad_advanced_live.py -m solidworks -v

Strictly read-only with respect to C:\\AESI; all test parts are closed unsaved.
"""

import os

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


def test_live_m4c_3d_sketch_and_aesi_weldment_frame(live_sw, close_created_docs):
    """Verify create_3d_sketch + draw_3d_polyline + close_sketch + structural_member on C:\\AESI INCH tube."""
    if not os.path.isdir(r"C:\AESI\Weldment Profiles\INCH\A500 ST TUBE"):
        pytest.skip("C:\\AESI\\Weldment Profiles\\INCH\\A500 ST TUBE not present on this workstation")

    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])

    s3d = _run_ok("create_3d_sketch", {})
    sketch_name = s3d.data["sketch"]
    assert s3d.data["is_3d"] is True

    # 3D U-portal frame (10 in tall, 12 in wide, plus 8 in leg along +Z)
    poly = _run_ok(
        "draw_3d_polyline",
        {
            "points": [
                {"x": 0, "y": 0, "z": 0},
                {"x": 0, "y": 10, "z": 0},
                {"x": 12, "y": 10, "z": 0},
                {"x": 12, "y": 10, "z": 8},
            ],
            "closed": False,
            "unit": "inch",
        },
    )
    assert poly.data["segments"] == 3

    closed = _run_ok("close_sketch", {})
    assert closed.data["is_3d"] is True

    frame = _run_ok(
        "structural_member",
        {
            "sketch": sketch_name,
            "standard": "INCH",
            "type": "A500 ST TUBE",
            "size": "1.5x1.5x0.125",
            "corner": "miter",
        },
    )
    assert frame.data["members"] == 3


def test_live_m4c_multibody_combine_and_delete_keep(live_sw, close_created_docs):
    """Verify combine_bodies (subtract) and delete_keep_bodies (keep=True) on multi-body part."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])

    # Body 1: 4 x 4 x 1 in base block
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 4, "y2": 4, "unit": "inch"})
    b1 = _run_ok("extrude_sketch", {"depth": 1, "unit": "inch"})
    b1_name = b1.data["feature_name"]

    # Body 2: overlapping 2 x 2 x 1 in tool block (merge=False!)
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 1, "y1": 1, "x2": 3, "y2": 3, "unit": "inch"})
    b2 = _run_ok("extrude_sketch", {"depth": 1, "merge": False, "unit": "inch"})
    b2_name = b2.data["feature_name"]
    assert b2.data["solid_bodies"] == 2

    sub = _run_ok(
        "combine_bodies",
        {"operation": "subtract", "main_body": b1_name, "tool_bodies": [b2_name]},
    )
    assert sub.data["solid_bodies"] == 1
    assert sub.data["volume_change_mm3"] < 0
    remaining_name = sub.data["body_names"][0]

    # Add a third detached body (merge=False), then keep only the first combined body
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 6, "y1": 0, "x2": 7, "y2": 1, "unit": "inch"})
    b3 = _run_ok("extrude_sketch", {"depth": 1, "merge": False, "unit": "inch"})
    assert b3.data["solid_bodies"] == 2

    kept = _run_ok("delete_keep_bodies", {"bodies": [remaining_name], "keep": True})
    assert kept.data["solid_bodies"] == 1


def test_live_m4c_2d_sketch_convert_offset_and_mirror(live_sw, close_created_docs):
    """Verify convert_entities, offset_sketch_entities, and mirror_sketch_entities in active 2D sketches."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])

    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 4, "y2": 3, "unit": "inch"})
    _run_ok("extrude_sketch", {"depth": 0.5, "unit": "inch"})

    # Sketch on top face: convert outer face loop, then offset inward 0.25 in
    _run_ok("create_sketch_on_face", {"x": 2.0, "y": 1.5, "z": 0.5, "unit": "inch"})
    conv = _run_ok("convert_entities", {"normal": "+z"})
    assert conv.data["created"] >= 4

    off = _run_ok("offset_sketch_entities", {"offset": -0.25, "unit": "inch"})
    assert off.data["created"] >= 4
    _run_ok("close_sketch", {})

    # Mirror sketch entities about a vertical centerline on Top plane
    _run_ok("create_sketch", {"plane": "Top"})
    _run_ok("draw_centerline", {"x1": 0, "y1": 0, "x2": 0, "y2": 4, "unit": "inch"})
    _run_ok("draw_line", {"x1": 1, "y1": 1, "x2": 2, "y2": 3, "unit": "inch"})
    ents = _run_ok("list_sketch_entities", {}).data["entities"]
    cl_id = next(e["id"] for e in ents if e.get("construction"))
    ln_id = next(e["id"] for e in ents if not e.get("construction"))

    mir = _run_ok("mirror_sketch_entities", {"entities": [ln_id], "about": cl_id})
    assert mir.data["created"] >= 1
    _run_ok("close_sketch", {})
