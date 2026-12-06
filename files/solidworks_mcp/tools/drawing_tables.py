"""AESI / US-standard drawing tables, stamps, and notes.

Provides isolated tools for company drawing workflows:
  - add_revision_table   (uses C:\\AESI\\...\\AESI Rev Table.sldrevtbt)
  - add_weldment_cut_list (uses C:\\AESI\\...\\AESI Weldment Cut List.sldwldtbt)
  - add_hole_table       (uses C:\\AESI\\...\\hole table--sizes combined--letters.sldholtbt)
  - add_drawing_stamp    (embeds C:\\AESI\\...\\Drawing Stamps\\*.SLDBLK read-only)
  - add_drawing_note     (free-standing sheet note or view leader note)
"""

import logging
import math
import os

from ..core.api import drawing as dwg, Err, ok, standards, sw, tool, ToolError, units, value

logger = logging.getLogger(__name__)
_mm = dwg.to_mm
_REV_SHAPES = sw.drawing_tables.REV_SHAPES


def _resolve_template(app, explicit: str, kind: str) -> str:
    if explicit is not None and str(explicit).strip():
        path = os.path.abspath(str(explicit).strip())
        if not os.path.isfile(path):
            raise ToolError(f"Template not found: {path}", Err.NOT_FOUND)
        return path
    return standards.find_table_template(app, kind) or ""


@tool(
    group="drawing",
    description="Add a revision table to the active drawing sheet using the AESI company template (C:\\AESI\\...\\AESI Rev Table.sldrevtbt) when available. Optionally appends an initial revision row (e.g. revision='A', description='INITIAL RELEASE'). Anchored at the top-right corner unless x_sheet / y_sheet are given.",
    params={
        "revision": {"type": "string", "description": "Optional revision letter/number to append right away, e.g. 'A' or '0'"},
        "description": {"type": "string", "description": "Optional description text written to the new revision row's DESCRIPTION column"},
        "shape": {"type": "string", "enum": ["triangle", "circle", "square", "hexagon"], "default": "triangle",
                  "description": "Revision symbol shape (default: triangle, standard ANSI/ASME)"},
        "x_sheet": {"type": "number", "description": "Top-right corner X from left sheet edge (in unit, mm by default)"},
        "y_sheet": {"type": "number", "description": "Top-right corner Y from bottom sheet edge (in unit, mm by default)"},
        "template": {"type": "string", "description": "Optional explicit .sldrevtbt template path"},
        "unit": {"type": "string", "description": "Unit of x_sheet / y_sheet (mm by default, or inch, cm, m, ft)"},
    },
    needs="drawing",
)
def add_revision_table(ctx, revision=None, description=None, shape="triangle", x_sheet=None, y_sheet=None,
                       template=None, unit=None):
    x_sheet = _mm(x_sheet, unit)
    y_sheet = _mm(y_sheet, unit)
    drawing = ctx.doc
    shape_key = str(shape or "triangle").strip().lower()
    if shape_key not in _REV_SHAPES:
        raise ToolError(f"shape must be one of: {', '.join(_REV_SHAPES)}", Err.INPUT)
    tpl = _resolve_template(ctx.app, template, "revision")

    existing = sw.drawing_tables.sw_sheet_tables_by_type(drawing, sw.drawing_tables.TABLE_REVISION)
    created = not bool(existing)
    if existing:
        table = existing[0]
    else:
        width, height, _ = dwg.sheet_size(drawing)
        place = dwg.sheet_place(drawing, x_sheet, y_sheet, (width - 0.012, height - 0.012))
        table = sw.drawing_tables.sw_insert_revision_table(
            drawing, place[0], place[1], template=tpl, shape=_REV_SHAPES[shape_key], anchor=2
        )
        if table is None:
            raise ToolError("SolidWorks could not insert the revision table.", Err.FEATURE)

    added_rev = None
    if revision is not None and str(revision).strip():
        rev_text = str(revision).strip()
        rev_id = sw.drawing_tables.sw_add_revision_row(table, rev_text)
        if rev_id >= 0:
            added_rev = rev_text
            if description is not None and str(description).strip():
                rows_now = dwg.table_rows(table)
                if rows_now:
                    header = [h.strip().upper() for h in rows_now[0]]
                    desc_col = next((i for i, h in enumerate(header) if "DESC" in h), None)
                    if desc_col is not None and len(rows_now) >= 2:
                        try:
                            sw.drawing.sw_set_cell(table, len(rows_now) - 1, desc_col, str(description).strip())
                        except Exception as e:
                            logger.debug(f"Could not write revision description: {e}")

    sw.drawing.sw_finish(drawing)
    rows = dwg.table_rows(table)
    data = {"created": created, "shape": shape_key,
            "header": rows[0] if rows else [], "rows": rows[1:] if len(rows) > 1 else []}
    if tpl and created:
        data["template"] = os.path.basename(tpl)
    if added_rev:
        data["revision_added"] = added_rev
    box = dwg.table_box(table)
    if box:
        data["on_sheet_mm"] = [round(v * 1000, 1) for v in box]
        hits = dwg.overlaps(box, dwg.view_boxes(drawing))
        if hits:
            data["overlaps"] = hits
    action = "Added revision table" if created else "Updated existing revision table"
    msg = f"{action} ({len(data['rows'])} row(s))" + (f" using {data['template']}" if data.get("template") else "")
    if data.get("overlaps"):
        msg += f". WARNING: it overlaps {', '.join(data['overlaps'])} - give x_sheet / y_sheet"
    return ok(msg, data)


