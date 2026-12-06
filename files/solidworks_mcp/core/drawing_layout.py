"""Pure orthographic drawing layout math and title-block geometry constants.

Shared between drawing creation (tools/drawings.py) and title block placement
(tools/annotations.py). Contains no SOLIDWORKS COM calls.
"""

import math
from typing import Dict, Optional, Tuple

from .results import Err, ToolError

# standard view -> (camera direction seen from the model, direction that is up in it)
STANDARD_VIEWS = {
    "*Front": ((0, 0, 1), (0, 1, 0)),
    "*Back": ((0, 0, -1), (0, 1, 0)),
    "*Right": ((1, 0, 0), (0, 1, 0)),
    "*Left": ((-1, 0, 0), (0, 1, 0)),
    "*Top": ((0, 1, 0), (0, 0, -1)),
    "*Bottom": ((0, -1, 0), (0, 0, 1)),
}
ISO_AXES = ((0.7071, -0.4082), (0.0, 0.8165), (-0.7071, -0.4082))   # where each model axis points (right, up)

# set_title_block's table: 100 x 33.2 mm (28 + 72 mm columns), 10 mm in from the bottom right corner;
# kept free with 2 mm to spare -> (112 mm from right edge, 45.2 mm from bottom edge)
TITLE_BLOCK_MARGIN_M = 0.010
TITLE_BLOCK_COL_WIDTHS_M = (0.028, 0.072)
TITLE_CORNER = (0.112, 0.0452)                         # from the right edge, from the bottom edge (m)

END_VIEWS = {
    "front": (0, 0, 1),
    "back": (0, 0, -1),
    "right": (1, 0, 0),
    "left": (-1, 0, 0),
    "top": (0, 1, 0),
    "bottom": (0, -1, 0),
}                                                      # end_view -> where its camera is, in model axes


def axis_vector(given, label: str) -> Tuple[int, int, int]:
    """(x, y, z) with one component +-1, or a refusal."""
    try:
        v = (float(given["x"]), float(given["y"]), float(given["z"])) if isinstance(given, dict) \
            else tuple(float(c) for c in given)
        if len(v) != 3:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ToolError(f"{label} must be a vector {{x, y, z}}", Err.INPUT)
    length = math.sqrt(sum(c * c for c in v))
    if not math.isfinite(length) or length < 1e-9:
        raise ToolError(f"{label} must not be a zero vector", Err.INPUT)
    v = tuple(c / length for c in v)
    if max(abs(c) for c in v) < 0.9999:
        raise ToolError(f"{label} must point along a model axis for a drawing, e.g. {{x: 0, y: -1, z: 0}} or "
                        f"{{x: 0, y: 0, z: 1}}", Err.INPUT)
    return tuple(int(round(c)) for c in v)


def cross(a, b) -> Tuple[float, float, float]:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def main_view_plan(toward, up) -> Tuple[Optional[str], float]:
    """(standard view name, in-plane angle in radians) that shows the model from `toward` with `up` up."""
    for name, (view_toward, view_up) in STANDARD_VIEWS.items():
        if view_toward == toward:
            view_right = cross(view_up, view_toward)
            along_right = sum(a * b for a, b in zip(up, view_right))
            along_up = sum(a * b for a, b in zip(up, view_up))
            return name, math.pi / 2.0 - math.atan2(along_up, along_right)
    return None, 0.0


def slots(plan: dict, first_angle: bool, end_view) -> Tuple[str, str]:
    """Where the end view and the third view go: ("right" | "left", "below" | "above"). A view placed beside or
    below the main view shows the model from the side the projection convention says; end_view picks the side."""
    horizontal, vertical = "right", ("below" if first_angle else "above")
    if end_view is None:
        return horizontal, vertical
    camera = END_VIEWS[end_view]
    if camera in (plan["right"], tuple(-c for c in plan["right"])):
        toward_right = camera == plan["right"]
        horizontal = "right" if toward_right != first_angle else "left"
    elif camera in (plan["up"], tuple(-c for c in plan["up"])):
        toward_up = camera == plan["up"]
        vertical = "below" if toward_up == first_angle else "above"
    else:
        raise ToolError(f"end_view {end_view} looks along the main view; give one of the four views around it",
                        Err.INPUT)
    return horizontal, vertical


