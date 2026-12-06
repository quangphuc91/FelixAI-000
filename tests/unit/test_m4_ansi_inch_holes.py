"""Unit tests for M4.4: ANSI Inch, ANSI Metric, and ISO Hole Wizard parsing & standard detection."""

from __future__ import annotations

import pytest

from solidworks_mcp.core import settings
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import holes


def test_hole_standard_enum_codes_match_swconst():
    assert holes.HOLE_STANDARD_CODES == {"ansi_inch": 0, "ansi_metric": 1, "iso": 8}
    assert holes.STANDARD_HOLE_TYPES["ansi_inch"]["simple"] == (2, 18, "drill")
    assert holes.STANDARD_HOLE_TYPES["ansi_inch"]["counterbore"] == (0, 9, "thread")
    assert holes.STANDARD_HOLE_TYPES["ansi_inch"]["countersink"] == (1, 13, "thread")
    assert holes.STANDARD_HOLE_TYPES["ansi_inch"]["tapped"] == (4, 27, "thread")
    assert holes.STANDARD_HOLE_TYPES["ansi_metric"]["tapped"] == (4, 43, "thread")
    assert holes.STANDARD_HOLE_TYPES["iso"]["tapped"] == (4, 147, "thread")


def test_detect_standard_preserves_doctor_check_and_routes_ansi_inch():
    settings.set_override(standard_profile="aesi", default_hole_standard="ansi_inch")
    # doctor --check calls simple size="6" with unit="mm" -> must stay ISO!
    assert holes._detect_standard("6", "simple", "mm", None) == "iso"
    assert holes._detect_standard("6.5mm", "simple", "inch", None) == "iso"
    assert holes._detect_standard("M6", "tapped", "inch", None) == "iso"
    assert holes._detect_standard("M8x1.25", "counterbore", "mm", None) == "iso"

    # ANSI Inch markers route to ansi_inch automatically
    assert holes._detect_standard("1/4", "simple", "inch", None) == "ansi_inch"
    assert holes._detect_standard("#7", "simple", "inch", None) == "ansi_inch"
    assert holes._detect_standard("F", "simple", "inch", None) == "ansi_inch"
    assert holes._detect_standard('0.25"', "simple", "inch", None) == "ansi_inch"
    assert holes._detect_standard("#10-32", "tapped", "inch", None) == "ansi_inch"
    assert holes._detect_standard("1/4-20", "tapped", "mm", None) == "ansi_inch"
    assert holes._detect_standard("10-24", "tapped", "inch", None) == "ansi_inch"

    # Explicit override always wins
    assert holes._detect_standard("M6", "tapped", "mm", "ansi_metric") == "ansi_metric"
    with pytest.raises(ToolError) as exc:
        holes._detect_standard("1/4", "simple", "inch", "bsw")
    assert exc.value.code == Err.INPUT


@pytest.mark.parametrize(
    "raw,kind,want_text,want_dia_in",
    [
        ("1/4", "simple", "1/4", 0.25),
        ("17/64", "simple", "17/64", 17 / 64),
        ("0.25", "simple", "1/4", 0.25),
        ("0.375in", "simple", "3/8", 0.375),
        ("#7", "simple", "#7", None),
        ("F", "simple", "F", None),
        ("1/4-20", "tapped", "1/4-20", None),
        ("1/4-28", "tapped", "1/4-28", None),
        ("1/4", "tapped", "1/4-20", None),
        ("#10-32", "tapped", "#10-32", None),
        ("10-32", "tapped", "#10-32", None),
        ("#8", "tapped", "#8-32", None),
        ("1/4-20", "counterbore", "1/4", None),
        ("#10-32", "counterbore", "#10", None),
        ("#6", "countersink", "#6", None),
        ("3/8-16", "countersink", "3/8", None),
    ],
)
def test_parse_ansi_inch_size(raw, kind, want_text, want_dia_in):
    text, dia_m, thread_m = holes._parse_ansi_inch_size(raw, kind)
    assert text == want_text
    if want_dia_in is not None:
        assert dia_m == pytest.approx(want_dia_in * 0.0254, abs=1e-7)
    else:
        assert dia_m == -1.0
    if kind != "simple":
        assert thread_m is not None and thread_m > 0


def test_parse_ansi_inch_major_diameter_formula():
    _, _, d10 = holes._parse_ansi_inch_size("#10-32", "tapped")
    assert d10 == pytest.approx(0.190 * 0.0254, abs=1e-7)
    _, _, d38 = holes._parse_ansi_inch_size("3/8-16", "tapped")
    assert d38 == pytest.approx(0.375 * 0.0254, abs=1e-7)
