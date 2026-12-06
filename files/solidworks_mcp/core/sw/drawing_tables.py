"""Low-level SOLIDWORKS COM adapters for AESI drawing tables, stamps, and notes.

Wraps Revision Table, Weldment Cut List Table, Hole Table, Sketch Block stamps (.SLDBLK),
and Drawing/Leader Notes. Verified against SOLIDWORKS 2022 sldworks.tlb / swconst.tlb.
"""

import logging
import math

import pythoncom
import win32com.client

from ..com import null_object, value
from .common import sw_clear_selection

logger = logging.getLogger(__name__)

# swTableAnnotationType_e (verified from swconst.tlb)
TABLE_HOLE = 1
TABLE_BOM = 2
TABLE_REVISION = 3
TABLE_WELDMENT_CUT_LIST = 4

# swRevisionTableSymbolShape_e (verified from swconst.tlb)
REV_SHAPES = {"circle": 1, "square": 2, "triangle": 3, "hexagon": 4}


def sw_sheet_tables_by_type(drawing, table_type: int) -> list:
    """Table annotations of a specific swTableAnnotationType_e on the CURRENT sheet."""
    found = []
    try:
        sheet_view = value(drawing, "GetFirstView")
        tables = list(value(sheet_view, "GetTableAnnotations") or []) if sheet_view is not None else []
    except Exception as e:
        logger.debug(f"GetTableAnnotations on sheet view: {e}")
        tables = []
    for table in tables:
        try:
            if int(value(table, "Type")) == int(table_type):
                found.append(table)
        except Exception:
            pass
    return found


def sw_insert_revision_table(drawing, x: float, y: float, template: str = "", shape: int = 3,
                             anchor: int = 2, use_anchor: bool = False):
    """Insert a revision table on the active sheet. Returns IRevisionTableAnnotation or None."""
    sheet = value(drawing, "GetCurrentSheet")
    if sheet is None:
        return None
    tpl = str(template or "")
    try:
        table = sheet.InsertRevisionTable2(bool(use_anchor), float(x), float(y), int(anchor), tpl, int(shape), True)
        if table is not None:
            return table
    except Exception as e:
        logger.debug(f"InsertRevisionTable2 failed: {e}")
    try:
        return sheet.InsertRevisionTable(bool(use_anchor), float(x), float(y), int(anchor), tpl)
    except Exception as e:
        logger.debug(f"InsertRevisionTable failed: {e}")
        return None


def sw_add_revision_row(rev_table, revision: str):
    """Append a revision row to an IRevisionTableAnnotation. Returns revision id (int) or -1."""
    try:
        return int(rev_table.AddRevision(str(revision)))
    except Exception as e:
        logger.debug(f"AddRevision({revision}): {e}")
        return -1


def sw_insert_weldment_table(view, x: float, y: float, configuration: str = "", template: str = "",
                             anchor: int = 2, use_anchor: bool = False, extra_configs: list = None):
    """Insert a weldment cut list table for `view`. Returns IWeldmentCutListAnnotation or None.

    Tries derived weldment configuration names (`<config><As Welded>`, `<As Machined>`, etc.) because
    SOLIDWORKS' IView::InsertWeldmentTable returns None when given a parent config name instead of the
    derived `<As Welded>` configuration.
    """
    candidates = []
    seen = set()

    def add_cfg(name: str) -> None:
        text = str(name or "")
        if text not in seen:
            seen.add(text)
            candidates.append(text)

    base = str(configuration or "").strip()
    if base and "<" not in base:
        add_cfg(f"{base}<As Welded>")
    for c in (extra_configs or []):
        if "as welded" in str(c).lower():
            add_cfg(c)
    if base:
        add_cfg(base)
        if "<" not in base:
            add_cfg(f"{base}<As Machined>")
    for c in (extra_configs or []):
        add_cfg(c)
    add_cfg("")

    tpl = str(template or "")
    for cfg in candidates:
        try:
            table = view.InsertWeldmentTable(bool(use_anchor), float(x), float(y), int(anchor), cfg, tpl)
            if table is not None:
                return table
        except Exception as e:
            logger.debug(f"InsertWeldmentTable(cfg={cfg!r}) failed: {e}")
    return None


