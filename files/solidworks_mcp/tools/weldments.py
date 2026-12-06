"""Weldments: structural members from the installed profile library, and the cut list."""

import logging
import math
import os
import re

from ..core.api import Err, geometry, library, model, ok, sketch as sk, standards as stdlib, sw, tool, ToolError, units, value

logger = logging.getLogger(__name__)

CORNERS = {"miter": 1, "butt1": 2, "butt2": 3, "none": 0}         # swSolidworksWeldmentEndCondOptions_e


def _profile_roots(app=None) -> list:
    """Weldment profile folders: company PDM (C:\\AESI\\Weldment Profiles / SW File Locations) first, then built-in."""
    roots = list(stdlib.weldment_profile_roots(app))
    seen = {os.path.normpath(r).lower() for r in roots}
    builtin = library.find_library(app, "weldment profiles")
    if builtin and os.path.normpath(builtin).lower() not in seen:
        roots.append(builtin)
    return roots


def _profile_root(app=None):
    """Primary weldment profile folder, or None."""
    roots = _profile_roots(app)
    return roots[0] if roots else None


def _choices(folder, ext=None) -> list:
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    if ext:
        return [os.path.splitext(n)[0] for n in names if n.lower().endswith(ext)]
    return [n for n in names if os.path.isdir(os.path.join(folder, n))]


def _match(wanted, names):
    return {n.lower(): n for n in names}.get(str(wanted or "").strip().lower())


def _resolve_profile(app, standard: str, kind_name: str, size: str) -> tuple:
    """Resolve (standard, type, size) across company PDM + built-in weldment profile libraries.

    Supports both:
      - 3-level per-size folder layout (AESI: <root>/<std>/<type>/<size>.SLDLFP, config_name="")
      - 2-level configured file layout (SOLIDWORKS built-in: <root>/<std>/<type>.sldlfp, config_name=size)
    Returns (std_name, type_name, size_label, sldlfp_path, config_name).
    """
    roots = _profile_roots(app)
    if not roots:
        raise ToolError("No weldment profile library was found (checked C:\\AESI\\Weldment Profiles, "
                        "SOLIDWORKS File Locations, and ProgramData\\SOLIDWORKS).", Err.NOT_FOUND)
    all_standards = []
    std_folders = []
    for root in roots:
        for s in _choices(root):
            if s.lower() not in {x.lower() for x in all_standards}:
                all_standards.append(s)
            if s.lower() == str(standard or "").strip().lower():
                std_folders.append((s, os.path.join(root, s)))
    if not std_folders:
        raise ToolError(f"No profile standard '{standard}'. Standards: {', '.join(all_standards)}", Err.INPUT)

    all_types = []
    matched_type = None
    for std_label, std_dir in std_folders:
        dir_types = _choices(std_dir)                  # 3-level: <std>/<type>/<size>.sldlfp
        file_types = _choices(std_dir, ".sldlfp")      # 2-level: <std>/<type>.sldlfp
        for t in dir_types + file_types:
            if t.lower() not in {x.lower() for x in all_types}:
                all_types.append(t)
        if matched_type is None:
            hit_dir = _match(kind_name, dir_types)
            if hit_dir is not None:
                matched_type = ("dir", std_label, hit_dir, os.path.join(std_dir, hit_dir))
            else:
                hit_file = _match(kind_name, file_types)
                if hit_file is not None:
                    # Find actual filename preserving case (.sldlfp vs .SLDLFP)
                    actual = next(n for n in os.listdir(std_dir)
                                  if n.lower() == (hit_file + ".sldlfp").lower())
                    matched_type = ("file", std_label, hit_file, os.path.join(std_dir, actual))
    if matched_type is None:
        raise ToolError(f"No profile type '{kind_name}' in {std_folders[0][0]}. Types: {', '.join(all_types[:60])}",
                        Err.INPUT)

    layout_kind, std_label, type_label, target_path = matched_type
    if layout_kind == "dir":
        sizes = _choices(target_path, ".sldlfp")
        chosen = (_match(size, sizes)
                  or _match(str(size).replace(" ", ""), sizes)
                  or _match(str(size).replace(" ", "").replace("x", " x "), sizes))
        if chosen is None:
            raise ToolError(f"No size '{size}' for {std_label} {type_label}. Sizes: {', '.join(sizes[:60])}",
                            Err.INPUT)
        actual = next(n for n in os.listdir(target_path) if n.lower() == (chosen + ".sldlfp").lower())
        return std_label, type_label, chosen, os.path.join(target_path, actual), ""

    sizes = sw.weldments.sw_profile_sizes(app, target_path)
    chosen = _match(size, sizes) or _match(str(size).replace(" ", "").replace("x", " x "), sizes)
    if chosen is None:
        raise ToolError(f"No size '{size}' for {std_label} {type_label}. Sizes: {', '.join(sizes[:60])}", Err.INPUT)
    return std_label, type_label, chosen, target_path, chosen