@tool(
    group="drawing",
    description="Add a weldment cut list table to a drawing of a weldment part using the AESI company template (C:\\AESI\\...\\AESI Weldment Cut List.sldwldtbt) when available. Returns the table header and cut-list rows.",
    params={
        "view": {"type": "string", "description": "Name of a view showing the weldment part (default: first part view)"},
        "x_sheet": {"type": "number", "description": "Top-right corner X from left sheet edge (in unit, mm by default)"},
        "y_sheet": {"type": "number", "description": "Top-right corner Y from bottom sheet edge (in unit, mm by default)"},
        "template": {"type": "string", "description": "Optional explicit .sldwldtbt template path"},
        "unit": {"type": "string", "description": "Unit of x_sheet / y_sheet (mm by default, or inch, cm, m, ft)"},
    },
    needs="drawing",
)
def add_weldment_cut_list(ctx, view=None, x_sheet=None, y_sheet=None, template=None, unit=None):
    x_sheet = _mm(x_sheet, unit)
    y_sheet = _mm(y_sheet, unit)
    drawing = ctx.doc
    tpl = _resolve_template(ctx.app, template, "cut_list")

    if sw.drawing_tables.sw_sheet_tables_by_type(drawing, sw.drawing_tables.TABLE_WELDMENT_CUT_LIST):
        raise ToolError("The active sheet already has a weldment cut list table.", Err.INPUT)

    if view is not None and not (isinstance(view, str) and not view.strip()):
        target = dwg.find_view(drawing, view, "add_weldment_cut_list")
        if dwg.view_model(target)[1] != 1:
            raise ToolError(f"{target.Name} does not show a part. add_weldment_cut_list needs a weldment part view.",
                            Err.INPUT)
    else:
        part_views = [v for v in dwg.views(drawing) if dwg.view_model(v)[1] == 1]
        if not part_views:
            raise ToolError("This sheet has no part view for a weldment cut list.", Err.INPUT)
        target = part_views[0]

    width, height, _ = dwg.sheet_size(drawing)
    place = dwg.sheet_place(drawing, x_sheet, y_sheet, (width - 0.012, height - 0.012))
    configuration = ""
    try:
        configuration = str(target.ReferencedConfiguration or "")
    except Exception:
        pass
    part_doc, _, _ = dwg.view_model(target)
    extra_configs = []
    if part_doc is not None:
        try:
            sw.weldments.sw_update_cut_list(part_doc)
        except Exception:
            pass
        try:
            extra_configs = [str(c) for c in (value(part_doc, "GetConfigurationNames") or [])]
        except Exception:
            pass
    table = sw.drawing_tables.sw_insert_weldment_table(
        target, place[0], place[1], configuration=configuration, template=tpl, anchor=2,
        extra_configs=extra_configs,
    )
    sw.drawing.sw_finish(drawing)
    if table is None:
        raise ToolError(f"SolidWorks could not insert a weldment cut list for {target.Name} "
                        f"(is the part a weldment with a cut list?).", Err.FEATURE)

    rows = dwg.table_rows(table)
    data = {"view": str(target.Name), "header": rows[0] if rows else [], "rows": rows[1:] if len(rows) > 1 else [],
            "items": max(len(rows) - 1, 0)}
    if tpl:
        data["template"] = os.path.basename(tpl)
    box = dwg.table_box(table)
    if box:
        data["on_sheet_mm"] = [round(v * 1000, 1) for v in box]
        hits = dwg.overlaps(box, dwg.view_boxes(drawing))
        if hits:
            data["overlaps"] = hits
    msg = f"Added weldment cut list ({data['items']} item(s)) from {target.Name}"
    if data.get("overlaps"):
        msg += f". WARNING: it overlaps {', '.join(data['overlaps'])} - give x_sheet / y_sheet"
    return ok(msg, data)


