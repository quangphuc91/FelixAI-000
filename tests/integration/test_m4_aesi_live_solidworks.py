"""Live SOLIDWORKS integration tests for M4: AESI PDM (C:\\AESI) & US/ANSI Inch standards.

Run from an interactive Windows desktop terminal (WinSta0\\Default) with SOLIDWORKS open:
    .\\files\\.venv\\Scripts\\pytest.exe tests\\integration\\test_m4_aesi_live_solidworks.py -m solidworks -v

These tests NEVER modify or close documents that were already open before the test started,
and NEVER write into C:\\AESI (all temporary files are saved under pytest's tmp_path).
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


def test_live_m4_aesi_part_template_and_material(live_sw, close_created_docs):
    """Verify M4.1/M4.2: create_new_part loads AESI Part.prtdot (IPS) and set_material applies from AESI MATERIALS."""
    if not os.path.isdir(r"C:\AESI\Administration\Templates\AESI Templates"):
        pytest.skip("C:\\AESI PDM vault templates not present on this workstation")

    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    tpl = part.data["template"]
    assert "aesi" in tpl["file"].lower() and tpl["file"].lower().endswith(".prtdot")
    assert tpl["unit_system"] == "IPS"

    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 4, "y2": 3, "unit": "inch"})
    _run_ok("extrude_sketch", {"depth": 0.5, "unit": "inch"})

    listed = _run_ok("list_materials", {"search": "PLA"})
    aesi_mats = [m for m in listed.data["materials"] if m["database"] == "AESI MATERIALS"]
    assert aesi_mats, f"Expected AESI MATERIALS entries, got: {listed.data['materials'][:5]}"

    applied = _run_ok("set_material", {"name": aesi_mats[0]["name"]})
    assert applied.data["database"] == "AESI MATERIALS"
    assert applied.data["mass_g"] > 0


def test_live_m4_ansi_inch_holes(live_sw, close_created_docs):
    """Verify M4.4: ANSI Inch tapped (1/4-20), counterbore (#10), and simple drill (1/4) holes in inches."""
    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])

    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 4, "y2": 3, "unit": "inch"})
    _run_ok("extrude_sketch", {"depth": 0.5, "unit": "inch"})
    vol_before = _run_ok("measure_part", {"unit": "inch"}).data["volume"]

    tap = _run_ok(
        "hole_wizard",
        {"hole_type": "tapped", "size": "1/4-20", "x": 1.0, "y": 1.5, "z": 0.5, "unit": "inch"},
    )
    assert tap.data["standard"] == "ansi_inch"
    assert tap.data["size"] == "1/4-20"

    cb = _run_ok(
        "hole_wizard",
        {"hole_type": "counterbore", "size": "#10", "x": 2.0, "y": 1.5, "z": 0.5, "unit": "inch"},
    )
    assert cb.data["standard"] == "ansi_inch"
    assert cb.data["size"] == "#10"

    drill = _run_ok(
        "hole_wizard",
        {"hole_type": "simple", "size": "1/4", "x": 3.0, "y": 1.5, "z": 0.5, "unit": "inch"},
    )
    assert drill.data["standard"] == "ansi_inch"
    assert drill.data["size"] == "1/4"

    vol_after = _run_ok("measure_part", {"unit": "inch"}).data["volume"]
    assert vol_after < vol_before


def test_live_m4_aesi_drawing_b_additional_sheet_and_bom(live_sw, close_created_docs, tmp_path: Path):
    """Verify M4.3: default create_drawing uses AESI Drawing - B.drwdot (third-angle), additional sheet format, and AESI BOM."""
    if not os.path.isdir(r"C:\AESI\Administration\Templates\AESI Templates"):
        pytest.skip("C:\\AESI PDM vault templates not present on this workstation")

    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Front"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 2, "y2": 1.5, "unit": "inch"})
    _run_ok("extrude_sketch", {"depth": 0.5, "unit": "inch"})

    part_file = tmp_path / "felixai_m4_aesi_part.SLDPRT"
    _run_ok("save_document", {"filepath": str(part_file)})
    close_created_docs.append(str(part_file))

    asm = _run_ok("create_new_assembly", {})
    close_created_docs.append(asm.data["name"])
    assert "aesi" in asm.data["template"]["file"].lower()
    _run_ok("add_component", {"filepath": str(part_file), "x": 0, "y": 0, "z": 0, "unit": "inch"})

    asm_file = tmp_path / "felixai_m4_aesi_asm.SLDASM"
    _run_ok("save_document", {"filepath": str(asm_file)})
    close_created_docs.append(str(asm_file))

    # Omit projection & sheet_size -> must default to ANSI B + third angle + AESI Drawing - B.drwdot
    dwg = _run_ok("create_drawing", {"model_path": str(asm_file)})
    if dwg.data.get("drawing"):
        close_created_docs.append(dwg.data["drawing"])
    assert dwg.data["sheet_size"] == "B"
    assert dwg.data["projection"] == "third"
    assert "aesi drawing - b" in dwg.data["template"]["file"].lower()

    sheet1 = _run_ok("list_drawing_views", {}).data["active_sheet"]
    added_sheet = _run_ok("add_sheet", {"name": "Sheet2"})
    assert "aesi additional sheets - b" in added_sheet.data.get("sheet_format", "").lower()

    _run_ok("activate_sheet", {"name": sheet1})
    bom = _run_ok("add_bom_table", {"bom_type": "top_level"})
    assert bom.data["items"] >= 1
    assert "aesi drawing bom" in bom.data.get("template", "").lower()


def test_live_m4_aesi_inch_weldment_profile(live_sw, close_created_docs):
    """Verify M4.2: structural_member builds from 3-level C:\\AESI\\Weldment Profiles\\INCH\\A500 ST TUBE."""
    if not os.path.isdir(r"C:\AESI\Weldment Profiles\INCH\A500 ST TUBE"):
        pytest.skip("C:\\AESI\\Weldment Profiles\\INCH\\A500 ST TUBE not present on this workstation")

    part = _run_ok("create_new_part", {})
    close_created_docs.append(part.data["name"])
    _run_ok("create_sketch", {"plane": "Top"})
    _run_ok("draw_rectangle", {"x1": 0, "y1": 0, "x2": 12, "y2": 8, "unit": "inch"})
    _run_ok("close_sketch", {})

    res = _run_ok(
        "structural_member",
        {
            "sketch": "Sketch1",
            "standard": "INCH",
            "type": "A500 ST TUBE",
            "size": "1.5x1.5x0.125",
            "corner": "miter",
        },
    )
    assert res.data["members"] == 4
    assert res.data["standard"] == "INCH"
    assert res.data["type"] == "A500 ST TUBE"
