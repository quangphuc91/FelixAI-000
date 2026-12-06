"""Company CAD standards & template discovery (AESI US / ANSI Inch + SOLIDWORKS PDM).

Resolution priority for every CAD resource (templates, sheet formats, BOM/Rev/CutList/Hole
table templates, material databases, weldment profiles, drawing stamps):
  1. AESI PDM Vault / configured `standards_root` (default ``C:\\AESI``, supporting both PDM
     ``Administration\\Templates\\...`` and flat ``Templates\\...`` layouts).
  2. Live SOLIDWORKS File Locations (``app.GetUserPreferenceStringValue(swFileLocations*)``).
  3. Caller fallback (SOLIDWORKS default template preferences / ProgramData / Program Files).
"""

import glob
import logging
import os
import re
from typing import Dict, List, Optional

from . import settings

logger = logging.getLogger(__name__)

# Verified against SOLIDWORKS 2022 swconst.tlb (swUserPreferenceStringValue_e)
FILE_LOCATION_PREFS = {
    "blocks": 5,                  # swFileLocationsBlocks
    "templates": 6,               # swFileLocationsDocumentTemplates
    "sheet_formats": 7,           # swFileLocationsSheetFormat
    "bom_templates": 22,          # swFileLocationsBOMTemplates
    "material_databases": 28,     # swFileLocationsMaterialDatabases
    "weldment_profiles": 29,      # swFileLocationsWeldmentProfiles
    "hole_tables": 33,            # swFileLocationsHoleTableTemplates
    "cut_list_templates": 34,     # swFileLocationsWeldmentCutListTemplates
    "revision_tables": 35,        # swFileLocationsRevisionTableTemplates
    "design_library": 38,         # swFileLocationsDesignLibrary
}

# Candidate relative subfolders inside standards_root (PDM layout first, then flat copy layout)
_ROOT_SUBPATHS = {
    "templates": (
        ("Administration", "Templates", "AESI Templates"),
        ("Templates", "AESI Templates"),
        ("Administration", "Templates"),
        ("Templates",),
    ),
    "sheet_formats": (
        ("Administration", "Templates", "Sheet Templates"),
        ("Templates", "Sheet Templates"),
    ),
    "bom_templates": (
        ("Administration", "Templates", "BOM"),
        ("Templates", "BOM"),
    ),
    "material_databases": (
        ("Administration", "Templates", "Material Library"),
        ("Templates", "Material Library"),
    ),
    "weldment_profiles": (
        ("Weldment Profiles",),
    ),
    "revision_tables": (
        ("Administration", "Templates", "Revision Table"),
        ("Templates", "Revision Table"),
    ),
    "cut_list_templates": (
        ("Administration", "Templates", "Weldment Cut List"),
        ("Templates", "Weldment Cut List"),
    ),
    "hole_tables": (
        ("Administration", "Templates", "Hole Table"),
        ("Templates", "Hole Table"),
    ),
    "blocks": (
        ("Administration", "Templates", "Drawing Stamps"),
        ("Templates", "Drawing Stamps"),
    ),
    "design_library": (
        ("AESI Design Library",),
        ("Design Library",),
    ),
}

_TABLE_TEMPLATES = {
    "bom": ("bom_templates", ".sldbomtbt"),
    "revision": ("revision_tables", ".sldrevtbt"),
    "cut_list": ("cut_list_templates", ".sldwldtbt"),
    "hole": ("hole_tables", ".sldholtbt"),
}


def profile() -> str:
    """Active CAD standard profile: 'aesi', 'ansi_inch', or 'iso'."""
    raw = str(settings.load().get("standard_profile") or "aesi").strip().lower()
    return raw if raw in ("aesi", "ansi_inch", "iso") else "aesi"


def is_us() -> bool:
    """True when the active profile uses US / ANSI Inch / ASME Y14 conventions."""
    return profile() in ("aesi", "ansi_inch")


def standards_root() -> Optional[str]:
    """Configured company standards / PDM vault root (default C:\\AESI), or None if disabled."""
    raw = settings.load().get("standards_root")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return os.path.normpath(str(raw).strip())


def default_projection() -> str:
    """Default orthographic projection ('third' for US/AESI, 'first' for ISO)."""
    raw = str(settings.load().get("default_projection") or "").strip().lower()
    if raw in ("first", "third"):
        return raw
    return "third" if is_us() else "first"


def default_sheet_size() -> str:
    """Default drawing sheet size ('B' for US/AESI, 'A3' for ISO)."""
    raw = str(settings.load().get("default_sheet_size") or "").strip().upper()
    if raw:
        return normalize_sheet_size(raw)
    return "B" if is_us() else "A3"


