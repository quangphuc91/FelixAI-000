"""Unit tests for M3.2a: multi-sheet BOM scoping and short-name drawing dimension collisions."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from solidworks_mcp.core import drawing as dwg
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.tools import annotations


# ---------------------------------------------------------------- Multi-sheet BOM scoping

class _FakeTableAnn:
    def __init__(self, ann_name: str, table_type: int = 2, rows=None):
        self._ann_name = ann_name
        self.Type = table_type
        self._rows = rows or [["ITEM NO.", "PART NUMBER", "QTY."], ["1", "PartA", "2"]]
        self.RowCount = len(self._rows)
        self.ColumnCount = len(self._rows[0])
        self.AnchorType = 2

    def GetAnnotation(self):
        name = self._ann_name

        class _Ann:
            def GetName(self):
                return name

            def GetPosition(self):
                return (0.4, 0.28, 0.0)

        return _Ann()

    def Text(self, r, c):
        return self._rows[r][c]

    def GetColumnWidth(self, c):
        return 0.03

    def GetRowHeight(self, r):
        return 0.008


class _FakeFeature:
    def __init__(self, kind: str, tables=None, nxt=None):
        self._kind = kind
        self._tables = tables or []
        self._next = nxt

    def GetTypeName2(self):
        return self._kind

    def GetSpecificFeature2(self):
        tables = self._tables

        class _Spec:
            def GetTableAnnotations(self):
                return tables

        return _Spec()

    def GetFirstSubFeature(self):
        return None

    def GetNextFeature(self):
        return self._next


class _FakeSheetView:
    def __init__(self, tables, views=None):
        self._tables = tables
        self._views = views or []

    def GetTableAnnotations(self):
        return self._tables

    def GetNextView(self):
        return self._views[0] if self._views else None


class _FakeDrawing:
    def __init__(self, active_sheet_tables, all_feature_head, views=None):
        self._active_sheet_tables = active_sheet_tables
        self._head = all_feature_head
        self._views = views or []

    def GetFirstView(self):
        return _FakeSheetView(self._active_sheet_tables, self._views)

    def FirstFeature(self):
        return self._head


def test_sheet_tables_isolates_active_sheet_boms():
    bom_sheet1 = _FakeTableAnn("BOM_Sheet1", table_type=2)
    bom_sheet2 = _FakeTableAnn("BOM_Sheet2", table_type=2)
    title_sheet2 = _FakeTableAnn("Title_Sheet2", table_type=0)

    head = _FakeFeature(
        "BomFeat", [bom_sheet1],
        _FakeFeature(
            "BomFeat", [bom_sheet2],
            _FakeFeature("GeneralTableFeature", [title_sheet2], None),
        ),
    )

    # Sheet 2 with no tables at all -> empty, even though Sheet 1 has BOM1
    drw_empty_sheet = _FakeDrawing([], head)
    assert len(dwg.tables(drw_empty_sheet)) == 3
    assert dwg.sheet_tables(drw_empty_sheet) == []

    # Sheet 2 with its own BOM2 + title block -> returns only Sheet 2's tables (not BOM1)
    drw_sheet2 = _FakeDrawing([bom_sheet2, title_sheet2], head)
    scoped = dwg.sheet_tables(drw_sheet2)
    assert scoped == [("BomFeat", bom_sheet2), ("GeneralTableFeature", title_sheet2)]


def test_add_bom_column_uses_active_sheet_bom_when_another_sheet_also_has_bom(monkeypatch):
    bom_sheet1 = _FakeTableAnn("BOM_Sheet1", table_type=2)
    bom_sheet2 = _FakeTableAnn("BOM_Sheet2", table_type=2)
    head = _FakeFeature("BomFeat", [bom_sheet1], _FakeFeature("BomFeat", [bom_sheet2], None))
    drw = _FakeDrawing([bom_sheet2], head)

    added_to = []

    def fake_col_prop(table, col):
        return "Material" if col == 3 else ""

    def fake_add_col(table, prop, heading):
        added_to.append(table)
        table._rows = [r + [heading if i == 0 else "Steel"] for i, r in enumerate(table._rows)]
        table.ColumnCount += 1
        return 3

    monkeypatch.setattr(annotations.sw.drawing, "sw_bom_column_property", fake_col_prop)
    monkeypatch.setattr(annotations.sw.drawing, "sw_add_bom_column", fake_add_col)
    monkeypatch.setattr(annotations.sw.drawing, "sw_part_number_column", lambda t: 1)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=drw, app=None)
    res = annotations.add_bom_column(ctx, property="Material", title="MAT")
    assert res.success
    assert added_to == [bom_sheet2]
    assert res.data["column"] == 4


# ---------------------------------------------------------------- Short-name dimension collisions

class _FakeDisplayDim:
    def __init__(self, full_name: str, value_m: float, pos_m: tuple[float, float], type2: int = 2):
        self._full_name = full_name
        self._value_m = value_m
        self._pos = list(pos_m)
        self.Type2 = type2
        self.Diametric = (type2 == 6)

    def GetDimension2(self, idx):
        return SimpleNamespace(FullName=self._full_name, SystemValue=self._value_m, DrivenState=1)

    def GetAnnotation(self):
        pos = self._pos

        class _Ann:
            Color = 0

            def GetPosition(self):
                return (pos[0], pos[1], 0.0)

            def IsDangling(self):
                return False

        return _Ann()


class _FakeView:
    def __init__(self, name: str, dims: list[_FakeDisplayDim]):
        self.Name = name
        self._dims = dims

    def GetDisplayDimensions(self):
        return list(self._dims)

    def GetOutline(self):
        return (0.05, 0.05, 0.20, 0.20)


class _FakeAppIsSame:
    def IsSame(self, a, b):
        return 1 if a is b else 0


def test_arrange_dimensions_handles_colliding_short_names(monkeypatch):
    d1_a = _FakeDisplayDim("D1@Sketch1", 0.050, (0.08, 0.10))
    d1_b = _FakeDisplayDim("D1@Sketch2", 0.030, (0.08, 0.10))
    view = _FakeView("Drawing View1", [d1_a, d1_b])

    def fake_align(drawing, objs, gap_m):
        # Move only the second D1 away; first stays put
        d1_b._pos[1] = 0.14

    monkeypatch.setattr(dwg, "views", lambda d: [view])
    monkeypatch.setattr(dwg, "sheet_size", lambda d: (0.420, 0.297, "A3"))
    monkeypatch.setattr(annotations.sw.drawing, "sw_align_dimensions", fake_align)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=object(), app=_FakeAppIsSame())
    res = annotations.arrange_dimensions(ctx)
    assert res.success
    dims = res.data["views"][0]["dimensions"]
    assert len(dims) == 2
    assert {d["full_name"] for d in dims} == {"D1@Sketch1", "D1@Sketch2"}
    by_full = {d["full_name"]: d for d in dims}
    assert by_full["D1@Sketch1"]["at_sheet"] == [80.0, 100.0]
    assert by_full["D1@Sketch2"]["at_sheet"] == [80.0, 140.0]
    assert res.data["moved"] == 1


def test_delete_drawing_dimension_requires_full_name_on_collision(monkeypatch):
    d1_a = _FakeDisplayDim("D1@Sketch1", 0.050, (0.08, 0.10))
    d1_b = _FakeDisplayDim("D1@Sketch2", 0.030, (0.08, 0.14))
    view = _FakeView("Drawing View1", [d1_a, d1_b])
    deleted = []

    def fake_delete(drawing, obj):
        deleted.append(obj)
        view._dims.remove(obj)
        return True

    monkeypatch.setattr(dwg, "find_view", lambda d, v, t: view)
    monkeypatch.setattr(annotations.sw.drawing, "sw_delete_dimension", fake_delete)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=object(), app=_FakeAppIsSame())
    with pytest.raises(ToolError) as exc:
        annotations.delete_drawing_dimension(ctx, "Drawing View1", "D1")
    assert exc.value.code == Err.INPUT
    assert "D1@Sketch1" in exc.value.message and "D1@Sketch2" in exc.value.message
    assert deleted == []

    res = annotations.delete_drawing_dimension(ctx, "Drawing View1", "D1@Sketch2")
    assert res.success
    assert deleted == [d1_b]
    assert view._dims == [d1_a]


def test_add_one_tracks_new_dimension_with_colliding_short_name(monkeypatch):
    d1_a = _FakeDisplayDim("D1@Sketch1", 0.050, (0.08, 0.10))
    d1_b = _FakeDisplayDim("D1@Sketch2", 0.030, (0.08, 0.14))
    view = _FakeView("Drawing View1", [d1_a])

    def fake_dim(drawing, target, objs, mode, x, y):
        view._dims.append(d1_b)
        return d1_b

    monkeypatch.setattr(dwg, "attached_ids", lambda app, obj, ents: ["E1"] if obj is d1_a else ["E2"])
    monkeypatch.setattr(annotations.sw.drawing, "sw_dimension", fake_dim)
    monkeypatch.setattr(annotations.sw.common, "sw_clear_selection", lambda d: None)
    monkeypatch.setattr(annotations.sw.drawing, "sw_finish", lambda d: None)

    ctx = SimpleNamespace(doc=object(), app=_FakeAppIsSame())
    added = []
    chosen = [{"id": "E2", "_obj": object()}]
    row, between, equal = annotations._add_one(ctx, ctx.doc, view, chosen, chosen, None, (0.08, 0.14), added, 0, 1)
    assert row["full_name"] == "D1@Sketch2"
    assert added == [d1_b]
    assert equal == []
