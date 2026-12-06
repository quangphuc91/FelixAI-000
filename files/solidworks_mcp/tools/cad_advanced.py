"""M4C advanced CAD tools: 3D Sketch, Multi-Body Booleans, and Advanced 2D Sketch operations.

Tools in this module:
  - 3D Sketch (group='sketch'):  create_3d_sketch, draw_3d_line, draw_3d_polyline
  - 2D Sketch (group='sketch'):  offset_sketch_entities, convert_entities, mirror_sketch_entities
  - Multi-Body (group='features'): combine_bodies, delete_keep_bodies
"""

import logging
import math

from ..core.api import (doc_type, Err, geometry, model, ok, selecting, sketch as sk, sw, tool,
                        ToolError, units, value)

logger = logging.getLogger(__name__)
_BODY_OPS = sw.cad_advanced.BODY_OPS
_OFFSET_CAPS = sw.cad_advanced.OFFSET_CAPS
_OFFSET_CONSTR = sw.cad_advanced.OFFSET_CONSTRUCTION

_POINT_3D = {
    "type": "object",
    "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}},
    "required": ["x", "y", "z"],
}


def _finite_number(val, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
        raise ToolError(f"{label} must be a finite number", Err.INPUT)
    return float(val)


def _active_3d_sketch(doc):
    sketch = sk.active_sketch(doc)
    if not sw.cad_advanced.sw_is_3d_sketch(sketch):
        raise ToolError("The open sketch is a 2D sketch. Close it (close_sketch) and call create_3d_sketch first.",
                        Err.SKETCH)
    return sketch


def _active_2d_sketch(doc):
    sketch = sk.active_sketch(doc)
    if sw.cad_advanced.sw_is_3d_sketch(sketch):
        raise ToolError("The open sketch is a 3D sketch; this tool works on a 2D sketch.", Err.SKETCH)
    return sketch


def _body_map(doc) -> dict:
    """{lowercase_name: (exact_name, body_obj)} for every solid body in the part."""
    out = {}
    for body in geometry.solid_bodies(doc):
        try:
            name = str(value(body, "Name"))
            if name:
                out[name.lower()] = (name, body)
        except Exception:
            pass
    return out


# ---------------------------------------------------------------- 3D Sketch tools

@tool(
    group="sketch",
    description="Open a new 3D sketch in the active part (for 3D weldment frames with structural_member, routing paths, or 3D curves). Close it with close_sketch when done.",
    needs="part",
    clears_selection=True,
)
def create_3d_sketch(ctx):
    doc = ctx.doc
    model.require_closed_sketch(doc, "A sketch is already open. Close it first (close_sketch) before starting a 3D sketch.")
    sw.common.sw_clear_selection(doc)
    sw.cad_advanced.sw_insert_3d_sketch(doc)
    sketch = sk.open_sketch(doc)
    if sketch is None or not sw.cad_advanced.sw_is_3d_sketch(sketch):
        raise ToolError("SolidWorks could not open a 3D sketch.", Err.SKETCH)
    name = str(sketch.Name)
    return ok(f"Opened 3D sketch '{name}'. Draw segments with draw_3d_line / draw_3d_polyline, then close_sketch.",
              {"sketch": name, "is_3d": True})


@tool(
    group="sketch",
    description="Draw a straight 3D line segment between (x1, y1, z1) and (x2, y2, z2) inside an open 3D sketch (create_3d_sketch).",
    params={
        "x1": {"type": "number", "description": "Start X"},
        "y1": {"type": "number", "description": "Start Y"},
        "z1": {"type": "number", "description": "Start Z"},
        "x2": {"type": "number", "description": "End X"},
        "y2": {"type": "number", "description": "End Y"},
        "z2": {"type": "number", "description": "End Z"},
        "unit": {"type": "string", "description": "inch (default under AESI), ft, mm, cm or m"},
    },
    required=["x1", "y1", "z1", "x2", "y2", "z2"],
    needs="part",
)
def draw_3d_line(ctx, x1, y1, z1, x2, y2, z2, unit=None):
    doc = ctx.doc
    _active_3d_sketch(doc)
    p1_raw = (_finite_number(x1, "x1"), _finite_number(y1, "y1"), _finite_number(z1, "z1"))
    p2_raw = (_finite_number(x2, "x2"), _finite_number(y2, "y2"), _finite_number(z2, "z2"))
    p1 = tuple(ctx.to_m(v, unit) for v in p1_raw)
    p2 = tuple(ctx.to_m(v, unit) for v in p2_raw)
    length_m = math.dist(p1, p2)
    if length_m < 1e-7:
        raise ToolError("Start and end points are identical; a 3D line needs non-zero length.", Err.INPUT)
    seg = sw.cad_advanced.sw_3d_line(doc, p1, p2)
    if seg is None:
        raise ToolError("SolidWorks could not create the 3D line.", Err.SKETCH)
    unit_str = units.label(unit)
    length_u = round(ctx.from_m(length_m, unit), 4)
    return ok(f"3D line from {p1_raw} to {p2_raw} {unit_str} (length {length_u} {unit_str})",
              {"start": list(p1_raw), "end": list(p2_raw), "length": length_u, "unit": unit_str})


@tool(
    group="sketch",
    description="Draw a chain of connected 3D lines through `points` [{x, y, z}, ...] inside an open 3D sketch (create_3d_sketch). Set closed=true to connect the last point back to the first. Ideal for 3D structural frames used by structural_member.",
    params={
        "points": {"type": "array", "minItems": 2, "items": _POINT_3D,
                   "description": "Ordered 3D vertices [{x, y, z}, ...]"},
        "closed": {"type": "boolean", "default": False,
                   "description": "Connect the last point back to the first"},
        "unit": {"type": "string", "description": "inch (default under AESI), ft, mm, cm or m"},
    },
    required=["points"],
    needs="part",
)
def draw_3d_polyline(ctx, points, closed=False, unit=None):
    doc = ctx.doc
    _active_3d_sketch(doc)
    if not isinstance(points, list) or len(points) < 2:
        raise ToolError("points must be a list of at least 2 {x, y, z} coordinates", Err.INPUT)
    if not isinstance(closed, bool):
        raise ToolError("closed must be true or false", Err.INPUT)
    raw_pts = []
    for i, p in enumerate(points):
        if not isinstance(p, dict) or not all(k in p for k in ("x", "y", "z")):
            raise ToolError(f"points[{i}] must be {{x, y, z}}", Err.INPUT)
        raw_pts.append((_finite_number(p["x"], f"points[{i}].x"),
                        _finite_number(p["y"], f"points[{i}].y"),
                        _finite_number(p["z"], f"points[{i}].z")))
    pts_m = [tuple(ctx.to_m(v, unit) for v in pt) for pt in raw_pts]
    pairs = list(zip(pts_m, pts_m[1:]))
    if closed:
        if len(pts_m) < 3:
            raise ToolError("closed=true needs at least 3 points", Err.INPUT)
        pairs.append((pts_m[-1], pts_m[0]))
    for i, (a, b) in enumerate(pairs):
        if math.dist(a, b) < 1e-7:
            raise ToolError(f"Segment {i + 1} has zero length (consecutive points are identical).", Err.INPUT)

    made = 0
    total_m = 0.0
    for a, b in pairs:
        seg = sw.cad_advanced.sw_3d_line(doc, a, b)
        if seg is None:
            raise ToolError(f"SolidWorks stopped after creating {made} of {len(pairs)} 3D segments.", Err.SKETCH)
        made += 1
        total_m += math.dist(a, b)
    unit_str = units.label(unit)
    total_u = round(ctx.from_m(total_m, unit), 4)
    return ok(f"Drew {made} connected 3D line segment(s) (total length {total_u} {unit_str})",
              {"segments": made, "closed": closed, "total_length": total_u, "unit": unit_str})


# ---------------------------------------------------------------- Multi-Body Boolean tools

@tool(
    group="features",
    description="Combine multiple solid bodies in a multi-body part: 'add' (merge bodies into one), 'subtract' (cut tool_bodies out of main_body), or 'common' (keep only the overlapping volume). Use extrude_sketch(merge=false) to create separate bodies first.",
    params={
        "operation": {"type": "string", "enum": ["add", "subtract", "common"],
                      "description": "Boolean operation: add, subtract, or common"},
        "bodies": {"type": "array", "items": {"type": "string"},
                   "description": "Solid body names for 'add' or 'common' (default: all solid bodies in the part)"},
        "main_body": {"type": "string", "description": "Target body name for 'subtract' (required for subtract)"},
        "tool_bodies": {"type": "array", "items": {"type": "string"},
                        "description": "Body names to subtract from main_body (required for subtract)"},
    },
    required=["operation"],
    needs="part",
    clears_selection=True,
)
def combine_bodies(ctx, operation, bodies=None, main_body=None, tool_bodies=None):
    doc = ctx.doc
    model.require_closed_sketch(doc)
    op = str(operation or "").strip().lower()
    if op not in _BODY_OPS:
        raise ToolError(f"operation must be one of: {', '.join(_BODY_OPS)}", Err.INPUT)

    bmap = _body_map(doc)
    all_names = [name for name, _ in bmap.values()]
    if len(all_names) < 2:
        raise ToolError(f"combine_bodies needs at least 2 solid bodies (this part has {len(all_names)}: "
                        f"{', '.join(all_names) or 'none'}). Use extrude_sketch(merge=false) to create separate bodies.",
                        Err.FEATURE)

    def resolve_one(raw: str, label: str) -> str:
        hit = bmap.get(str(raw or "").strip().lower())
        if hit is None:
            raise ToolError(f"No solid body named '{raw}' ({label}). Solid bodies: {', '.join(all_names)}", Err.INPUT)
        return hit[0]

    main_name = None
    tools_resolved = []
    if op == "subtract":
        if not main_body or not tool_bodies:
            raise ToolError("subtract requires both main_body and tool_bodies.", Err.INPUT)
        main_name = resolve_one(main_body, "main_body")
        if not isinstance(tool_bodies, list) or not tool_bodies:
            raise ToolError("tool_bodies must be a non-empty list of solid body names.", Err.INPUT)
        for tb in tool_bodies:
            name = resolve_one(tb, "tool_bodies")
            if name == main_name:
                raise ToolError(f"'{name}' cannot be both main_body and in tool_bodies.", Err.INPUT)
            if name not in tools_resolved:
                tools_resolved.append(name)
    else:
        if bodies is None:
            tools_resolved = list(all_names)
        else:
            if not isinstance(bodies, list) or len(bodies) < 2:
                raise ToolError(f"{op} requires at least 2 body names in bodies.", Err.INPUT)
            for b in bodies:
                name = resolve_one(b, "bodies")
                if name not in tools_resolved:
                    tools_resolved.append(name)
            if len(tools_resolved) < 2:
                raise ToolError(f"{op} requires at least 2 distinct bodies.", Err.INPUT)

    vol_before = model.volume_mm3(doc)
    feat = sw.cad_advanced.sw_combine_bodies(doc, _BODY_OPS[op], main_name, tools_resolved)
    if feat is None:
        raise ToolError(f"SolidWorks could not combine bodies ({op}). Ensure the selected bodies intersect.", Err.FEATURE)
    model.rebuild(doc)
    if model.feature_error(feat):
        model.delete_feature(doc, feat)
        model.rebuild(doc)
        raise ToolError(f"Not created: combine ({op}) failed to rebuild (do the bodies overlap/touch?).", Err.FEATURE)

    after_names = [name for name, _ in _body_map(doc).values()]
    vol_after = model.volume_mm3(doc)
    data = {
        "feature_name": str(feat.Name),
        "operation": op,
        "solid_bodies": len(after_names),
        "body_names": after_names,
    }
    if main_name:
        data["main_body"] = main_name
        data["tool_bodies"] = tools_resolved
    else:
        data["bodies"] = tools_resolved
    if vol_before is not None and vol_after is not None:
        data["volume_change_mm3"] = round(vol_after - vol_before, 3)
    return ok(f"{feat.Name}: combined bodies ({op}); {len(after_names)} solid body(ies) remain", data)


@tool(
    group="features",
    description="Delete specified solid bodies (keep=false, default) or keep only specified solid bodies and delete all others (keep=true) using a parametric Delete/Keep Body feature.",
    params={
        "bodies": {"type": "array", "minItems": 1, "items": {"type": "string"},
                   "description": "Solid body names to delete (keep=false) or keep (keep=true)"},
        "keep": {"type": "boolean", "default": False,
                 "description": "false = delete the listed bodies; true = keep only the listed bodies"},
    },
    required=["bodies"],
    needs="part",
    clears_selection=True,
)
def delete_keep_bodies(ctx, bodies, keep=False):
    doc = ctx.doc
    model.require_closed_sketch(doc)
    if not isinstance(keep, bool):
        raise ToolError("keep must be true or false", Err.INPUT)
    if not isinstance(bodies, list) or not bodies:
        raise ToolError("bodies must be a non-empty list of solid body names.", Err.INPUT)
    bmap = _body_map(doc)
    all_names = [name for name, _ in bmap.values()]
    if not all_names:
        raise ToolError("The part has no solid bodies.", Err.FEATURE)

    resolved = []
    for raw in bodies:
        hit = bmap.get(str(raw or "").strip().lower())
        if hit is None:
            raise ToolError(f"No solid body named '{raw}'. Solid bodies: {', '.join(all_names)}", Err.INPUT)
        if hit[0] not in resolved:
            resolved.append(hit[0])
    if not keep and len(resolved) >= len(all_names):
        raise ToolError("Refused: deleting every solid body would leave the part empty.", Err.INPUT)

    feat = sw.cad_advanced.sw_delete_keep_bodies(doc, resolved, keep=keep)
    if feat is None:
        raise ToolError("SolidWorks could not create the Delete/Keep Body feature.", Err.FEATURE)
    model.rebuild(doc)
    if model.feature_error(feat):
        model.delete_feature(doc, feat)
        model.rebuild(doc)
        raise ToolError("Not created: Delete/Keep Body feature failed to rebuild.", Err.FEATURE)

    after_names = [name for name, _ in _body_map(doc).values()]
    action = "Kept" if keep else "Deleted"
    return ok(f"{feat.Name}: {action} {', '.join(resolved)}; {len(after_names)} solid body(ies) remain",
              {"feature_name": str(feat.Name), "keep": keep, "targets": resolved,
               "solid_bodies": len(after_names), "body_names": after_names})


# ---------------------------------------------------------------- Advanced 2D Sketch tools

@tool(
    group="sketch",
    description="Offset entities inside the active 2D sketch by `offset` (positive = outward/one side, negative = reverse side). Leave `entities` empty to offset all segments in the sketch.",
    params={
        "offset": {"type": "number", "description": "Offset distance (non-zero; negative flips direction)"},
        "entities": {"type": "array", "items": {"type": "integer"},
                     "description": "Optional sketch entity ids from list_sketch_entities (default: all segments in sketch)"},
        "both_directions": {"type": "boolean", "default": False, "description": "Offset both sides (bi-directional)"},
        "chain": {"type": "boolean", "default": True, "description": "Automatically follow connected chain"},
        "cap_ends": {"type": "string", "enum": ["none", "arc", "line"], "default": "none",
                     "description": "Cap ends when both_directions=true: none, arc, or line"},
        "make_construction": {"type": "string", "enum": ["none", "base", "offset", "both"], "default": "none",
                              "description": "Turn base geometry, offset geometry, or both into construction"},
        "add_dimensions": {"type": "boolean", "default": True, "description": "Add driving offset dimension"},
        "unit": {"type": "string", "description": "inch (default under AESI), ft, mm, cm or m"},
    },
    required=["offset"],
    needs="part_or_assembly",
)
def offset_sketch_entities(ctx, offset, entities=None, both_directions=False, chain=True, cap_ends="none",
                           make_construction="none", add_dimensions=True, unit=None):
    doc = ctx.doc
    sketch = _active_2d_sketch(doc)
    val = _finite_number(offset, "offset")
    if abs(val) < 1e-9:
        raise ToolError("offset must be non-zero.", Err.INPUT)
    offset_m = ctx.to_m(val, unit)
    cap_key = str(cap_ends or "none").strip().lower()
    if cap_key not in _OFFSET_CAPS:
        raise ToolError(f"cap_ends must be one of: {', '.join(_OFFSET_CAPS)}", Err.INPUT)
    constr_key = str(make_construction or "none").strip().lower()
    if constr_key not in _OFFSET_CONSTR:
        raise ToolError(f"make_construction must be one of: {', '.join(_OFFSET_CONSTR)}", Err.INPUT)

    segs = sk.segments(doc, sketch)
    if not segs:
        raise ToolError("The active sketch has no entities to offset.", Err.SKETCH)
    if entities is not None:
        if not isinstance(entities, list) or not entities:
            raise ToolError("entities must be a non-empty list of entity ids from list_sketch_entities.", Err.INPUT)
        chosen = []
        for eid in entities:
            idx = int(eid)
            if not 1 <= idx <= len(segs):
                raise ToolError(f"No sketch entity id {eid} (sketch has 1..{len(segs)}).", Err.INPUT)
            chosen.append(segs[idx - 1])
    else:
        chosen = list(segs)

    before = sk.count(doc, sketch)
    ok_off = sw.cad_advanced.sw_sketch_offset(
        doc, chosen, offset_m, both_directions=bool(both_directions), chain=bool(chain),
        cap_ends=_OFFSET_CAPS[cap_key], make_construction=_OFFSET_CONSTR[constr_key],
        add_dimensions=bool(add_dimensions),
    )
    after = sk.count(doc, sketch)
    if not ok_off or after <= before:
        raise ToolError("SolidWorks could not offset the selected sketch entities.", Err.SKETCH)
    unit_str = units.label(unit)
    data = {"offset": val, "unit": unit_str, "both_directions": bool(both_directions),
            "entities_before": before, "entities_after": after, "created": after - before}
    sk.new_entity_ids(doc, sketch, before, data)
    return ok(f"Offset sketch entities by {val} {unit_str}: created {after - before} new segment(s)", data)


@tool(
    group="sketch",
    description="Project existing model edges or faces onto the active 2D sketch (Convert Entities). Pick edges by `points`, or faces by `face_points` / `normal` (+x/-x/+y/-y/+z/-z).",
    params={
        "points": {"type": "array", "items": _POINT_3D, "description": "Model points on edges to project"},
        "face_points": {"type": "array", "items": _POINT_3D, "description": "Model points inside faces whose boundary edges to project"},
        "normal": {"type": "string", "enum": ["+x", "-x", "+y", "-y", "+z", "-z"],
                   "description": "Project all planar faces with this normal direction"},
        "chain": {"type": "boolean", "default": False, "description": "Follow tangent chain of edges"},
        "inner_loops": {"type": "boolean", "default": False, "description": "Also project inner hole loops of selected faces"},
        "tolerance": {"type": "number", "description": "Pick tolerance (default 0.5 mm)"},
        "unit": {"type": "string", "description": "inch (default under AESI), ft, mm, cm or m"},
    },
    needs="part",
)
def convert_entities(ctx, points=None, face_points=None, normal=None, chain=False, inner_loops=False,
                     tolerance=None, unit=None):
    doc = ctx.doc
    sketch = _active_2d_sketch(doc)
    if not points and not face_points and not normal:
        raise ToolError("Give points (on edges), face_points (on faces), or normal (+x/-x/+y/-y/+z/-z).", Err.INPUT)
    tol = selecting.tolerance_m(tolerance, unit)
    targets = []
    if points:
        all_edges = geometry.all_edges(doc)
        if not all_edges:
            raise ToolError("The part has no solid body edges to convert.", Err.SELECTION)
        for p in geometry.points_to_m(points, unit):
            dist, idx = min((geometry.distance_to(e, p), i) for i, e in enumerate(all_edges))
            if dist > tol:
                raise ToolError(f"No edge within pick tolerance of {geometry.point_in_unit(p, unit)}.", Err.SELECTION)
            targets.append(all_edges[idx])
    if face_points or normal:
        all_faces = geometry.all_faces(doc)
        if not all_faces:
            raise ToolError("The part has no solid body faces to convert.", Err.SELECTION)
        for p in geometry.points_to_m(face_points, unit):
            face, reason = geometry.face_at_point(all_faces, p, tol)
            if face is None:
                raise ToolError(f"Face point {geometry.point_in_unit(p, unit)}: {reason}", Err.SELECTION)
            targets.append(face)
        if normal:
            key = str(normal).strip().lower()
            if key not in selecting.DIRECTIONS:
                raise ToolError("normal must be +x, -x, +y, -y, +z or -z", Err.INPUT)
            wanted = selecting.DIRECTIONS[key]
            for f in all_faces:
                geo = geometry.face_geometry(f)
                if geo["type"] == "plane" and sum(a * b for a, b in zip(geo["normal"], wanted)) > 0.9999:
                    targets.append(f)
    if not targets:
        raise ToolError("No matching edges or faces found to convert.", Err.SELECTION)

    before = sk.count(doc, sketch)
    ok_conv = sw.cad_advanced.sw_convert_entities(doc, targets, chain=bool(chain), inner_loops=bool(inner_loops))
    after = sk.count(doc, sketch)
    if not ok_conv or after <= before:
        raise ToolError("SolidWorks could not convert the selected entities into the active sketch.", Err.SKETCH)
    data = {"converted_sources": len(targets), "entities_before": before, "entities_after": after,
            "created": after - before}
    sk.new_entity_ids(doc, sketch, before, data)
    return ok(f"Converted entities: created {after - before} sketch segment(s)", data)


@tool(
    group="sketch",
    description="Mirror sketch entities in the active 2D sketch about a centerline or line (`about` entity id from list_sketch_entities). Automatically adds symmetric relations.",
    params={
        "entities": {"type": "array", "minItems": 1, "items": {"type": "integer"},
                     "description": "Sketch entity ids to mirror (from list_sketch_entities)"},
        "about": {"type": "integer", "description": "Entity id of the centerline or straight line to mirror about"},
    },
    required=["entities", "about"],
    needs="part_or_assembly",
)
def mirror_sketch_entities(ctx, entities, about):
    doc = ctx.doc
    sketch = _active_2d_sketch(doc)
    if not isinstance(entities, list) or not entities:
        raise ToolError("entities must be a non-empty list of sketch entity ids.", Err.INPUT)
    if isinstance(about, bool) or not isinstance(about, int):
        raise ToolError("about must be an integer entity id of a centerline or line.", Err.INPUT)
    segs = sk.segments(doc, sketch)
    if not 1 <= about <= len(segs):
        raise ToolError(f"No sketch entity id {about} for mirror line (sketch has 1..{len(segs)}).", Err.INPUT)
    mirror_obj = segs[about - 1]
    if int(value(mirror_obj, "GetType")) != 0:
        raise ToolError(f"Entity {about} is not a straight line or centerline.", Err.INPUT)

    chosen = []
    for eid in entities:
        if isinstance(eid, bool) or not isinstance(eid, int) or not 1 <= eid <= len(segs):
            raise ToolError(f"Invalid sketch entity id {eid} (sketch has 1..{len(segs)}).", Err.INPUT)
        if eid == about:
            raise ToolError(f"Entity {eid} cannot be mirrored about itself.", Err.INPUT)
        chosen.append(segs[eid - 1])

    before = sk.count(doc, sketch)
    ok_mir = sw.cad_advanced.sw_sketch_mirror(doc, chosen, mirror_obj)
    after = sk.count(doc, sketch)
    if not ok_mir or after <= before:
        raise ToolError("SolidWorks could not mirror the selected sketch entities.", Err.SKETCH)
    data = {"mirrored_from": list(entities), "about": about, "entities_before": before, "entities_after": after,
            "created": after - before}
    sk.new_entity_ids(doc, sketch, before, data)
    return ok(f"Mirrored {len(chosen)} entity(ies) about entity {about}: created {after - before} segment(s)", data)