def default_hole_standard() -> str:
    """Default Hole Wizard standard ('ansi_inch', 'ansi_metric', or 'iso')."""
    raw = str(settings.load().get("default_hole_standard") or "").strip().lower()
    if raw in ("ansi_inch", "ansi_metric", "iso"):
        return raw
    return "ansi_inch" if is_us() else "iso"


def normalize_sheet_size(size: str) -> str:
    """Normalize sheet size aliases: 'ANSI-B' / 'ANSI B' / 'B' -> 'B'; 'A3' -> 'A3'."""
    text = str(size or "").strip().upper()
    if text.startswith("ANSI"):
        rest = text[4:].lstrip(" -_")
        if rest in ("A", "B", "C", "D", "E"):
            return rest
    return text


def _sw_file_locations(app, category: str) -> List[str]:
    """Folders configured in SOLIDWORKS Tools -> Options -> File Locations for `category`."""
    code = FILE_LOCATION_PREFS.get(category)
    if app is None or code is None:
        return []
    try:
        raw = str(app.GetUserPreferenceStringValue(code) or "")
    except Exception as e:
        logger.debug(f"Could not read SOLIDWORKS File Locations ({category}={code}): {e}")
        return []
    return [os.path.normpath(p.strip()) for p in raw.split(";") if p.strip() and os.path.isdir(p.strip())]


def search_dirs(app, category: str, root_override: Optional[str] = None) -> List[str]:
    """Ordered, deduplicated list of existing directories for `category`.

    Priority:
      1. `root_override` / `standards_root` (default C:\\AESI PDM vault)
      2. Live SOLIDWORKS File Locations (`swFileLocations*`)
    """
    dirs: List[str] = []
    seen = set()

    def add(path: str) -> None:
        if not path or not os.path.isdir(path):
            return
        norm = os.path.normpath(path)
        key = norm.lower()
        if key not in seen:
            seen.add(key)
            dirs.append(norm)

    root = root_override if root_override is not None else standards_root()
    if root and os.path.isdir(root):
        found_sub = False
        for parts in _ROOT_SUBPATHS.get(category, ()):
            cand = os.path.join(root, *parts)
            if os.path.isdir(cand):
                add(cand)
                found_sub = True
        if not found_sub and category != "weldment_profiles":
            add(root)

    for folder in _sw_file_locations(app, category):
        add(folder)

    return dirs


def _list_files(dirs: List[str], ext: str) -> List[str]:
    """All files with extension `ext` across `dirs`, preserving directory priority order."""
    ext_l = ext.lower()
    out: List[str] = []
    seen = set()
    for folder in dirs:
        try:
            names = sorted(os.listdir(folder), key=lambda s: (0 if "aesi" in s.lower() else 1, s.lower()))
        except OSError:
            continue
        for name in names:
            if not name.lower().endswith(ext_l):
                continue
            full = os.path.join(folder, name)
            if os.path.isfile(full) and full.lower() not in seen:
                seen.add(full.lower())
                out.append(full)
    return out


def _matches_size_token(filename: str, size_key: str) -> bool:
    """True when `filename` (stem) carries `size_key` as a standalone size token (e.g. '- B', '_E', 'A3')."""
    stem = os.path.splitext(os.path.basename(filename))[0].upper()
    pattern = rf"(?:^|[\s\-_]){re.escape(size_key.upper())}(?:$|[\s\-_])"
    return bool(re.search(pattern, stem))


def find_template(app, kind: str, sheet_size: Optional[str] = None, variant: Optional[str] = None,
                  root_override: Optional[str] = None) -> Optional[str]:
    """Find a company document template (.prtdot, .asmdot, .drwdot) from C:\\AESI / File Locations.

    For drawings with an explicit `sheet_size`, only returns a template whose filename matches that
    sheet size (e.g. 'B' -> 'AESI Drawing - B.drwdot', 'E' -> 'AESI Drawing - E.drwdot'); returns None
    if no template matches that size so the caller can fall back or ask cleanly.
    """
    ext_map = {"part": ".prtdot", "assembly": ".asmdot", "drawing": ".drwdot"}
    ext = ext_map.get(str(kind or "").strip().lower())
    if ext is None:
        return None
    files = _list_files(search_dirs(app, "templates", root_override=root_override), ext)
    if not files:
        return None

    if kind == "part":
        if str(variant or "").strip().lower() == "profile":
            for path in files:
                if "profile" in os.path.basename(path).lower():
                    return path
        else:
            non_profile = [p for p in files if "profile" not in os.path.basename(p).lower()]
            if non_profile:
                return non_profile[0]
        return files[0]

    if kind == "assembly":
        return files[0]

    # Drawing template: match requested sheet size token if provided
    target_size = normalize_sheet_size(sheet_size) if sheet_size else None
    if target_size:
        sized = [p for p in files if _matches_size_token(p, target_size)]
        return sized[0] if sized else None
    # No explicit sheet size: prefer default sheet size if a sized template exists, else first template
    default_size = default_sheet_size()
    sized = [p for p in files if _matches_size_token(p, default_size)]
    return sized[0] if sized else files[0]