@tool(
    group="drawing",
    description="Add a hole table to a drawing view using the AESI company template (C:\\AESI\\...\\hole table--sizes combined--letters.sldholtbt) when available. Picks a datum origin point (origin_point id like 'P1' from list_drawing_views, or the bottom-left vertex automatically) and indexes circular hole edges in the view (all circular edges by default, or specific edge ids in holes).",
    params={
        "view": {"type": "string", "description": "Name of the drawing view containing holes"},
        "origin_point": {"type": "string", "description": "Point id from list_drawing_views(view=...) for the (0,0) datum origin, e.g. 'P1' (default: lower-left vertex of the view)"},
        "holes": {"type": "array", "items": {"type": "string"},
                  "description": "Optional list of circular edge ids (e.g. ['E5', 'E6']); default: every circular edge in the view"},
        "start_value": {"type": "string", "default": "A", "description": "Starting tag ('A' for letters or '1' for numbers)"},
        "x_sheet": {"type": "number", "description": "Top-right corner X from left sheet edge (in unit, mm by default)"},
        "y_sheet": {"type": "number", "description": "Top-right corner Y from bottom sheet edge (in unit, mm by default)"},
        "template": {"type": "string", "description": "Optional explicit .sldholtbt template path"},
        "unit": {"type": "string", "description": "Unit of x_sheet / y_sheet (mm by default, or inch, cm, m, ft)"},
    },
    required=["view"],
    needs="drawing",
)
def add_hole_table(ctx, view, origin_point=None, holes=None, start_value="A", x_sheet=None, y_sheet=None,
                   template=None, unit=None):
    x_sheet = _mm(x_sheet, unit)
    y_sheet = _mm(y_sheet, unit)
    drawing = ctx.doc
    tpl = _resolve_template(ctx.app, template, "hole")
    target = dwg.find_view(drawing, view, "add_hole_table")

    edges, points = dwg.view_entities(target)
    if not points:
        raise ToolError(f"{target.Name} has no visible vertices to use as a hole table datum origin.", Err.INPUT)

    if origin_point is not None and str(origin_point).strip():
        key = str(origin_point).strip().upper()
        origin_row = next((p for p in points if p["id"] == key), None)
        if origin_row is None:
            raise ToolError(f"No point '{origin_point}' in {target.Name}. Points: {', '.join(p['id'] for p in points[:20])}",
                            Err.INPUT)
    else:
        # Default datum origin: lower-leftmost vertex in view coordinates
        origin_row = min(points, key=lambda p: (round(p["at"][1], 5), round(p["at"][0], 5)))

    circles = [e for e in edges if e["kind"] == "circle"]
    if holes is not None:
        if not isinstance(holes, list) or not holes:
            raise ToolError("holes must be a non-empty list of circular edge ids, e.g. ['E5']", Err.INPUT)
        by_id = {e["id"]: e for e in edges}
        chosen_holes = []
        for h in holes:
            k = str(h).strip().upper()
            if k not in by_id:
                raise ToolError(f"No edge '{h}' in {target.Name}.", Err.INPUT)
            chosen_holes.append(by_id[k])
    else:
        chosen_holes = circles
    if not chosen_holes:
        raise ToolError(f"{target.Name} has no circular hole edges visible for a hole table.", Err.INPUT)

    frame = dwg.view_frame(target)
    origin_xy = dwg.view_to_sheet(frame, *origin_row["at"])
    hole_items = []
    for e in chosen_holes:
        if e["kind"] == "circle":
            # A point on the circle rim (center + radius in +x) for SelectByID2 fallback
            pt_v = (e["center"][0] + e["radius"], e["center"][1])
        else:
            pt_v = ((e["start"][0] + e["end"][0]) / 2.0, (e["start"][1] + e["end"][1]) / 2.0)
        hole_items.append((e["_obj"], dwg.view_to_sheet(frame, *pt_v)))

    width, height, _ = dwg.sheet_size(drawing)
    place = dwg.sheet_place(drawing, x_sheet, y_sheet, (width - 0.012, height - 0.012))
    tag_start = str(start_value or "A").strip().upper() or "A"

    table = sw.drawing_tables.sw_insert_hole_table(
        drawing, target, origin_row["_obj"], origin_xy, hole_items,
        place[0], place[1], start_value=tag_start, template=tpl, anchor=2,
    )
    sw.drawing.sw_finish(drawing)
    if table is None:
        raise ToolError(f"SolidWorks could not insert a hole table on {target.Name}.", Err.FEATURE)

    rows = dwg.table_rows(table)
    data = {"view": str(target.Name), "origin_point": origin_row["id"], "holes_selected": len(chosen_holes),
            "header": rows[0] if rows else [], "rows": rows[1:] if len(rows) > 1 else [],
            "entries": max(len(rows) - 1, 0)}
    if tpl:
        data["template"] = os.path.basename(tpl)
    box = dwg.table_box(table)
    if box:
        data["on_sheet_mm"] = [round(v * 1000, 1) for v in box]
        hits = dwg.overlaps(box, dwg.view_boxes(drawing))
        if hits:
            data["overlaps"] = hits
    msg = f"Added hole table ({data['entries']} row(s)) on {target.Name} from origin {origin_row['id']}"
    if data.get("overlaps"):
        msg += f". WARNING: it overlaps {', '.join(data['overlaps'])} - give x_sheet / y_sheet"
    return ok(msg, data)


