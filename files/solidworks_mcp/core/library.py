"""Discovery of installed SOLIDWORKS ProgramData libraries (forming tools, weldment profiles)."""

import os
from typing import List, Optional

from .com import value


def library_years(app=None, program_data: Optional[str] = None) -> List[str]:
    """Installed SOLIDWORKS <year> ProgramData folders: running version first, then newest to oldest."""
    base = os.path.join(program_data or os.environ.get("ProgramData", r"C:\ProgramData"), "SOLIDWORKS")
    try:
        years = sorted(
            (n[11:] for n in os.listdir(base) if n.startswith("SOLIDWORKS 20") and n[11:].isdigit()),
            reverse=True,
        )
    except OSError:
        years = []
    try:
        running = str(1992 + int(str(value(app, "RevisionNumber")).split(".")[0])) if app is not None else None
    except Exception:
        running = None
    if running in years:
        years.remove(running)
        years.insert(0, running)
    return [os.path.join(base, f"SOLIDWORKS {y}") for y in years]


def find_library(app, *subpath: str, program_data: Optional[str] = None) -> Optional[str]:
    """Return the first existing SOLIDWORKS library directory matching subpath, or None."""
    for folder in library_years(app, program_data=program_data):
        candidate = os.path.join(folder, *subpath)
        if os.path.isdir(candidate):
            return candidate
    return None