def sw_insert_hole_table(drawing, view, origin_obj, origin_sheet_xy, hole_items: list,
                         x: float, y: float, start_value: str = "A", template: str = "",
                         anchor: int = 2, use_anchor: bool = False):
    """Select datum origin (Mark 1) and hole edges (Mark 2) in `view`, then insert a Hole Table.

    `hole_items` is a list of `(entity_obj, (sheet_x_m, sheet_y_m))` pairs.
    """
    sw_clear_selection(drawing)
    try:
        drawing.ActivateView(str(view.Name))
    except Exception as e:
        logger.debug(f"ActivateView({view.Name}): {e}")

    sel_mgr = drawing.SelectionManager
    sd_origin = value(sel_mgr, "CreateSelectData")
    sd_origin.Mark = 1
    sd_holes = value(sel_mgr, "CreateSelectData")
    sd_holes.Mark = 2

    picked_origin = False
    if origin_obj is not None:
        try:
            picked_origin = bool(origin_obj.Select4(False, sd_origin))
        except Exception as e:
            logger.debug(f"Origin Select4: {e}")
    if not picked_origin and origin_sheet_xy is not None:
        try:
            picked_origin = bool(drawing.Extension.SelectByID2(
                "", "VERTEX", float(origin_sheet_xy[0]), float(origin_sheet_xy[1]), 0.0,
                False, 1, null_object(), 0))
        except Exception as e:
            logger.debug(f"Origin SelectByID2: {e}")
    if not picked_origin:
        sw_clear_selection(drawing)
        return None

    picked_holes = 0
    for obj, xy in hole_items:
        ok_sel = False
        if obj is not None:
            try:
                ok_sel = bool(obj.Select4(True, sd_holes))
            except Exception as e:
                logger.debug(f"Hole Select4: {e}")
        if not ok_sel and xy is not None:
            try:
                ok_sel = bool(drawing.Extension.SelectByID2(
                    "", "EDGE", float(xy[0]), float(xy[1]), 0.0, True, 2, null_object(), 0))
            except Exception as e:
                logger.debug(f"Hole SelectByID2: {e}")
        if ok_sel:
            picked_holes += 1

    if picked_holes == 0:
        sw_clear_selection(drawing)
        return None

    try:
        table = view.InsertHoleTable2(bool(use_anchor), float(x), float(y), int(anchor),
                                      str(start_value or "A"), str(template or ""))
    except Exception as e:
        logger.debug(f"InsertHoleTable2 failed: {e}")
        table = None
    sw_clear_selection(drawing)
    return table


def _set_math_point(pt, x: float, y: float) -> bool:
    """Rewrite an existing IMathPoint's ArrayData (IMathUtility.CreatePoint fails late-bound in pywin32)."""
    try:
        pt.ArrayData = win32com.client.VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [float(x), float(y), 0.0])
        return True
    except Exception as e:
        logger.debug(f"IMathPoint.ArrayData write failed: {e}")
        return False