def corner_holds_a_view(horizontal: str, vertical: str) -> bool:
    """True when any orthographic view (main, end or third — not the isometric's free cell) lands in the bottom right corner."""
    return not (horizontal == "right" and vertical == "below")


def grid(plan: dict, factor: float, sheet_w: float, sheet_h: float, horizontal: str, vertical: str, spread: bool,
         margin: float, pad: float, gap: float, sizes=None, bottom=None) -> Dict:
    """Centres of the main view, the end view and the third view, and the free cell for the isometric view.
    A view's outline is its model size times the scale plus pad on every side, or (sizes) the measured outlines
    {main: (w, h), end: (w, h), third: (w, h)}. Spread: the gaps between the margins and the views are equal;
    packed: gap wide, from the top left (first angle) corner."""
    if sizes is None:
        w, h, d = (plan[k] * factor + 2 * pad for k in ("w", "h", "d"))
        sizes = {"main": (w, h), "end": (d, h), "third": (w, d)}
    main_w, main_h = sizes["main"]
    end_w = sizes["end"][0]
    third_h = sizes["third"][1]
    col_main = max(main_w, sizes["third"][0])
    row_main = max(main_h, sizes["end"][1])
    cols = [end_w, col_main] if horizontal == "left" else [col_main, end_w]
    rows = [third_h, row_main] if vertical == "above" else [row_main, third_h]       # top to bottom
    bottom = margin if bottom is None else bottom
    room_w, room_h = sheet_w - 2 * margin, sheet_h - margin - bottom
    gx = max(gap, (room_w - sum(cols)) / 3.0) if spread else gap
    gy = max(gap, (room_h - sum(rows)) / 3.0) if spread else gap
    x0 = margin + gx + cols[0] / 2.0
    x1 = x0 + cols[0] / 2.0 + gx + cols[1] / 2.0
    y0 = sheet_h - margin - gy - rows[0] / 2.0
    y1 = y0 - rows[0] / 2.0 - gy - rows[1] / 2.0
    main_col, main_row = (1 if horizontal == "left" else 0), (1 if vertical == "above" else 0)
    xs, ys = (x0, x1), (y0, y1)
    split_x = margin + gx + cols[0] + gx / 2.0
    split_y = sheet_h - margin - gy - rows[0] - gy / 2.0
    free_x = (margin, split_x) if main_col == 1 else (split_x, sheet_w - margin)
    free_y = (split_y, sheet_h - margin) if main_row == 1 else (max(bottom, TITLE_CORNER[1]), split_y)
    return {"main": (xs[main_col], ys[main_row]), "end": (xs[1 - main_col], ys[main_row]),
            "third": (xs[main_col], ys[1 - main_row]), "free": (free_x, free_y)}


def packed_places(plan: dict, factor: float, angle: str, sheet_h: float, margin: float, pad: float, gap: float) -> Dict:
    """Centres of main, end, and third views for the packed left-corner layout (spread=False, no end_view)."""
    w, h, d = plan["w"] * factor, plan["h"] * factor, plan["d"] * factor
    main_x = margin + pad + w / 2.0
    if angle == "first":
        main_y = sheet_h - margin - pad - h / 2.0
        other_y = main_y - h / 2.0 - gap - 2 * pad - d / 2.0
    else:
        main_y = margin + pad + h / 2.0
        other_y = main_y + h / 2.0 + gap + 2 * pad + d / 2.0
    side_x = main_x + w / 2.0 + gap + 2 * pad + d / 2.0
    return {"main": (main_x, main_y), "end": (side_x, main_y), "third": (main_x, other_y)}


def fits_spread(plan: dict, factor: float, sheet_w: float, sheet_h: float, margin: float, pad: float,
                gap: float, bottom=None) -> bool:
    # SolidWorks' outlines run a few per cent past the model at large scales: 5 % spare
    w, h, d = (plan[k] * factor * 1.05 + 2 * pad for k in ("w", "h", "d"))
    bottom = margin if bottom is None else bottom
    return w + d + 3 * gap <= sheet_w - 2 * margin and h + d + 3 * gap <= sheet_h - margin - bottom
