"""Low-level SOLIDWORKS COM adapters for M4C: 3D Sketch, Multi-Body Booleans, and Advanced 2D Sketch.

All method signatures and enum constants verified directly from SOLIDWORKS 2022 sldworks.tlb / swconst.tlb.
"""

import logging

from ..com import null_object, value
from .common import sw_clear_selection

logger = logging.getLogger(__name__)

# swBodyOperationType_e (verified from swconst.tlb)
BODY_OPS = {
    "common": 15901,      # SWBODYINTERSECT
    "subtract": 15902,    # SWBODYCUT
    "add": 15903,         # SWBODYADD
}

# SketchOffset2 CapEnds & MakeConstruction modes
OFFSET_CAPS = {"none": 0, "arc": 1, "line": 2}
OFFSET_CONSTRUCTION = {"none": 0, "base": 1, "offset": 2, "both": 3}


def sw_is_3d_sketch(sketch) -> bool:
    """True when `sketch` is a 3D sketch (ISketch.Is3D)."""
    if sketch is None:
        return False
    try:
        return bool(value(sketch, "Is3D"))
    except Exception:
        return False


def sw_insert_3d_sketch(doc) -> None:
    """Open or close a 3D sketch (Insert3DSketch toggles 3D sketch mode)."""
    try:
        doc.SketchManager.Insert3DSketch(True)
    except Exception:
        doc.Insert3DSketch2(True)


def sw_3d_line(doc, p1, p2):
    """Create a 3D line segment inside an active 3D sketch (metres)."""
    sm = doc.SketchManager
    prev = getattr(sm, "AddToDB", False)
    try:
        sm.AddToDB = True
        return sm.CreateLine(float(p1[0]), float(p1[1]), float(p1[2]),
                             float(p2[0]), float(p2[1]), float(p2[2]))
    finally:
        try:
            sm.AddToDB = prev
        except Exception:
            pass


def _select_body(doc, body_name: str, append: bool, mark: int) -> bool:
    return bool(doc.Extension.SelectByID2(str(body_name), "SOLIDBODY", 0.0, 0.0, 0.0,
                                          bool(append), int(mark), null_object(), 0))


def sw_combine_bodies(doc, op_code: int, main_body_name: str, tool_body_names: list):
    """Combine solid bodies using selection marks (Mark 1 = main, Mark 2 = tools) and InsertCombineFeature."""
    sw_clear_selection(doc)
    first = True
    if main_body_name:
        if not _select_body(doc, main_body_name, append=False, mark=1):
            sw_clear_selection(doc)
            return None
        first = False
    for name in tool_body_names:
        if not _select_body(doc, name, append=not first, mark=2):
            sw_clear_selection(doc)
            return None
        first = False
    try:
        feat = doc.FeatureManager.InsertCombineFeature(int(op_code), null_object(), null_object())
    except Exception as e:
        logger.debug(f"InsertCombineFeature(op={op_code}) failed: {e}")
        feat = None
    sw_clear_selection(doc)
    return feat


def sw_delete_keep_bodies(doc, body_names: list, keep: bool):
    """Delete (keep=False) or Keep (keep=True) the named solid bodies via InsertDeleteBody2."""
    sw_clear_selection(doc)
    for i, name in enumerate(body_names):
        if not _select_body(doc, name, append=i > 0, mark=0):
            sw_clear_selection(doc)
            return None
    try:
        feat = doc.FeatureManager.InsertDeleteBody2(bool(keep))
    except Exception as e:
        logger.debug(f"InsertDeleteBody2(keep={keep}) failed: {e}")
        feat = None
    sw_clear_selection(doc)
    return feat


def _select_sketch_obj(doc, obj, append: bool, mark: int) -> bool:
    try:
        sd = value(doc.SelectionManager, "CreateSelectData")
        sd.Mark = int(mark)
        return bool(obj.Select4(bool(append), sd))
    except Exception as e:
        logger.debug(f"Select4(mark={mark}): {e}")
        return False


def sw_sketch_offset(doc, segments: list, offset_m: float, both_directions: bool = False, chain: bool = True,
                     cap_ends: int = 0, make_construction: int = 0, add_dimensions: bool = True) -> bool:
    """Offset selected 2D sketch segments using ISketchManager.SketchOffset2."""
    sw_clear_selection(doc)
    for i, seg in enumerate(segments):
        if not _select_sketch_obj(doc, seg, append=i > 0, mark=0):
            sw_clear_selection(doc)
            return False
    try:
        ok_off = bool(doc.SketchManager.SketchOffset2(
            float(offset_m), bool(both_directions), bool(chain),
            int(cap_ends), int(make_construction), bool(add_dimensions),
        ))
    except Exception as e:
        logger.debug(f"SketchOffset2 failed: {e}")
        ok_off = False
    sw_clear_selection(doc)
    return ok_off


def sw_convert_entities(doc, entities: list, chain: bool = False, inner_loops: bool = False) -> bool:
    """Project selected model edges/faces into the active 2D sketch (Convert Entities)."""
    sw_clear_selection(doc)
    for i, ent in enumerate(entities):
        if not _select_sketch_obj(doc, ent, append=i > 0, mark=0):
            sw_clear_selection(doc)
            return False
    try:
        ok_conv = bool(doc.SketchManager.SketchUseEdge3(bool(chain), bool(inner_loops)))
    except Exception as e:
        logger.debug(f"SketchUseEdge3 failed: {e}")
        try:
            ok_conv = bool(doc.SketchManager.SketchUseEdge2(bool(chain)))
        except Exception as e2:
            logger.debug(f"SketchUseEdge2 failed: {e2}")
            ok_conv = False
    sw_clear_selection(doc)
    return ok_conv


def sw_sketch_mirror(doc, entity_objs: list, mirror_line_obj) -> bool:
    """Mirror 2D sketch entities (Mark 1) about a centerline/line (Mark 2) via doc.SketchMirror()."""
    sw_clear_selection(doc)
    if not _select_sketch_obj(doc, mirror_line_obj, append=False, mark=2):
        sw_clear_selection(doc)
        return False
    for obj in entity_objs:
        if not _select_sketch_obj(doc, obj, append=True, mark=1):
            sw_clear_selection(doc)
            return False
    try:
        doc.SketchMirror()
        ok_mir = True
    except Exception as e:
        logger.debug(f"SketchMirror failed: {e}")
        ok_mir = False
    sw_clear_selection(doc)
    return ok_mir