def sw_insert_block(app, drawing, filepath: str, x: float, y: float, scale: float = 1.0, angle_deg: float = 0.0):
    """Insert an embedded sketch block (.SLDBLK) on the active sheet at (x, y) m.

    Always passes LinkedToFile=False so company PDM .SLDBLK files remain strictly read-only.
    Note: IMathUtility.CreatePoint fails late-bound in pywin32 (same COM quirk as CreateTransform),
    so we load via MakeSketchBlockFromFile(null_object(), ...) and reposition using the live
    IMathPoint from InstancePosition / InsertionPoint with rewritten ArrayData.
    """
    import os

    sw_clear_selection(drawing)
    try:
        drawing.EditSheet()
    except Exception:
        pass
    try:
        sheet_view = value(drawing, "GetFirstView")
        if sheet_view is not None:
            drawing.ActivateView(str(sheet_view.Name))
    except Exception as e:
        logger.debug(f"Activate sheet view for block: {e}")

    sm = drawing.SketchManager
    angle_rad = math.radians(float(angle_deg))
    block_def = None
    existing_before = 0

    try:
        block_def = sm.MakeSketchBlockFromFile(null_object(), str(filepath), False, float(scale), angle_rad)
    except Exception as e:
        logger.warning(f"MakeSketchBlockFromFile(null, {filepath}) raised: {e}")

    if block_def is None:
        # Block definition may already exist in the drawing template -> reuse it
        stem = os.path.splitext(os.path.basename(filepath))[0].lower()
        try:
            for existing in (value(sm, "GetSketchBlockDefinitions") or []):
                bname = str(value(existing, "GetName") or getattr(existing, "Name", "")).lower()
                if stem in bname or bname == stem:
                    block_def = existing
                    existing_before = len(list(value(existing, "GetInstances") or []))
                    break
        except Exception as e:
            logger.debug(f"Existing block lookup: {e}")

    if block_def is None:
        sw_clear_selection(drawing)
        return None

    try:
        instances = list(value(block_def, "GetInstances") or [])
        if len(instances) > existing_before:
            # MakeSketchBlockFromFile already placed an instance -> move it to (x, y)
            inst = instances[-1]
            pos = value(inst, "InstancePosition")
            if pos is not None and _set_math_point(pos, x, y):
                inst.InstancePosition = pos
            try:
                inst.Scale2 = float(scale)
            except Exception:
                pass
            try:
                inst.Angle = angle_rad
            except Exception:
                pass
        else:
            # Definition created without an instance -> get a live IMathPoint and insert an instance
            pt = value(block_def, "InsertionPoint")
            if pt is None and instances:
                pt = value(instances[0], "InstancePosition")
            if pt is not None:
                _set_math_point(pt, x, y)
            inst = sm.InsertSketchBlockInstance(block_def, pt if pt is not None else null_object(),
                                                float(scale), angle_rad)
            if inst is None:
                logger.warning(f"InsertSketchBlockInstance({filepath}) returned None")
                sw_clear_selection(drawing)
                return None
    except Exception as e:
        logger.warning(f"sw_insert_block reposition/insert ({filepath}) failed: {e}")
        sw_clear_selection(drawing)
        return None

    sw_clear_selection(drawing)
    return block_def


def sw_insert_note(drawing, text: str, x: float, y: float, view=None, attach_obj=None, height_m: float = None):
    """Insert a free-standing sheet note or a leader note attached to `attach_obj` in `view`."""
    sw_clear_selection(drawing)
    if view is not None and attach_obj is not None:
        try:
            drawing.ActivateView(str(view.Name))
            if not bool(view.SelectEntity(attach_obj, False)):
                sw_clear_selection(drawing)
                return None
        except Exception as e:
            logger.debug(f"Note attach selection failed: {e}")
            sw_clear_selection(drawing)
            return None
    try:
        note = drawing.InsertNote(str(text))
    except Exception as e:
        logger.debug(f"InsertNote failed: {e}")
        note = None
    if note is None:
        sw_clear_selection(drawing)
        return None
    try:
        ann = value(note, "GetAnnotation")
        if ann is not None:
            ann.SetPosition2(float(x), float(y), 0.0)
    except Exception as e:
        logger.debug(f"Note SetPosition2: {e}")
    if height_m is not None and height_m > 0:
        try:
            tf = note.GetTextFormat(0)
            if tf is not None:
                tf.CharHeight = float(height_m)
                note.SetTextFormat(0, False, tf)
        except Exception as e:
            logger.debug(f"Note text height: {e}")
    sw_clear_selection(drawing)
    return note
