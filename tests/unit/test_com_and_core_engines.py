"""Tests for core/com.py, core/planes.py, core/selecting.py, core/dimensions.py, and core/sw/documents.py."""

from types import SimpleNamespace

import pytest

from solidworks_mcp.core import com, dimensions, planes, selecting
from solidworks_mcp.core.results import Err, ToolError
from solidworks_mcp.core.sw import documents as sw_documents
from tests.conftest import CallableCOMObject, FakeApp, FakeDoc, FakeFeature


# ---------------------------------------------------------------- core/com.py

def test_com_value_handles_property_method_and_callable_com_object():
    com_child = CallableCOMObject(tag="dispatch")

    class Obj:
        prop_val = 42
        com_prop = com_child

        def method_val(self):
            return "from_method"

    o = Obj()
    assert com.value(o, "prop_val") == 42
    assert com.value(o, "method_val") == "from_method"
    # Must NOT call CallableCOMObject just because callable() is True!
    assert com.value(o, "com_prop") is com_child


def test_com_gone_and_busy_error_classification():
    class com_error(Exception):
        pass

    gone_err = com_error(-2147023174, "RPC server unavailable", None, None)
    assert com.gone_code(gone_err) == "RPC_S_SERVER_UNAVAILABLE"
    assert com.busy_code(gone_err) is None

    busy_err = com_error(-2147418111, "Call rejected", None, None)
    assert com.busy_code(busy_err) == "RPC_E_CALL_REJECTED"
    assert com.gone_code(busy_err) is None

    # Scode nested inside excepinfo tuple[5]
    nested = com_error(-2147352567, "Exception occurred", (0, "", "", "", 0, -2147417848), None)
    assert com.gone_code(nested) == "RPC_E_DISCONNECTED"


def test_com_plane_feature_name_mapping():
    assert com.plane_feature_name("Front") == "Front Plane"
    assert com.plane_feature_name("top plane") == "Top Plane"
    assert com.plane_feature_name("RIGHT") == "Right Plane"
    assert com.plane_feature_name("Plane1") == "Plane1"


# ---------------------------------------------------------------- core/planes.py

def _make_ref_plane(name: str, normal_axis: int) -> FakeFeature:
    # Build 3x3 rotation matrix where row 2 and col 2 agree on normal_axis (0=X, 1=Y, 2=Z)
    if normal_axis == 2:  # Front (normal Z)
        rot = [1, 0, 0, 0, 1, 0, 0, 0, 1]
    elif normal_axis == 1:  # Top (normal Y)
        rot = [1, 0, 0, 0, 0, 1, 0, 1, 0]
    else:  # Right (normal X)
        rot = [0, 0, 1, 0, 1, 0, 1, 0, 0]
    specific = SimpleNamespace(Transform=SimpleNamespace(ArrayData=rot + [0, 0, 0, 1, 0, 0, 0]))
    return FakeFeature(name, "RefPlane", specific=specific)


def test_planes_resolves_localized_german_planes_by_normal(monkeypatch):
    from solidworks_mcp.core import connection as conn_mod

    monkeypatch.setattr(conn_mod.connection, "pid", 9999)
    feats = [
        FakeFeature("Comments", "CommentsFolder"),
        _make_ref_plane("Ebene vorne", 2),
        _make_ref_plane("Ebene oben", 1),
        _make_ref_plane("Ebene rechts", 0),
        FakeFeature("Ursprung", "OriginProfileFeature"),
    ]
    doc = FakeDoc(title="Teil1.SLDPRT", path=r"C:\work\Teil1.SLDPRT", features=feats)

    assert planes.fallback_name(doc, "Front") == "Ebene vorne"
    assert planes.fallback_name(doc, "Top") == "Ebene oben"
    assert planes.fallback_name(doc, "Right") == "Ebene rechts"
    assert planes.fallback_origin_point(doc) == "Point1@Ursprung"


# ---------------------------------------------------------------- core/selecting.py

