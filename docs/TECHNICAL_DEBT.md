# FelixAI – Technical Debt, Confirmed Bugs & Architectural Assessment

> **Verification Status:** Every bug, line number, duplication, and architectural risk listed below was verified directly in the source code at baseline `00f59d3` (v0.5.3). Assumptions are not mixed with facts.

---

## 1. Confirmed Critical & High-Severity Bugs (Fix Before Feature Expansion)

| Priority | File & Line(s) | Bug Description & Observed Root Cause | User / Automation Impact |
| :---: | :--- | :--- | :--- |
| **P0** | `core/sw/documents.py:56-62` | ✅ **FIXED in M2 (`4168b90`):** `sw_save_as` now prefers `Extension.SaveAs` with `options=1` (silent) / `1\|4` (`save_referenced`), validates `errors.value == 0`, passes `null_object()` to `Extension.SaveAs2`, and checks `int(code) == 0` for legacy `doc.SaveAs`. | Resolved & unit-tested. |
| **P0** | `core/assembly.py:248-282` | ✅ **FIXED in M2 (`4168b90`):** `mate_rows` and `mate_error_codes` now delegate to `mate_features` (recursing `FtrFolder`) and `mate_error` (`GetErrorCode2`). | Resolved & unit-tested. |
| **P1** | `core/sketch.py:477,835,892` & `tools/sketch_draw.py:430-432` | ✅ **FIXED in M2 (`7394961`):** `apply_sizes`, `auto_define`, `define_before_closing`, and `close_sketch` now preserve `is_angle` and format degrees (`deg`); dead reflex-angle branch in `draw_slot` fixed. *(Remaining: 2-segment `give_way` support in M3).* | Resolved for reporting & angle placement; unit-tested. |
| **P1** | `tools/annotations.py` & `core/drawing.py` | ✅ **FIXED in M3 (`b037fb7`):** `dimension_rows` now retains `full_name`; `_add_one`, `arrange_dimensions`, `delete_drawing_dimension`, `set_dimension_precision`, and `set_dimension_style` match by `IsSame`/`full_name` and require unambiguous `full_name` on short-name collisions. | Resolved & unit-tested. |
| **P1** | `core/drawing.py` & `tools/annotations.py` | ✅ **FIXED in M3 (`b037fb7`):** Added `drawing.sheet_tables(drawing)` scoped to the active sheet (`GetFirstView` + active views), used by `add_bom_table`, `add_bom_column`, and `add_balloons`. | Resolved & unit-tested (live multi-sheet test added). |
| **P1** | `tools/features.py:43,158` | ✅ **FIXED in M2 (`3202359`):** Removed `'default': 'blind'` from JSON schema in `extrude_sketch` and `cut_extrude` so legacy `through_all=True`/`both_directions=True` are not overridden by clients. | Resolved & unit-tested. |
| **P1** | `tools/materials.py:42-68` | ✅ **FIXED in M2 (`8f7b799`):** Only caches non-empty material lists and unescapes XML entities (`html.unescape`). | Resolved & unit-tested. |
| **P1** | `tools/sheet_metal.py:1321` & `tools/surfaces.py:13` | ✅ **FIXED in M2 (`3202359`):** `extrude_surface` declares `required=['depth']`, `convert_to_sheet_metal` declares `required=['fixed_face','bend_edges','thickness']`, and `set_units` includes `'ft'`. | Resolved & unit-tested. |
| **P1** | `tools/drawings.py:123-125` | ✅ **FIXED in M2 (`8f7b799`):** `_corner_holds_a_view` now returns `not (horizontal == "right" and vertical == "below")`. | Resolved & unit-tested. |
| **P1** | `tools/drawings.py:1035-1037` | ✅ **FIXED in M2 (`8f7b799`):** `move_drawing_view` now calls `sw_refresh_views(drawing)` after placement and revert. | Resolved. |
| **P1** | `tools/mates.py:414-465` | ✅ **FIXED in M3 (`23b94a9`):** `restore_old` now restores `FlipDimension=bool(flip_dimension)` for angle mates (and `old["FlipDimension"]` for non-angle mates), and alignment-only edits skip `on_other_side()`. | Resolved & unit-tested. |
| **P1** | `tools/sketch_define.py:384,428` | ✅ **FIXED in M2 (`7394961`):** `entities=['origin','origin']` raises `Err.INPUT`, and `again()` passes `unit` to `_select_refs`. | Resolved & unit-tested. |
| **P2** | `tools/sketch_draw.py:198-215` & `core/sketch.py:1156-1167` | **Centered `draw_rectangle` creates unregistered 5th diagonal:** Added *after* `new_entity_ids`, omitted from `ids`/`_order`; failed `sgATMIDDLE` undo leaves orphan diagonal. | Entity ID drift and leftover geometry. |
| **P2** | `core/sketch.py:880,942-943` | ✅ **FIXED in M2 (`7394961`):** `_last_define` is now scoped by `doc_title(doc)` and cleared once consumed in `require_defined`. | Resolved & unit-tested. |
| **P2** | `core/model.py:266-275,308-314` | ✅ **FIXED in M2 (`7394961`):** Re-raises `ToolError` before `except Exception:` around `define_before_closing`. | Resolved. |
| **P2** | `core/units.py:68-86` | ✅ **FIXED in M2 (`3202359`):** `check_size` and `size_m` reject `bool`, and `size_m` converts numeric strings before 500 m validation. | Resolved & unit-tested. |
| **P2** | `core/drawing.py:138-139` | ✅ **FIXED in M2 (`8f7b799`):** Angular `dangling_dimensions` now report degrees (`unit: "deg"`). | Resolved & unit-tested. |
| **P2** | `tools/sheet_metal.py:684-686` | **`tab` wrong-side heuristic breaks on bent parts:** Uses smallest overall bbox extent (`extents[2]`), which is no longer sheet thickness once flanges exist. | False rejections or inverted tabs on bent parts. |
| **P2** | `tools/sheet_metal.py:474,495` | **`export_flat_pattern_dxf` overwrites before verifying `$INSUNITS`** and swallows COM/unit-switch exceptions in broad `except Exception`. | Corrupted/wrong-unit file left on disk on error. |
| **P2** | `tools/export.py:48` | ✅ **FIXED in M2 (`8f7b799`):** `export_step` now checks `stamp_before is None or os.path.getmtime(path) != stamp_before`. | Resolved. |
| **P2** | `tools/selection.py`, `tools/inspection.py`, `core/selecting.py` | ✅ **FIXED in M3 (`23b94a9`):** Added `selecting.tolerance_m(tolerance, unit)` honoring `tolerance=0` (and validating non-bool, finite, `>= 0`). *(Assembly-mode `measure_distance` still uses ref picking without point tolerance).* | Resolved & unit-tested. |
| **P2** | `tools/patterns.py:16-95` | ✅ **FIXED in M3 (`23b94a9`):** `_dead_feature` now checks `model.feature_error(feat)` before volume diff and expanded `NON_BODY_FEATURE_TYPES` with weldment/sheet-metal/folder/design-table/mate-group types. | Resolved & unit-tested. |
| **P2** | `tools/holes.py:83,189-199,332` | **`hole_wizard` bugs:** `"M6"`/`"6.5m"` parsed as mm; stale `face` COM ref on `None` retry; error prints sketch-local coords instead of model coords. | Wrong hole size or retry failure. |
| **P2** | `tools/editing.py:308-315` | **Non-atomic `delete_feature(delete_children=True)`:** Deletes children first (`absorbed=False`) with no rollback if deleting target fails. | Partial destructive deletion. |
| **P2** | `apps.py:231,244` & `doctor.py:244` | ✅ **FIXED in M2 (`8f7b799`):** `gemini_installed`/`antigravity_installed` check app-specific config files/binaries instead of shared `~/.gemini`; `is_ours` guards non-dict entries; `doctor._read_json` uses `utf-8-sig`. | Resolved & unit-tested. |
| **P2** | `core/log.py:56` | **`prune()` regex hardcodes `\.log(\.\d+)?$`** while `file_for()` preserves arbitrary extensions. | Custom log filenames never pruned. |