@tool(
    group="features",
    description="Make weldment structural members along the lines and arcs of a sketch, from the installed profile library: standard (e.g. iso, ansi, DIN), type (e.g. square tube) and size (e.g. 20 x 20 x 2). corner decides how members meet: miter, butt1, butt2 or none; butt1 / butt2 give SolidWorks' pinwheel: each member runs through at one end and stops at the other, so every member is exactly as long as its path (the butt joint as built, nothing to trim). An unknown standard, type or size is refused with the list of choices. Returns the feature, the bodies and their lengths.",
    params={"sketch": {"type": "string", "description": "Name of the sketch whose segments are the member paths"},
            "standard": {"type": "string", "description": "Profile standard folder, e.g. iso"},
            "type": {"type": "string", "description": "Profile type, e.g. square tube"},
            "size": {"type": "string", "description": "Profile size, e.g. 20 x 20 x 2"},
            "corner": {"type": "string", "enum": list(CORNERS), "default": "miter", "description": "Corner treatment"}},
    required=['sketch', 'type', 'size', 'standard'],
    needs="part",
    clears_selection=True,
    timeout=300,
)
def structural_member(ctx, sketch, type, size, standard, corner="miter"):
    doc = ctx.doc
    model.require_closed_sketch(doc)
    corner_key = str(corner or "miter").strip().lower()
    if corner_key not in CORNERS:
        raise ToolError(f"corner must be one of: {', '.join(CORNERS)}", Err.INPUT)
    std, kind, chosen, path, config_name = _resolve_profile(ctx.app, standard, type, size)
    names = model.sketch_names(doc, include_3d=True)
    name = model.match_name(sketch, names)
    if name is None:
        raise ToolError(f"No sketch named '{sketch}'. Sketches: {', '.join(names) or 'none'}", Err.INPUT)
    sketch_feat = doc.FeatureByName(name)
    is_3d = str(value(sketch_feat, "GetTypeName2")) == "3DProfileFeature"
    if not is_3d:
        sk.require_defined(doc, name)
    users = model.sketch_users(doc, name)
    if users:
        raise ToolError(f"{name} is already used by {', '.join(users)}. Draw the member paths in a new sketch.",
                        Err.INPUT)
    segments = [s for s in (value(value(doc.FeatureByName(name), "GetSpecificFeature2"), "GetSketchSegments") or [])
                if not bool(value(s, "ConstructionGeometry")) and int(value(s, "GetType")) in (0, 1)]
    if not segments:
        raise ToolError(f"{name} has no lines or arcs to put members on.", Err.INPUT)
    known = [row[0] for row in model.tree_features(doc)]
    bodies_before = model.solid_body_count(doc)
    feat = None
    was_open = ctx.app.GetOpenDocumentByName(path) is not None
    try:
        sw.weldments.sw_weldment_feature(doc)              # the Weldment feature makes the cut list
        feat = sw.weldments.sw_structural_member(doc, segments, path, config_name, CORNERS[corner_key])
    except Exception as e:
        logger.debug(f"Structural member: {e}")
    finally:
        sw.weldments.sw_close_if_opened(ctx.app, path, was_open)
    model.rebuild(doc)
    problem = None if feat is not None else "SolidWorks made no structural member"
    if problem is None:
        errors = [p for p in model.rebuild_errors(doc) if p["feature"] not in known]
        if errors:
            problem = f"{errors[0]['feature']} fails to rebuild"
    if problem is None and model.solid_body_count(doc) <= bodies_before:
        problem = "no member body was made"
    if problem:
        model.remove_new_features(doc, known)
        model.rebuild(doc)
        raise ToolError(f"Not created: {problem}.", Err.FEATURE)
    sw.weldments.sw_update_cut_list(doc)
    rows = []
    for body in geometry.solid_bodies(doc)[bodies_before:]:
        box = [float(v) * 1000 for v in value(body, "GetBodyBox")]
        rows.append({"name": str(value(body, "Name")), "box_mm": sorted([round(box[i + 3] - box[i], 3) for i in range(3)],
                                                                     reverse=True)})
    data = {"feature": str(feat.Name), "sketch": name, "standard": std, "type": kind, "size": chosen,
            "corner": corner_key, "members": len(rows), "bodies": rows, "volume_mm3": model.volume_mm3(doc)}
    pinwheel = ""
    if corner_key in ("butt1", "butt2"):
        data["corner_layout"] = "pinwheel"
        pinwheel = ("; butt corners are SolidWorks' pinwheel: each member runs through at one end and stops at the "
                    "other, so every member is exactly as long as its path (the butt joint as built, nothing to trim)")
    return ok(f"{feat.Name}: {len(rows)} {kind} {chosen} member(s) on {name}, corners {corner_key}{pinwheel}", data)