def find_sheet_format(app, sheet_size: str, additional: bool = False,
                      root_override: Optional[str] = None) -> Optional[str]:
    """Find a company sheet format (.slddrt) matching `sheet_size` (first sheet or additional sheet)."""
    size_key = normalize_sheet_size(sheet_size)
    files = _list_files(search_dirs(app, "sheet_formats", root_override=root_override), ".slddrt")
    sized = [p for p in files if _matches_size_token(p, size_key)]
    if not sized:
        return None
    if additional:
        extra = [p for p in sized if "additional" in os.path.basename(p).lower()]
        return extra[0] if extra else sized[0]
    primary = [p for p in sized if "additional" not in os.path.basename(p).lower()]
    return primary[0] if primary else sized[0]


def find_table_template(app, kind: str, root_override: Optional[str] = None) -> Optional[str]:
    """Find a company table template ('bom', 'revision', 'cut_list', 'hole')."""
    entry = _TABLE_TEMPLATES.get(str(kind or "").strip().lower())
    if entry is None:
        return None
    category, ext = entry
    files = _list_files(search_dirs(app, category, root_override=root_override), ext)
    return files[0] if files else None


def list_stamps(app, root_override: Optional[str] = None) -> List[str]:
    """Names (stems) of available drawing stamp blocks (.sldblk) in C:\\AESI / File Locations."""
    files = _list_files(search_dirs(app, "blocks", root_override=root_override), ".sldblk")
    return [os.path.splitext(os.path.basename(p))[0] for p in files]


def find_stamp(app, name: str, root_override: Optional[str] = None) -> Optional[str]:
    """Find a drawing stamp block (.sldblk) by name (case-insensitive substring or exact stem)."""
    wanted = str(name or "").strip().lower()
    if not wanted:
        return None
    files = _list_files(search_dirs(app, "blocks", root_override=root_override), ".sldblk")
    for path in files:
        if os.path.splitext(os.path.basename(path))[0].lower() == wanted:
            return path
    for path in files:
        if wanted in os.path.splitext(os.path.basename(path))[0].lower():
            return path
    return None


def material_databases(app, root_override: Optional[str] = None) -> List[str]:
    """Company material databases (*.sldmat) from C:\\AESI / SOLIDWORKS File Locations, AESI first."""
    return _list_files(search_dirs(app, "material_databases", root_override=root_override), ".sldmat")


def weldment_profile_roots(app, root_override: Optional[str] = None) -> List[str]:
    """Company weldment profile root folders from C:\\AESI / SOLIDWORKS File Locations."""
    return search_dirs(app, "weldment_profiles", root_override=root_override)


def summary(app=None, root_override: Optional[str] = None) -> Dict:
    """Diagnostic snapshot of active standards profile and discovered AESI/PDM assets."""
    root = root_override if root_override is not None else standards_root()
    return {
        "profile": profile(),
        "us_standards": is_us(),
        "standards_root": root,
        "standards_root_exists": bool(root and os.path.isdir(root)),
        "default_unit": settings.load().get("default_unit"),
        "default_projection": default_projection(),
        "default_sheet_size": default_sheet_size(),
        "default_hole_standard": default_hole_standard(),
        "templates": {
            "part": find_template(app, "part", root_override=root_override),
            "profile_part": find_template(app, "part", variant="profile", root_override=root_override),
            "assembly": find_template(app, "assembly", root_override=root_override),
            "drawing_B": find_template(app, "drawing", sheet_size="B", root_override=root_override),
            "drawing_E": find_template(app, "drawing", sheet_size="E", root_override=root_override),
        },
        "sheet_formats": {
            "B": find_sheet_format(app, "B", additional=False, root_override=root_override),
            "B_additional": find_sheet_format(app, "B", additional=True, root_override=root_override),
            "E": find_sheet_format(app, "E", additional=False, root_override=root_override),
            "E_additional": find_sheet_format(app, "E", additional=True, root_override=root_override),
        },
        "table_templates": {
            kind: find_table_template(app, kind, root_override=root_override)
            for kind in _TABLE_TEMPLATES
        },
        "material_databases": material_databases(app, root_override=root_override),
        "weldment_profile_roots": weldment_profile_roots(app, root_override=root_override),
    }
