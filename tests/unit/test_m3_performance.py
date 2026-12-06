"""Unit tests for M3.2b performance quick wins: free_spot, batched sw_finish, knowhow cache."""

from __future__ import annotations

import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from solidworks_mcp.core import drawing as dwg
from solidworks_mcp.core import knowhow
from solidworks_mcp.tools import annotations


# ---------------------------------------------------------------- free_spot

def test_free_spot_a0_sheet_is_fast_and_clear_of_obstacles():
    sheet_w, sheet_h = 1.189, 0.841
    obstacles = [
        ("View1", [0.10, 0.45, 0.45, 0.75]),
        ("View2", [0.50, 0.45, 0.80, 0.75]),
        ("View3", [0.10, 0.10, 0.45, 0.40]),
    ]
    title_corner = [(sheet_w - 0.112, 0.0, sheet_w, 0.0452)]
    size = (0.18, 0.14)
    near = (0.30, 0.60)  # right inside View1 so it must move out

    t0 = time.perf_counter()
    spot = dwg.free_spot(size, obstacles, sheet_w, sheet_h, near, keep_free=title_corner, gap=0.005, margin=0.005)
    elapsed = time.perf_counter() - t0

    assert spot is not None
    assert elapsed < 0.15, f"A0 free_spot took {elapsed:.3f}s (expected < 0.15s)"
    x, y = spot
    w, h = size
    # Inside sheet margin
    assert 0.005 - 1e-6 <= x - w / 2.0 and x + w / 2.0 <= sheet_w - 0.005 + 1e-6
    assert 0.005 - 1e-6 <= y - h / 2.0 and y + h / 2.0 <= sheet_h - 0.005 + 1e-6
    # Clear of every obstacle by gap (0.005 m)
    box = (x - w / 2.0 - 0.005, y - h / 2.0 - 0.005, x + w / 2.0 + 0.005, y + h / 2.0 + 0.005)
    for _, o in obstacles:
        assert not (box[0] < o[2] - 1e-6 and o[0] < box[2] - 1e-6 and box[1] < o[3] - 1e-6 and o[1] < box[3] - 1e-6)


def test_free_spot_finds_narrow_corridor_missed_by_coarse_grid():
    # A2 sheet, almost completely blocked except a narrow 8 mm horizontal band around y=0.200
    sheet_w, sheet_h = 0.594, 0.420
    size = (0.050, 0.040)
    gap = 0.005
    # With h=0.040 and gap=0.005, box needs y in [o_top + 0.025, o_bot - 0.025].
    # Leave a corridor of y in [0.197, 0.203] (width 6 mm < coarse 16 mm)
    obstacles = [
        ("BottomWall", [0.0, 0.0, sheet_w, 0.197 - 0.025]),
        ("TopWall", [0.0, 0.203 + 0.025, sheet_w, sheet_h]),
    ]
    spot = dwg.free_spot(size, obstacles, sheet_w, sheet_h, (0.30, 0.35), gap=gap, margin=0.005)
    assert spot is not None
    assert 0.197 - 1e-6 <= spot[1] <= 0.203 + 1e-6


# ---------------------------------------------------------------- Batched sw_finish

def test_add_drawing_dimension_batches_sw_finish_once(monkeypatch):
    class _Dim:
        def __init__(self, idx):
            self.full = f"RD{idx}@Drawing View1"
            self.Type2 = 2

        def GetDimension2(self, i):
            return SimpleNamespace(FullName=self.full, SystemValue=0.01 * (int(self.full[2]) + 1), DrivenState=1)

        def GetAnnotation(self):
            class _Ann:
                def GetPosition(self):
                    return (0.1, 0.1, 0.0)
            return _Ann()

    dims = []
    finish_calls = []

    class _View:
        Name = "Drawing View1"

        def GetOutline(self):
            return (0.05, 0.05, 0.20, 0.20)

        def GetDisplayDimensions(self):
            return list(dims)

    view = _View()
    edges = [
        {"id": f"E{i}", "kind": "line", "start": (0.0, 0.01 * i), "end": (0.05, 0.01 * i), "_obj": object()}
        for i in range(1, 4)
    ]

    def fake_sw_dim(drawing, target, objs, mode, x, y):
        d = _Dim(len(dims) + 1)
        dims.append(d)
        return d

    monkeypatch.setattr(dwg, "find_view", lambda d, v, t: view)
    monkeypatch.setattr(dwg, "view_entities", lambda v: (edges, []))
    monkeypatch.setattr(dwg, "view_frame", lambda v: {"origin": (0.1, 0.1), "scale": 1.0, "rot": None, "pos": (0.1, 0.1), "angle": 0.0})
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.420, 0.297, "A3"))
    monkeypatch.setattr(dwg, "attached_ids", lambda app, obj, ents: [])
    monkeypatch.setattr(annotations.sw.drawing, "sw_dimension", fake_sw_dim)
    monkeypatch.setattr(annotations.sw.common, "sw_clear_selection", lambda d: None)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: finish_calls.append(1))

    ctx = SimpleNamespace(doc=object(), app=SimpleNamespace(IsSame=lambda a, b: 1 if a is b else 0))
    res = annotations.add_drawing_dimension(
        ctx,
        view="Drawing View1",
        first="E1",
        more=[{"first": "E2"}, {"first": "E3"}],
    )
    assert res.success
    assert len(res.data["dimensions"]) == 3
    assert len(finish_calls) == 1


def test_centerlines_all_views_batches_sw_finish_once(monkeypatch):
    views = [SimpleNamespace(Name=f"Drawing View{i}") for i in range(1, 4)]
    counts = {v.Name: 0 for v in views}
    finish_calls = []

    def fake_auto(drawing, target):
        counts[target.Name] += 1
        return True

    monkeypatch.setattr(dwg, "views", lambda d: views)
    monkeypatch.setattr(annotations.sw.drawing, "sw_centerline_count", lambda v: counts[v.Name])
    monkeypatch.setattr(annotations.sw.drawing, "sw_auto_centerlines", fake_auto)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: finish_calls.append(1))

    res = annotations._centerlines_all_views(object())
    assert res.success
    assert res.data["added"] == 3
    assert len(finish_calls) == 1


# ---------------------------------------------------------------- knowhow mtime cache

def test_knowhow_topics_caches_by_mtime_and_invalidates_on_change(monkeypatch, tmp_path: Path):
    md = tmp_path / "know_how.md"
    md.write_text("## In short\nFirst summary.\n\n## Tips\nTip one.\n", encoding="utf-8")
    monkeypatch.setattr(knowhow, "PATH", str(md))
    knowhow.clear_cache()

    read_calls = []
    real_text = knowhow._text

    def counting_text():
        read_calls.append(1)
        return real_text()

    monkeypatch.setattr(knowhow, "_text", counting_text)

    first = knowhow.topics()
    assert len(read_calls) == 1
    assert first[0]["title"] == "In short"
    # Mutating returned dict does not corrupt cache
    first[0]["title"] = "MUTATED"

    second = knowhow.topics()
    assert len(read_calls) == 1
    assert second[0]["title"] == "In short"

    # Update file content & bump mtime -> cache invalidates automatically
    md.write_text("## In short\nUpdated summary.\n\n## Tips\nTip two.\n\n## Extra\nMore.\n", encoding="utf-8")
    st = os.stat(md)
    os.utime(md, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))

    third = knowhow.topics()
    assert len(read_calls) == 2
    assert [t["title"] for t in third] == ["In short", "Tips", "Extra"]
    knowhow.clear_cache()