# swLengthUnit_e -> metres: the unit a cut list's LENGTH text is in
_DOC_UNIT_M = {0: 0.001, 1: 0.01, 2: 1.0, 3: 0.0254, 4: 0.3048}


def _member_length_m(body, hint_m=None):
    """A member's length along itself, tip to tip: its vertices projected on its axis. The axis is one of the
    directions its straight edges and cylindrical faces run in: the one whose length comes closest to SolidWorks'
    own LENGTH for the item (hint_m; rounded, so only used to choose), else the direction with the most straight
    edge length (a short wide tube's profile edges can be longer than the tube). A bounding box is right only for a
    member along a model axis; it is the last resort here."""
    groups = []                                             # [direction, total straight edge length]

    def add(d, weight):
        n = math.sqrt(sum(c * c for c in d)) or 1.0
        d = [c / n for c in d]
        for g in groups:
            if abs(sum(a * b for a, b in zip(g[0], d))) > 0.9999:
                g[1] += weight
                return
        groups.append([d, weight])

    ends = []                                               # every edge's two ends: the body's vertices
    for edge in list(value(body, "GetEdges") or []):
        # one read per edge: its ends and parameter range. A straight edge's parameter is its length; an arc's is
        # its angle in radians, which equals its chord only for a radius of 1 m or more (no profile has one)
        try:
            params = [float(v) for v in value(edge, "GetCurveParams2")]
        except Exception:
            continue
        a, b = params[0:3], params[3:6]
        ends += [a, b]
        chord = math.dist(a, b)
        if chord > 0 and abs(abs(params[7] - params[6]) - chord) <= 1e-9 * max(1.0, chord):
            add([b[i] - a[i] for i in range(3)], chord)
    if not groups:                                          # no straight edge: a pipe's axis
        for face in list(value(body, "GetFaces") or []):
            try:
                surface = value(face, "GetSurface")
                if value(surface, "IsCylinder"):
                    add([float(v) for v in list(value(surface, "CylinderParams"))[3:6]], 0.0)
            except Exception:
                continue
    if not groups:
        box = [float(v) for v in value(body, "GetBodyBox")]
        return max(box[i + 3] - box[i] for i in range(3))

    def extent(d):
        # the body's extreme points both ways (exact, also for a pipe, whose round edges have no vertices); its
        # vertices when SolidWorks gives no extreme point
        far, near = sw.weldments.sw_extreme_point(body, d), sw.weldments.sw_extreme_point(body, [-c for c in d])
        if far is not None and near is not None:
            return sum((far[i] - near[i]) * d[i] for i in range(3))
        points = [[float(v) for v in value(vertex, "GetPoint")] for vertex in list(value(body, "GetVertices") or [])]
        along = [sum(p[i] * d[i] for i in range(3)) for p in points] or [0.0]
        return max(along) - min(along)

    def spread(d):
        along = [sum(p[i] * d[i] for i in range(3)) for p in ends] or [0.0]
        return max(along) - min(along)
    if hint_m and len(groups) > 1:
        # the direction whose length comes closest to SolidWorks' own, chosen by the edge ends (a straight-edged
        # body's extent is its vertices'); measured exactly in that direction only
        return extent(min((d for d, _w in groups), key=lambda d: abs(spread(d) - hint_m)))
    return extent(max(groups, key=lambda g: g[1])[0])