@tool(
    group="drawing",
    description="Place an AESI drawing stamp block (.SLDBLK, e.g. 'CONFIDENTIAL' or 'CUSTOMER APPROVAL') from C:\\AESI\\...\\Drawing Stamps onto the active drawing sheet as an embedded copy (never modifies the PDM block file).",
    params={
        "name": {"type": "string", "description": "Stamp name (e.g. 'CONFIDENTIAL', 'CUSTOMER APPROVAL') or full .SLDBLK file path"},
        "x_sheet": {"type": "number", "description": "Insertion X from left sheet edge (in unit, mm by default; default: sheet centre-top)"},
        "y_sheet": {"type": "number", "description": "Insertion Y from bottom sheet edge (in unit, mm by default)"},
        "scale": {"type": "number", "default": 1.0, "description": "Block scale factor (default 1.0)"},
        "angle_deg": {"type": "number", "default": 0.0, "description": "Rotation angle in degrees (default 0)"},
        "unit": {"type": "string", "description": "Unit of x_sheet / y_sheet (mm by default, or inch, cm, m, ft)"},
    },
    required=["name"],
    needs="drawing",
)
def add_drawing_stamp(ctx, name, x_sheet=None, y_sheet=None, scale=1.0, angle_deg=0.0, unit=None):
    x_sheet = _mm(x_sheet, unit)
    y_sheet = _mm(y_sheet, unit)
    drawing = ctx.doc
    raw_name = str(name or "").strip()
    if not raw_name:
        avail = standards.list_stamps(ctx.app)
        raise ToolError(f"Give a stamp name. Available stamps: {', '.join(avail) or 'none'}", Err.INPUT)
    if os.path.isfile(raw_name):
        stamp_path = os.path.abspath(raw_name)
    else:
        stamp_path = standards.find_stamp(ctx.app, raw_name)
    if not stamp_path:
        avail = standards.list_stamps(ctx.app)
        raise ToolError(f"No drawing stamp matching '{raw_name}'. Available stamps: {', '.join(avail) or 'none'}",
                        Err.NOT_FOUND)
    scale_val = dwg.number(scale, "scale", 1e-4, 1000.0)
    angle_val = dwg.number(angle_deg, "angle_deg", -360.0, 360.0)

    width, height, _ = dwg.sheet_size(drawing)
    place = dwg.sheet_place(drawing, x_sheet, y_sheet, (width * 0.5, height - 0.04))
    block_def = sw.drawing_tables.sw_insert_block(
        ctx.app, drawing, stamp_path, place[0], place[1], scale=scale_val, angle_deg=angle_val
    )
    sw.drawing.sw_finish(drawing)
    if block_def is None:
        raise ToolError(f"SolidWorks could not insert drawing stamp '{os.path.basename(stamp_path)}'.", Err.FEATURE)

    data = {"stamp": os.path.splitext(os.path.basename(stamp_path))[0],
            "file": os.path.basename(stamp_path),
            "at_sheet_mm": [round(place[0] * 1000, 1), round(place[1] * 1000, 1)],
            "scale": scale_val, "angle_deg": angle_val}
    return ok(f"Inserted drawing stamp '{data['stamp']}' at ({data['at_sheet_mm'][0]}, {data['at_sheet_mm'][1]}) mm",
              data)


