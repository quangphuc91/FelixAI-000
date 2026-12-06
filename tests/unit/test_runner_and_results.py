"""Tests for core/results.py and core/runner.py execution pipeline."""

import json

import pytest

import solidworks_mcp.tools  # noqa: F401
from solidworks_mcp.core import com, connection as conn_mod, registry, runner, settings, uiguard
from solidworks_mcp.core.results import Err, Result, ToolError, cap_text, ok, shorten_records
from tests.conftest import FakeApp, FakeDoc


def test_result_text_compact_json_and_error_code():
    r_ok = ok("Built boss", {"volume": 123.45, "bodies": 1})
    text = r_ok.text()
    assert text.startswith("[SUCCESS] Built boss\nDetails: ")
    assert '"volume":123.45' in text  # compact JSON, no spaces after ':'

    r_err = Result(False, "Bad size", Err.INPUT, {"field": "depth"})
    err_text = r_err.text()
    assert "[ERROR] Bad size" in err_text
    assert "Error Code: 10 (INPUT)" in err_text
    assert '"field":"depth"' in err_text


def test_shorten_records_prunes_whole_records_from_longest_list():
    data = {
        "unit": "mm",
        "faces": [{"id": i, "area": i * 10.0, "box": [0, 0, 0, i, i, i]} for i in range(1, 200)],
        "meta": {"keep": True},
    }
    pruned, omitted = shorten_records(data, budget=1200)
    assert omitted["faces"] > 0
    assert len(pruned["faces"]) + omitted["faces"] == 199
    assert pruned["meta"]["keep"] is True
    # Resulting JSON is valid and compact
    rendered = json.dumps(pruned, separators=(",", ":"))
    assert len(rendered) <= 1300


def test_result_text_with_limit_annotates_omitted_records():
    r = ok("Listed", {"items": [{"i": i, "payload": "x" * 50} for i in range(100)]})
    short = r.text(limit=1500)
    assert "[shortened:" in short
    assert '"omitted":' in short


def test_cap_text_truncates_with_guidance():
    text = "a" * 500
    capped = cap_text(text, 100)
    assert capped.startswith("a" * 100)
    assert "[truncated: 100 of 500 characters shown." in capped
    assert cap_text(text, 0) == text


def test_runner_rejects_unknown_input_with_fuzzy_typo_hint():
    res = runner.run("extrude_sketch", {"depht": 10})
    assert not res.success
    assert res.code == Err.INPUT
    assert "depht" in res.message
    assert "did you mean 'depth'?" in res.message


def test_runner_rejects_missing_required_argument():
    res = runner.run("draw_circle", {"x": 0, "y": 0})
    assert not res.success
    assert res.code == Err.INPUT
    assert "radius is required" in res.message
    assert res.data["missing"] == ["radius"]


def test_runner_rejects_invalid_unit_even_on_tools_without_unit_param():
    res = runner.run("get_document_info", {"unit": "furlongs"})
    assert not res.success
    assert res.code == Err.INPUT


def test_runner_blocks_writes_inside_protected_paths(tmp_path):
    vault = tmp_path / "Vault"
    vault.mkdir()
    settings.set_override(protected_paths=[str(vault)])
    target = str(vault / "part.step")

    res = runner.run("export_step", {"filepath": target})
    assert not res.success
    assert res.code == Err.SAVE
    assert "protected folder" in res.message


def test_runner_enforces_needs_doc_type_and_restores_uiguard(monkeypatch):
    asm_doc = FakeDoc(title="Asm1.SLDASM", doc_type=2)
    app = FakeApp(active_doc=asm_doc)

    monkeypatch.setattr(conn_mod.connection, "app", app)
    monkeypatch.setattr(conn_mod.connection, "pid", 4242)
    monkeypatch.setattr(conn_mod.connection, "connect", lambda: {"version": "34.1.0", "launched": False})

    # measure_part needs="part", active doc is assembly -> refused
    res = runner.run("measure_part", {})
    assert not res.success
    assert res.code == Err.INPUT
    assert "a part document" in res.message
    assert app.CommandInProgress is False
    assert uiguard.depth() == 0


def test_runner_clears_selection_and_flushes_call_caches(monkeypatch):
    part_doc = FakeDoc(title="Part1.SLDPRT", doc_type=1)
    app = FakeApp(active_doc=part_doc)

    monkeypatch.setattr(conn_mod.connection, "app", app)
    monkeypatch.setattr(conn_mod.connection, "pid", 4242)
    monkeypatch.setattr(conn_mod.connection, "connect", lambda: {"version": "34.1.0", "launched": False})

    called_end = []
    @com.at_call_end
    def _hook():
        called_end.append(True)

    # Register a temporary test tool with clears_selection=True
    @registry.tool(description="temp test tool", needs="part", clears_selection=True, group="core")
    def _test_tmp_tool(ctx):
        assert ctx.app.CommandInProgress is True
        assert ctx.doc is part_doc  # handed off from _check_needs
        return ok("done")

    try:
        res = runner.run("_test_tmp_tool", {})
        assert res.success
        assert part_doc.cleared_selection == 1
        assert app.CommandInProgress is False
        assert called_end == [True]
    finally:
        registry.TOOLS.pop("_test_tmp_tool", None)
        com._call_end.remove(_hook)