def _number_in(text: str):
    m = re.search(r"-?\d+(?:[.,]\d+)?", text or "")
    return float(m.group(0).replace(",", ".")) if m else None


@tool(
    group="features",
    description="Read the cut list of the active weldment part: for each item its name, quantity, length (measured along each member, tip to tip), description (profile), material and end angles.. After butt corners (structural_member butt1 / butt2: SolidWorks' pinwheel) every member is exactly as long as its path, with square ends. Read-only.",
    params={"unit": {"type": "string", "description": "Unit for the lengths (mm, cm, m, inch or ft)"}},
    needs="part",
)
def get_cut_list(ctx, unit=None):
    # every member's edges and extreme points are read: a 13-member frame took 72-100 s with SolidWorks refreshing
    # its toolbars between the calls, 4 s without (the runner holds the refresh off for every call: core/uiguard)
    return _get_cut_list(ctx, unit)


def _get_cut_list(ctx, unit):
    doc = ctx.doc
    sw.weldments.sw_update_cut_list(doc)
    folders = sw.weldments.sw_cut_list_folders(doc)
    if not folders:
        raise ToolError("This part has no cut list: it is not a weldment (make members with structural_member).",
                        Err.INPUT)
    items = []
    for folder in folders:
        bodies = list(value(value(folder, "GetSpecificFeature2"), "GetBodies") or [])
        length_text = sw.weldments.sw_property(folder, "LENGTH")
        hint = _number_in(length_text)
        if hint is not None:
            hint *= _DOC_UNIT_M.get(int(doc.Extension.GetUserPreferenceInteger(47, 0)), 0.001)   # swUnitsLinear
        lengths = [_member_length_m(body, hint) for body in bodies]
        item = {"name": str(folder.Name), "quantity": len(bodies),
                "length": round(ctx.from_m(max(lengths), unit), 4) if lengths else None,
                "length_text": length_text,
                "description": sw.weldments.sw_property(folder, "DESCRIPTION"),
                "material": sw.weldments.sw_property(folder, "MATERIAL"),
                "angles": [_number_in(sw.weldments.sw_property(folder, k)) for k in ("ANGLE1", "ANGLE2")]}
        items.append(item)
    data = {"items": items, "count": len(items), "bodies": sum(i["quantity"] for i in items), "unit": units.label(unit)}
    lines = "; ".join(f"{i['quantity']} x {i['description'] or i['name']} {i['length']}" for i in items)
    return ok(f"Cut list: {len(items)} item(s), {data['bodies']} bodies: {lines} {data['unit']}", data)