---

## 2. Upstream Branding & Identity Coupling (Complete Audit)

| Location | Upstream Artifact | Refactoring Action for FelixAI |
| :--- | :--- | :--- |
| `core/results.py:18-21` | `SUPPORT_LINE` links to `https://github.com/adinomyerson/FullyDefined-AI-for-SOLIDWORKS/issues` | Point to FelixAI repo issues & CLI name (`felixai doctor`). |
| `core/backup.py:60` | `FOLDER_NAME = "FullyDefined backups"` | Change to `"FelixAI backups"` (or configurable setting) while keeping legacy folder discovery/migration. |
| `core/headless.py:19` | `MESSAGE = "FullyDefined needs Windows with SOLIDWORKS installed."` | Update to FelixAI. |
| `core/connection.py:140` | `"FullyDefined needs SOLIDWORKS ..."` | Update to FelixAI. |
| `glama.json:3` | `"maintainers": ["adinomyerson"]` | Update to FelixAI maintainer. |
| `files/pyproject.toml:6,13,20` | `name = "solidworks-mcp"`, `authors = [{name = "Adino Myerson"}]`, script `solidworks-mcp` | Decide packaging name (`felixai-solidworks` / preserve `solidworks-mcp` alias for compatibility); keep attribution in `LICENSE` & `NOTICE`. |
| `files/setup.ps1`, `*.cmd` | `"SolidWorks MCP"`, `"SolidWorksMCP"`, `"FullyDefined – Getting started.url"`, `%LOCALAPPDATA%\solidworks-mcp`, `%APPDATA%\solidworks-mcp`, `SWMCP_HOME` | Consolidate under FelixAI branding with backward-compatible env/config migration. |
| `files/solidworks_mcp/know_how.md` | `# SolidWorks MCP: ...`, 8 `(draft)` recipes, SW 2026 English-only caveat | Update for FelixAI & finalize recipes. |
| `files/solidworks_mcp/__init__.py` | `__author__ = "Adino Myerson"` | Preserve upstream provenance credit clearly alongside FelixAI authorship. |

