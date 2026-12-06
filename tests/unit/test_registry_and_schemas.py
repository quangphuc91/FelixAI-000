"""Tests for tool registry integrity, schemas, groups, and know-how loading."""

import inspect

import pytest

import solidworks_mcp.tools  # noqa: F401
from solidworks_mcp.core import groups, knowhow, registry, settings
from solidworks_mcp.core.results import Err, ToolError


EXPECTED_GROUP_COUNTS = {
    "core": 21,
    "sketch": 20,
    "features": 26,
    "sheetmetal": 12,
    "assembly": 20,
    "drawing": 18,
    "export": 3,
    "guide": 1,
}


def test_all_121_tools_load_with_zero_errors():
    assert registry.load_errors() == {}
    assert len(registry.TOOLS) == 121


def test_exact_tool_counts_per_group():
    counts = {}
    for tool_def in registry.TOOLS.values():
        counts[tool_def.group] = counts.get(tool_def.group, 0) + 1
    assert counts == EXPECTED_GROUP_COUNTS


def test_every_tool_schema_matches_python_signature():
    for name, t in registry.TOOLS.items():
        sig = inspect.signature(t.func)
        params = list(sig.parameters.values())
        assert params and params[0].name == "ctx", f"{name} must accept ctx first"
        arg_names = {p.name for p in params[1:]}
        assert set(t.schema["properties"]).issubset(arg_names), f"{name} has extra schema props"
        assert set(t.schema["required"]).issubset(arg_names), f"{name} has invalid required"
        assert set(t.writes).issubset(arg_names), f"{name} has invalid writes"
        assert t.needs in registry.NEEDS
        assert t.group in groups.GROUPS
        assert t.description.strip(), f"{name} has empty description"


def test_groups_switchboard_respects_settings_and_always_on():
    assert groups.is_on("core") is True
    assert groups.is_on("experimental") is False
    assert groups.is_on("assembly") is True

    settings.set_override(groups={"core": False, "assembly": False, "experimental": True})
    assert groups.is_on("core") is True  # ALWAYS_ON cannot be disabled
    assert groups.is_on("assembly") is False
    assert groups.is_on("experimental") is True

    err = groups.refusal("add_mate", "assembly")
    assert isinstance(err, ToolError)
    assert err.code == Err.INPUT
    assert "assembly" in err.message


def test_guide_group_uses_know_how_setting_switch():
    assert groups.is_on("guide") is True
    settings.set_override(know_how=False)
    assert groups.is_on("guide") is False
    err = groups.refusal("solidworks_guide", "guide")
    assert err.code == Err.INPUT
    assert "know_how" in err.message


def test_knowhow_topics_and_summary_parse_cleanly():
    summary = knowhow.summary()
    assert "solidworks_guide" in summary
    topics = knowhow.topics()
    assert len(topics) >= 8
    assert knowhow.find("In short") is not None


@pytest.mark.xfail(strict=True, reason="M2 schema fix: extrude_surface requires depth at runtime")
def test_extrude_surface_schema_declares_depth_required():
    assert "depth" in registry.TOOLS["extrude_surface"].schema["required"]


@pytest.mark.xfail(strict=True, reason="M2 schema fix: convert_to_sheet_metal requires thickness and bend_edges at runtime")
def test_convert_to_sheet_metal_schema_declares_all_required_params():
    req = set(registry.TOOLS["convert_to_sheet_metal"].schema["required"])
    assert {"fixed_face", "thickness", "bend_edges"}.issubset(req)


@pytest.mark.xfail(strict=True, reason="M2 schema fix: set_units enum omits 'ft' supported by core/units.py")
def test_set_units_schema_includes_ft():
    enum = registry.TOOLS["set_units"].schema["properties"]["unit"]["enum"]
    assert "ft" in enum