@tool(
    group="drawing",
    description="Add a text note to the active drawing sheet, or attach a leader note to a visible edge/point of a drawing view (e.g. 'BREAK ALL SHARP EDGES .015 MAX', 'DEBURR ALL EDGES', callout notes).",
    params={
        "text": {"type": "string", "description": "Note text (supports multi-line text with \\n)"},
        "x_sheet": {"type": "number", "description": "Note X position from left sheet edge (in unit, mm by default)"},
        "y_sheet": {"type": "number", "description": "Note Y position from bottom sheet edge (in unit, mm by default)"},
        "view": {"type": "string", "description": "Optional view name when attaching a leader note to an edge or point"},
        "attach_to": {"type": "string", "description": "Optional edge or point id in `view` (e.g. 'E1' or 'P1') to attach a leader"},
        "height": {"type": "number", "description": "Optional text height (in unit, mm by default; e.g. 3.5 mm or 0.125 inch)"},
        "unit": {"type": "string", "description": "Unit of x_sheet, y_sheet and height (mm by default, or inch, cm, m, ft)"},
    },
    required=["text"],
    needs="drawing",
)
def add_drawing_note(ctx, text, x_sheet=None, y_sheet=None, view=None, attach_to=None, height=None, unit=None):
    x_sheet = _mm(x_sheet, unit)
    y_sheet = _mm(y_sheet, unit)
    height_mm = _mm(height, unit)
    drawing = ctx.doc
    note_text = str(text or "")
    if not note_text.strip():
        raise ToolError("Note text must not be empty.", Err.INPUT)

    height_m = None
    if height_mm is not None:
        height_m = dwg.number(height_mm, "height", 0.5, 200.0) / 1000.0

    target = attach_obj = None
    if attach_to is not None and str(attach_to).strip():
        if view is None or not str(view).strip():
            raise ToolError("attach_to requires view (the name of the drawing view).", Err.INPUT)
        target = dwg.find_view(drawing, view, "add_drawing_note")
        edges, points = dwg.view_entities(target)
        lookup = {row["id"]: row for row in edges}
        lookup.update({row["id"]: row for row in points})
        key = str(attach_to).strip().upper()
        if key not in lookup:
            raise ToolError(f"No edge or point '{attach_to}' in {target.Name}.", Err.INPUT)
        attach_obj = lookup[key]["_obj"]

    width, height_s, _ = dwg.sheet_size(drawing)
    if target is not None:
        outline = [float(v) for v in value(target, "GetOutline")]
        default_place = (min(outline[2] + 0.015, width - 0.03), min(outline[3] + 0.010, height_s - 0.02))
    else:
        default_place = (0.025, height_s - 0.030)
    place = dwg.sheet_place(drawing, x_sheet, y_sheet, default_place)

    note = sw.drawing_tables.sw_insert_note(
        drawing, note_text, place[0], place[1], view=target, attach_obj=attach_obj, height_m=height_m
    )
    sw.drawing.sw_finish(drawing)
    if note is None:
        raise ToolError("SolidWorks could not insert the drawing note.", Err.FEATURE)

    data = {"text": note_text, "at_sheet_mm": [round(place[0] * 1000, 1), round(place[1] * 1000, 1)]}
    if target is not None:
        data["view"] = str(target.Name)
        data["attached_to"] = str(attach_to).strip().upper()
    return ok(f"Added drawing note at ({data['at_sheet_mm'][0]}, {data['at_sheet_mm'][1]}) mm", data)
