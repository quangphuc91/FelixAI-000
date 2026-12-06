"""Unit tests for M4.1: core/standards.py (AESI PDM C:\\AESI + SOLIDWORKS File Locations)."""

from __future__ import annotations

from pathlib import Path

from solidworks_mcp.core import api, document, settings, standards


def _build_fake_pdm_vault(root: Path, pdm_layout: bool = True) -> Path:
    base = root / "Administration" / "Templates" if pdm_layout else root / "Templates"
    for rel in (
        "AESI Templates/AESI Part.prtdot",
        "AESI Templates/AESI Profile Part.prtdot",
        "AESI Templates/AESI Assembly.asmdot",
        "AESI Templates/AESI Drawing - B.drwdot",
        "AESI Templates/AESI Drawing - E.drwdot",
        "Sheet Templates/AESI DRAWING - B.slddrt",
        "Sheet Templates/AESI ADDITIONAL SHEETS - B.slddrt",
        "Sheet Templates/AESI DRAWING - E.slddrt",
        "Sheet Templates/AESI ADDITIONAL SHEETS - E.slddrt",
        "BOM/AESI Drawing BOM.sldbomtbt",
        "Revision Table/AESI Rev Table.sldrevtbt",
        "Weldment Cut List/AESI Weldment Cut List.sldwldtbt",
        "Hole Table/hole table--sizes combined--letters.sldholtbt",
        "Material Library/AESI MATERIALS.sldmat",
        "Drawing Stamps/CONFIDENTIAL.SLDBLK",
        "Drawing Stamps/CUSTOMER APPROVAL.SLDBLK",
    ):
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("stub", encoding="utf-8")
    (root / "Weldment Profiles" / "INCH" / "8020 15 SERIES").mkdir(parents=True, exist_ok=True)
    return root


def test_core_api_exports_standards_and_us_defaults():
    assert api.standards is standards
    assert settings.DEFAULTS["default_unit"] == "inch"
    assert settings.DEFAULTS["standard_profile"] == "aesi"
    assert settings.DEFAULTS["standards_root"] == r"C:\AESI"
    assert settings.DEFAULTS["default_projection"] == "third"
    assert settings.DEFAULTS["default_sheet_size"] == "B"
    assert settings.DEFAULTS["default_hole_standard"] == "ansi_inch"


def test_normalize_sheet_size_handles_ansi_aliases():
    assert standards.normalize_sheet_size("B") == "B"
    assert standards.normalize_sheet_size("ANSI-B") == "B"
    assert standards.normalize_sheet_size("ansi e") == "E"
    assert standards.normalize_sheet_size("ANSI_A") == "A"
    assert standards.normalize_sheet_size("a3") == "A3"


def test_standards_discovers_all_aesi_pdm_assets(tmp_path: Path):
    vault = _build_fake_pdm_vault(tmp_path / "AESI", pdm_layout=True)
    settings.set_override(standards_root=str(vault))

    assert Path(standards.find_template(None, "part")).name == "AESI Part.prtdot"
    assert Path(standards.find_template(None, "part", variant="profile")).name == "AESI Profile Part.prtdot"
    assert Path(standards.find_template(None, "assembly")).name == "AESI Assembly.asmdot"
    assert Path(standards.find_template(None, "drawing", sheet_size="B")).name == "AESI Drawing - B.drwdot"
    assert Path(standards.find_template(None, "drawing", sheet_size="ANSI-E")).name == "AESI Drawing - E.drwdot"
    # Non-existent size (e.g. C or A3) returns None rather than wrongly picking B or E
    assert standards.find_template(None, "drawing", sheet_size="C") is None
    assert standards.find_template(None, "drawing", sheet_size="A3") is None

    assert Path(standards.find_sheet_format(None, "B", additional=False)).name == "AESI DRAWING - B.slddrt"
    assert Path(standards.find_sheet_format(None, "B", additional=True)).name == "AESI ADDITIONAL SHEETS - B.slddrt"
    assert Path(standards.find_sheet_format(None, "ANSI-E", additional=True)).name == "AESI ADDITIONAL SHEETS - E.slddrt"

    assert Path(standards.find_table_template(None, "bom")).name == "AESI Drawing BOM.sldbomtbt"
    assert Path(standards.find_table_template(None, "revision")).name == "AESI Rev Table.sldrevtbt"
    assert Path(standards.find_table_template(None, "cut_list")).name == "AESI Weldment Cut List.sldwldtbt"
    assert Path(standards.find_table_template(None, "hole")).name == "hole table--sizes combined--letters.sldholtbt"
    assert Path(standards.find_stamp(None, "confidential")).name == "CONFIDENTIAL.SLDBLK"

    mats = standards.material_databases(None)
    assert len(mats) == 1 and Path(mats[0]).name == "AESI MATERIALS.sldmat"
    weld_roots = standards.weldment_profile_roots(None)
    assert weld_roots == [str(vault / "Weldment Profiles")]


def test_standards_prioritizes_vault_over_sw_file_locations_and_falls_back(tmp_path: Path):
    vault = _build_fake_pdm_vault(tmp_path / "AESI_Vault", pdm_layout=True)
    alt = tmp_path / "SW_Locations"
    (alt / "Templates").mkdir(parents=True)
    alt_part = alt / "Templates" / "Other Part.prtdot"
    alt_part.write_text("stub", encoding="utf-8")

    class FakeApp:
        def GetUserPreferenceStringValue(self, code):
            if code == standards.FILE_LOCATION_PREFS["templates"]:
                return str(alt / "Templates")
            return ""

    # When vault exists, vault wins over SOLIDWORKS File Locations
    settings.set_override(standards_root=str(vault))
    assert Path(standards.find_template(FakeApp(), "part")).name == "AESI Part.prtdot"

    # When vault is missing, falls back to SOLIDWORKS File Locations
    settings.set_override(standards_root=str(tmp_path / "MISSING_VAULT"))
    assert Path(standards.find_template(FakeApp(), "part")).name == "Other Part.prtdot"
    assert Path(document.template(FakeApp(), "part")).name == "Other Part.prtdot"
