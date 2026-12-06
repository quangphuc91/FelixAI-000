"""Unit tests for M4.2: AESI Materials (.sldmat) and 3-level AESI Weldment Profiles."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import library, settings
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import materials, weldments


def test_materials_prioritizes_aesi_sldmat_utf16_before_builtin(monkeypatch, tmp_path: Path):
    vault = tmp_path / "AESI"
    mat_dir = vault / "Administration" / "Templates" / "Material Library"
    mat_dir.mkdir(parents=True)
    aesi_mat = mat_dir / "AESI MATERIALS.sldmat"
    xml_text = (
        '<?xml version="1.0" encoding="UTF-16"?>'
        '<mstns:materials>'
        '<classification name="AESI Steels &amp; Alloys">'
        '<material name="A36 Steel - AESI"><physicalproperties><DENS value="7850"/></physicalproperties></material>'
        '</classification>'
        '</mstns:materials>'
    )
    aesi_mat.write_bytes(xml_text.encode("utf-16"))

    builtin_dir = tmp_path / "SW" / "lang" / "english" / "sldmaterials"
    builtin_dir.mkdir(parents=True)
    builtin_mat = builtin_dir / "solidworks materials.sldmat"
    builtin_mat.write_text(
        '<mstns:materials><classification name="Steel">'
        '<material name="A36 Steel - AESI"><DENS value="7800"/></material>'
        '<material name="AISI 304"><DENS value="8000"/></material>'
        '</classification></mstns:materials>',
        encoding="utf-8",
    )

    settings.set_override(standards_root=str(vault))
    monkeypatch.setattr(materials.connection, "alive", lambda: False)
    monkeypatch.setattr(materials.install, "find_exe", lambda p: str(tmp_path / "SW" / "SLDWORKS.exe"))
    materials._cache = None

    rows = materials._load("auto")
    assert rows[0]["database"] == "AESI MATERIALS"
    assert rows[0]["category"] == "AESI Steels & Alloys"
    assert rows[0]["name"] == "A36 Steel - AESI"
    assert rows[0]["density_kg_m3"] == 7850.0
    assert rows[0]["database_path"] == str(aesi_mat)


def test_weldments_resolves_3_level_aesi_and_2_level_builtin_profiles(monkeypatch, tmp_path: Path):
    vault = tmp_path / "AESI"
    tube_dir = vault / "Weldment Profiles" / "INCH" / "A500 ST TUBE"
    tube_dir.mkdir(parents=True)
    tube_file = tube_dir / "1.5x1.5x0.125.SLDLFP"
    tube_file.write_text("stub", encoding="utf-8")

    builtin = tmp_path / "BuiltinProfiles"
    iso_dir = builtin / "iso"
    iso_dir.mkdir(parents=True)
    sq_file = iso_dir / "square tube.sldlfp"
    sq_file.write_text("stub", encoding="utf-8")

    settings.set_override(standards_root=str(vault))
    monkeypatch.setattr(library, "find_library", lambda app, *sub: str(builtin))
    monkeypatch.setattr(weldments.sw.weldments, "sw_profile_sizes", lambda app, p: ["20 x 20 x 2", "40 x 40 x 3"])

    # 3-level AESI INCH profile (with flexible whitespace in size)
    std, kind, chosen, path, cfg = weldments._resolve_profile(None, "inch", "a500 st tube", "1.5 x 1.5 x 0.125")
    assert (std, kind, chosen, cfg) == ("INCH", "A500 ST TUBE", "1.5x1.5x0.125", "")
    assert path == str(tube_file)

    # 2-level SOLIDWORKS built-in configured profile still works seamlessly
    std2, kind2, chosen2, path2, cfg2 = weldments._resolve_profile(None, "iso", "square tube", "20x20x2")
    assert (std2, kind2, chosen2, cfg2) == ("iso", "square tube", "20 x 20 x 2", "20 x 20 x 2")
    assert path2 == str(sq_file)

    # Unknown type lists AESI INCH types cleanly
    with pytest.raises(ToolError) as exc:
        weldments._resolve_profile(None, "INCH", "no such type", "1.5")
    assert exc.value.code == Err.INPUT
    assert "A500 ST TUBE" in exc.value.message
