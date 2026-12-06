"""Unit tests for extracted pure modules core/dxf.py and core/library.py."""

from __future__ import annotations

from pathlib import Path

from solidworks_mcp.core import api, dxf, library
from solidworks_mcp.tools import sheet_metal


def _sample_dxf(*, include_bend: bool = True, include_note: bool = True,
                include_layer_table: bool = True, insunits: int = 4,
                existing_bend_layer: bool = False) -> str:
    lines: list[str] = [
        "  0", "SECTION",
        "  2", "HEADER",
        "  9", "$INSUNITS",
        " 70", str(insunits),
        "  9", "$HANDSEED",
        "  5", "1A0",
        "  0", "ENDSEC",
    ]
    if include_layer_table:
        lines += [
            "  0", "SECTION",
            "  2", "TABLES",
            "  0", "TABLE",
            "  2", "LAYER",
            "  5", "2",
            " 70", "2" if existing_bend_layer else "1",
            "  0", "LAYER",
            "  5", "10",
            "  2", "0",
            "390", "F",
        ]
        if existing_bend_layer:
            lines += ["  0", "LAYER", "  5", "11", "  2", "BEND"]
        lines += [
            "  0", "ENDTAB",
            "  0", "ENDSEC",
        ]
    lines += [
        "  0", "SECTION",
        "  2", "ENTITIES",
        # Cut outline line (present in both exports)
        "  0", "LINE",
        "  8", "0",
        " 10", "0.0",
        " 20", "0.0",
        " 11", "100.0",
        " 21", "0.0",
    ]
    if include_bend:
        lines += [
            "  0", "LINE",
            "  8", "0",
            " 10", "50.0",
            " 20", "0.0",
            " 11", "50.0",
            " 21", "40.0",
        ]
    if include_note:
        lines += [
            "  0", "MTEXT",
            "  8", "0",
            "  1", "UP 90 DEG R1",
        ]
    lines += [
        "  0", "ENDSEC",
        "  0", "EOF",
    ]
    return "\n".join(lines) + "\n"


def test_core_api_exports_dxf_and_library():
    assert api.dxf is dxf
    assert api.library is library
    # Backward-compatible aliases in tools/sheet_metal.py
    assert sheet_metal._final_dxf is dxf.final_dxf
    assert sheet_metal._dxf_unit is dxf.dxf_unit


def test_dxf_unit_reads_insunits_and_handles_missing(tmp_path: Path):
    p_mm = tmp_path / "flat_mm.dxf"
    p_mm.write_text(_sample_dxf(insunits=4), encoding="latin-1")
    assert dxf.dxf_unit(p_mm) == "mm"

    p_in = tmp_path / "flat_in.dxf"
    p_in.write_text(_sample_dxf(insunits=1), encoding="latin-1")
    assert dxf.dxf_unit(p_in) == "inch"

    p_bad = tmp_path / "no_header.dxf"
    p_bad.write_text("0\nEOF\n", encoding="latin-1")
    assert dxf.dxf_unit(p_bad, fallback="mm") == "mm"
    assert dxf.dxf_unit(tmp_path / "missing.dxf", fallback="m") == "m"


def test_bend_layer_moves_bend_lines_and_notes_and_updates_handseed():
    with_bends = _sample_dxf(include_bend=True, include_note=True)
    without = _sample_dxf(include_bend=False, include_note=False)

    out, lines_moved, notes_moved = dxf.final_dxf(with_bends, without)
    assert lines_moved == 1
    assert notes_moved == 1
    assert "BEND" in out
    # Layer table count incremented from 1 to 2, $HANDSEED incremented from 1A0 to 1A1
    stripped = [line.strip() for line in out.splitlines()]
    assert stripped[stripped.index("$HANDSEED") + 2] == "1A1"
    assert "AcDbLayerTableRecord" in stripped
    assert "390" in stripped


def test_bend_layer_skips_record_when_bend_layer_already_exists():
    with_bends = _sample_dxf(include_bend=True, include_note=False, existing_bend_layer=True)
    without = _sample_dxf(include_bend=False, include_note=False, existing_bend_layer=True)

    out, lines_moved, notes_moved = dxf.bend_layer(with_bends, without)
    assert lines_moved == 1
    assert notes_moved == 0
    stripped = [line.strip() for line in out.splitlines()]
    # $HANDSEED unchanged because no new LAYER record was injected
    assert stripped[stripped.index("$HANDSEED") + 2] == "1A0"


def test_final_dxf_malformed_layer_table_falls_back_to_stripped_without():
    with_bends = _sample_dxf(include_bend=True, include_note=True, include_layer_table=False)
    without = _sample_dxf(include_bend=False, include_note=True, include_layer_table=False)

    out, lines_moved, notes_moved = dxf.final_dxf(with_bends, without)
    assert lines_moved == -1
    assert notes_moved == 0
    assert "MTEXT" not in out
    assert "UP 90 DEG R1" not in out


def test_library_years_prioritizes_running_version_then_newest_first(tmp_path: Path):
    sw_root = tmp_path / "SOLIDWORKS"
    for name in ("SOLIDWORKS 2020", "SOLIDWORKS 2022", "SOLIDWORKS 2026", "SOLIDWORKS Backup", "other"):
        (sw_root / name).mkdir(parents=True)

    class FakeApp:
        def RevisionNumber(self):
            return "30.5.0"  # 1992 + 30 = 2022

    years = library.library_years(FakeApp(), program_data=str(tmp_path))
    assert [Path(p).name for p in years] == [
        "SOLIDWORKS 2022",
        "SOLIDWORKS 2026",
        "SOLIDWORKS 2020",
    ]


def test_find_library_returns_first_matching_subpath_or_none(tmp_path: Path):
    sw_root = tmp_path / "SOLIDWORKS"
    (sw_root / "SOLIDWORKS 2022").mkdir(parents=True)
    target = sw_root / "SOLIDWORKS 2026" / "lang" / "english" / "weldment profiles"
    target.mkdir(parents=True)

    class FakeApp:
        def RevisionNumber(self):
            return "30.0.0"  # 2022 does not have the subfolder, should fall back to 2026

    found = library.find_library(FakeApp(), "lang", "english", "weldment profiles", program_data=str(tmp_path))
    assert found == str(target)
    assert library.find_library(FakeApp(), "nonexistent", program_data=str(tmp_path)) is None
    assert library.find_library(None, "anything", program_data=str(tmp_path / "no_dir")) is None