def test_selecting_stamp_and_stale_id_rejection(monkeypatch):
    doc = FakeDoc(title="Part1", path=r"C:\work\Part1.SLDPRT")
    geos_v1 = [{"area": 0.001, "box": [0, 0, 0, 0.1, 0.05, 0.01]}]
    geos_v2 = [{"area": 0.002, "box": [0, 0, 0, 0.2, 0.05, 0.01]}]

    # Never listed yet -> refused
    with pytest.raises(ToolError) as exc:
        selecting.check_ids(doc, "faces")
    assert exc.value.code == Err.SELECTION

    s1 = selecting.remember_listing(doc, "faces", geos_v1)
    assert len(s1) == 8

    monkeypatch.setattr(selecting, "geometry_stamp", lambda d, k: selecting.stamp_of(k, geos_v1))
    selecting.check_ids(doc, "faces")  # matches -> passes

    monkeypatch.setattr(selecting, "geometry_stamp", lambda d, k: selecting.stamp_of(k, geos_v2))
    with pytest.raises(ToolError) as exc2:
        selecting.check_ids(doc, "faces")
    assert exc2.value.code == Err.SELECTION
    assert "changed" in exc2.value.message


# ---------------------------------------------------------------- core/dimensions.py

def test_dimensions_where_refuses_multi_config_without_explicit_target():
    single = FakeDoc(configs=["Default"])
    assert dimensions.where(single, None) == dimensions.ACTIVE

    multi = FakeDoc(configs=["Short", "Long"])
    with pytest.raises(ToolError) as exc:
        dimensions.where(multi, None)
    assert exc.value.code == Err.INPUT
    assert "Short" in exc.value.message and "Long" in exc.value.message

    all_plan = dimensions.where(multi, ["all"])
    assert all_plan.option == dimensions.ALL
    assert all_plan.names == ("Short", "Long")

    spec_plan = dimensions.where(multi, ["long"])
    assert spec_plan.option == dimensions.SPECIFIC
    assert spec_plan.names == ("Long",)


def test_dimensions_owner_resolves_assembly_component_dimension():
    bracket = FakeDoc(title="bracket.SLDPRT", path=r"C:\work\bracket.SLDPRT", doc_type=1)
    asm = FakeDoc(title="frame.SLDASM", path=r"C:\work\frame.SLDASM", doc_type=2)
    app = FakeApp(active_doc=asm, docs=[asm, bracket])

    assert dimensions.owner(app, asm, "D1@Sketch1") is asm
    assert dimensions.owner(app, asm, "D1@Sketch1@bracket-1.Part") is bracket


# ---------------------------------------------------------------- core/sw/documents.py

def test_sw_save_as_handles_errors_silent_options_and_legacy_zero_return():
    class FailingSaveAsDoc:
        def SaveAs(self, path):
            return 1  # swGenericSaveError (non-zero = FAILURE in SOLIDWORKS API!)

        class Extension:
            @staticmethod
            def SaveAs(path, version, options, export_data, errors, warnings):
                errors.value = 1
                return False

            @staticmethod
            def SaveAs2(path, version, options, export_data, adv, silent, errors, warnings):
                errors.value = 1
                return False

    assert sw_documents.sw_save_as(FailingSaveAsDoc(), r"C:\work\out.SLDPRT") is None

    # Extension.SaveAs preferred with silent options
    seen_opts = []

    class ModernSaveAsDoc:
        class Extension:
            @staticmethod
            def SaveAs(path, version, options, export_data, errors, warnings):
                seen_opts.append(options)
                errors.value = 0
                return True

    assert sw_documents.sw_save_as(ModernSaveAsDoc(), r"C:\work\out.SLDPRT", options=5) == "Extension.SaveAs"
    assert seen_opts == [5]

    # Legacy fallback: SaveAs returning 0 == success
    class LegacyZeroSaveAsDoc:
        def SaveAs(self, path):
            return 0

    assert sw_documents.sw_save_as(LegacyZeroSaveAsDoc(), r"C:\work\out.SLDPRT") == "SaveAs"