---

## 3. Structural Bloat, Code Duplication & Layering Violations

### 3.1. Largest Monolithic Modules (Exact Verified Line Counts)
| File | Exact Lines | Mixed Responsibilities |
| :--- | ---: | :--- |
| `tools/sheet_metal.py` | **1,633** | 12 tools + pure-Python DXF parser/rewriter + geometric bend detector + Design Library scanner + sketch-to-model transform + copy-measure engine |
| `core/sketch.py` | **1,202** | Segment ID order state + per-call COM caching + pending `DrawnN` sizing + `give_way`/`restore_drawn` conflict engine + `sizes_missing` graph solver + origin tying + auto-define/feature gating |
| `tools/drawings.py` | **1,134** | 8 tools + orthographic projection/rotation layout engine + 2-pass grid solver + isometric scale solver + Liang-Barsky clip + PDF export |
| `core/assembly.py` | **852** | Component lookup + transforms + face/edge/vertex/sketch geometry + reference resolution + mutating selection/delete/rebuild/interference COM calls |
| `tools/annotations.py` | **828** | Dimensions + arrangement + center marks/lines + precision/style + title block + BOM + balloons |
| `tools/sketch_define.py` | **803** | Entity listing + edge picking + relation application + batch dimensioning with rollback + `fit_spline` |
| `tools/mates.py` | **785** | 6 mate CRUD tools + angle-mate workaround + full `step_mate` kinematic animation & capture engine |
| `tools/assembly.py` | **704** | Component CRUD + transforms + replace-component diffing + exploded-view empirical solver |
| `core/drawing.py` | **661** | Sheet/view/sketch transforms + entity indexing + dangling dims + exhaustive 2D grid `free_spot` + table/balloon readers |

### 3.2. Confirmed Duplications Across Modules
1. ✅ **FIXED in M3 (`2e1d5d3`):** Open-sketch guards standardized via `core/model.py:require_closed_sketch(doc)` across `editing.py`, `holes.py`, `patterns.py`, `shapes.py`, `sheet_metal.py`, and `weldments.py`.
2. **Sketch-to-model transform inversion** written 3 separate times (`tools/sheet_metal.py`, `core/assembly.py:460`).
3. ✅ **PARTIALLY FIXED in M3 (`6760509`):** `_null()` in `core/model.py` and `core/selecting.py` unified to `com.null_object()`. *(Remaining: raw `VARIANT` wrappers in `core/sketch.py` and `core/sw/mates.py`).*
4. ✅ **FIXED in M3 (`2e1d5d3`):** `_mm(v, unit)` unified into `core/drawing.py:to_mm(v, unit)` with upfront `units.check(unit)`.
5. ✅ **FIXED in M3 (`6760509`):** `_library_years()` extracted into `core/library.py` and shared by `sheet_metal.py` and `weldments.py`.
6. **`_first_that_works()`** duplicated between `core/sw/features.py` and `core/sw/patterns.py`.
7. **Rebuild-error diffing (`_error_keys`/`_new_problems`)** in `tools/equations.py` duplicates `core/model.py:error_keys`/`new_rebuild_errors`.
8. **Doc open/activate/copy wrappers** split across `core/sw/documents.py`, `core/sw/assembly.py`, and `core/sw/sheet_metal.py`.
9. ✅ **FIXED in M3 (`2e1d5d3`):** `_views_from_main` now delegates to `_grid_views` via `core/drawing_layout.py:packed_places()`.
10. ✅ **FIXED in M3 (`2e1d5d3`):** `TITLE_CORNER`, `TITLE_BLOCK_MARGIN_M`, and `TITLE_BLOCK_COL_WIDTHS_M` unified in `core/drawing_layout.py` and shared by `drawings.py` and `annotations.py`.
11. **Stale refactoring leftovers:** Empty `# ---- SolidWorks calls` headers in several tool files; dead helpers (`core/dimensions.py:_is_derived`, unused helpers in `core/planes.py`).

### 3.3. Layering Violations & Global State Risks
- **Bypassing `core/sw/`:** `core/assembly.py`, `core/sketch.py`, `core/model.py`, `core/capture.py`, and `tools/selection.py` perform direct mutating COM calls (`Select4`, `EditUndo2`, `DeleteSelection2`, `ForceRebuild3`, `SketchAddConstraints`, `CreateLine`) instead of routing through `core/sw/`.
- **Global Mutable Module State:**
  - `core/sketch.py`: `_order` (single sketch only, keyed by mutable `doc_title`), `_pending_sizes` (stores live COM `app` ref across calls, leaks if sketch closed manually), `_last_define` (not doc-scoped).
  - `core/selecting.py`: `_listed` (unbounded dict, not keyed by SW PID).
  - `core/backup.py` & `core/autosave.py`: `_docs`, `_written`, `_last` (process-scoped; safe on single session, fragile across SW restarts).
  - `tools/materials.py`: `_cache` (poisonable to `[]`).
- **Inconsistent `bool` & `isfinite` validation:** Many tools accept Python `bool` as `int`/`float` (`True == 1.0`) or skip `math.isfinite` checks (`NaN`/`Inf`).
- **Inconsistent `clears_selection` metadata:** `measure_distance`, `delete_feature`, `get_sheet_metal_info`, and all 19 tools in `assembly.py`/`mates.py` clear selections inside COM helpers while declaring `clears_selection=False`.

---

## 4. Performance, Concurrency & Reliability Bottlenecks

1. **Late-Bound COM RPC Overhead (`IDispatch`):** Fine for coarse commands, but tight Python loops over hundreds of faces/edges/entities (`list_faces`, `list_edges`, `view_entities`, `attached_ids` O(dims × entities) `app.IsSame` calls) incur significant cross-process COM latency.
2. ✅ **FIXED in M3 (`4fe433e`):** `add_drawing_dimension(more=...)` and `_centerlines_all_views` now batch `sw_finish(drawing)` once at the end of the call.
3. ✅ **FIXED in M3 (`4fe433e`):** `core/drawing.py:free_spot` now uses a 2-stage coarse→fine search with boundary-snapped corridor checks and exact fallback (A0 search runs in ~2 ms instead of scanning ~245,000 points), and `core/knowhow.py` caches parsed markdown by file `mtime`.
4. **Single STA Thread & Cross-Process Mutex:** Necessary for SOLIDWORKS stability, so all calls serialize globally; long-running tools (`step_mate`, `create_drawing`, `structural_member`) block read-only queries (`list_open_documents`, `measure_part`).
5. **Reactive Win32 Dialog Polling vs. Event Sinks:** 1-second `EnumWindows` polling can miss transient dialogs or misclassify add-in popups, and leaves the STA thread wedged until a human clicks.
6. ✅ **FIXED in M1–M3:** Offline unit test harness (`tests/unit/`, 111 passing tests) and live SOLIDWORKS integration suite (`tests/integration/`, marked `@pytest.mark.solidworks`) established with zero runtime dependency overhead.
