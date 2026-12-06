# FelixAI – Technical Debt, Confirmed Bugs & Architectural Assessment

> **Verification Status:** Every bug, line number, duplication, and architectural risk listed below was verified directly in the source code at baseline `00f59d3` (v0.5.3). Assumptions are not mixed with facts.

---

## 1. Confirmed Critical & High-Severity Bugs (Fix Before Feature Expansion)

| Priority | File & Line(s) | Bug Description & Observed Root Cause | User / Automation Impact |
| :---: | :--- | :--- | :--- |
| **P0** | `core/sw/documents.py:56-62` | **`IModelDoc2::SaveAs` return value inverted:** `doc.SaveAs(path)` returns `swFileSaveError_e` (`0` = success, non-zero = error). Testing `if save():` treats success as failure (saving twice via `Extension.SaveAs`) and treats errors as success (falsely reporting `"Saved"`!). Also uses `Options=0` (non-silent) and drops `save_referenced`. | Silent data loss risk on Save As failure; double disk writes; potential modal save dialogs freezing worker. |
| **P0** | `core/assembly.py:248-282` | **Mate-folder blindness in `mate_rows` & `mate_error_codes`:** Only iterates direct `MateGroup` subfeatures (unlike `mate_features` which recurses `FtrFolder` up to depth 5). Also calls `GetErrorCode` instead of `GetErrorCode2`. | `add_mate`, `list_components`, `set_component_fixed`, and `set_subassembly_solving` miss errors in mate folders and list folders as phantom mates. |
| **P1** | `core/sketch.py:477,835,892` & `tools/sketch_draw.py:430-432` | **Angled slot `DrawnN` angular dimension broken:** `apply_sizes`/`close_sketch`/`auto_define` treat radians as length (`from_m`, reporting `30°` as `523.6 mm`), and `give_way` cannot replace a 2-segment `DrawnN` angle. Dead reflex-angle branch at `sketch_draw.py:430`. | Wrong units reported to AI; angled slot cannot yield to user angle dims. |
| **P1** | `tools/annotations.py:159,255,480,528` | **Short-name drawing dimension collisions:** Keying by `FullName.split("@")[0]` (`"D1"`) breaks duplicate detection, rollback, `arrange_dimensions`, and `set_dimension_precision` whenever two features share `D1`. | Silent overwrites, leaked dims on batch rollback, misleading multi-view errors. |
| **P1** | `core/drawing.py:559-598` & `tools/annotations.py:704,771,822` | **BOM multi-sheet scoping bug:** `tables(drawing)` walks `FirstFeature` across the entire drawing rather than the active sheet (unlike `title_table`). | Blocks adding a BOM on Sheet 2; `add_bom_column` mutates Sheet 1's BOM from Sheet 2. |
| **P1** | `tools/features.py:43,158` | **Schema default overrides legacy flags:** `end_condition` declares `'default': 'blind'` in JSON schema. MCP clients that materialize defaults send `end_condition="blind"`, silently overriding `through_all=True` / `both_directions=True`. | Cuts/extrudes unexpectedly execute as blind (or fail missing `depth`). |
| **P1** | `tools/materials.py:42-68` | **Poisoned empty `_cache`:** If `list_materials` runs before SW connects on a non-default install path, `_cache` is permanently set to `[]`, disabling materials for the entire process lifetime. | `list_materials` & `set_material` permanently broken until server restart. |
| **P1** | `tools/sheet_metal.py:1321` & `tools/surfaces.py:13` | **Schema vs. runtime `required` mismatches:** `convert_to_sheet_metal` omits `thickness` and `bend_edges` from `required`; `extrude_surface` omits `depth` from `required`. | LLMs omit required params based on MCP schema and hit runtime refusals. |
| **P1** | `tools/drawings.py:123-125` | **`_corner_holds_a_view` misses bottom-right main view:** When `projection="third"` and `end_view="left"`, the main view lands in bottom-right, yet returns `False` and reserves `12 mm` instead of `TITLE_CORNER[1]` (`45.2 mm`). | Main view overlaps the title block. |
| **P1** | `tools/drawings.py:1035-1037` | **`move_drawing_view` skips `sw_refresh_views`:** Uses `sw_redraw` only, causing stale `GetOutline` off-sheet/overlap checks on moved detail views when SW is minimized. | Incorrect overlap/off-sheet rejections or undetected collisions. |
| **P1** | `tools/mates.py:414-443` | **Angle-mate rollback & alignment edit bug:** `restore_old` hardcodes `FlipDimension=False`; alignment-only edits on angle mates can falsely trigger `on_other_side()` flip. | Corrupted mate orientation on rollback or alignment edits. |
| **P1** | `tools/sketch_define.py:384,428` | **`add_sketch_relation` retry & origin bugs:** Retry `again()` drops `unit` (breaking `edge:x,y,z` in inches/m/cm); `entities=['origin','origin']` raises unhandled `StopIteration`. | Crash (`Err.INTERNAL`) or wrong edge selection on retry. |
| **P2** | `tools/sketch_draw.py:198-215` & `core/sketch.py:1156-1167` | **Centered `draw_rectangle` creates unregistered 5th diagonal:** Added *after* `new_entity_ids`, omitted from `ids`/`_order`; failed `sgATMIDDLE` undo leaves orphan diagonal. | Entity ID drift and leftover geometry. |
| **P2** | `core/sketch.py:880,942-943` | **Stale `_last_define`:** Never cleared after read and keyed only by `sketch.Name` (not document). | False auto-define report on later features or other docs. |
| **P2** | `core/model.py:266-275,308-314` | **`ToolError` swallowed around `define_before_closing`:** Caught by broad `except Exception:` and sketch still closed. | Silent loss of expected error/refusal. |
| **P2** | `core/units.py:84-86` | **`size_m` bug on string numbers:** `size_m("600", "mm")` validates `"600"` as 600 **metres** (`> 500 m`) instead of `0.6 m`. | False refusal on string-typed sizes. |
| **P2** | `core/drawing.py:138-139` | **Angular dangling dims scaled by 1000:** Reports radians × 1000 instead of degrees. | Garbled angular dangling dimension values. |
| **P2** | `tools/sheet_metal.py:684-686` | **`tab` wrong-side heuristic breaks on bent parts:** Uses smallest overall bbox extent (`extents[2]`), which is no longer sheet thickness once flanges exist. | False rejections or inverted tabs on bent parts. |
| **P2** | `tools/sheet_metal.py:474,495` | **`export_flat_pattern_dxf` overwrites before verifying `$INSUNITS`** and swallows COM/unit-switch exceptions in broad `except Exception`. | Corrupted/wrong-unit file left on disk on error. |
| **P2** | `tools/export.py:48` | **Dead `stamp_before` in `export_step`:** Never verified against `os.path.getmtime(path)` after save (unlike `export_stl`). | Pre-existing stale `.step` passes as fresh export on silent SW failure. |
| **P2** | `tools/selection.py:153` & `tools/inspection.py:213` | **`tolerance=0` silently discarded** (`if tolerance else PICK_TOLERANCE_M`); `measure_distance` ignores `tolerance` completely in assembly mode. | Explicit zero tolerance replaced with `0.5 mm`. |
| **P2** | `tools/patterns.py:87-97` | **`_dead_feature` ignores rebuild errors:** Patterns/mirrors check only volume change, missing partial pattern failures. `NON_BODY_FEATURE_TYPES` misses weldment/sheet-metal/folder types. | Silently broken partial patterns. |
| **P2** | `tools/holes.py:83,189-199,332` | **`hole_wizard` bugs:** `"M6"`/`"6.5m"` parsed as mm; stale `face` COM ref on `None` retry; error prints sketch-local coords instead of model coords. | Wrong hole size or retry failure. |
| **P2** | `tools/editing.py:308-315` | **Non-atomic `delete_feature(delete_children=True)`:** Deletes children first (`absorbed=False`) with no rollback if deleting target fails. | Partial destructive deletion. |
| **P2** | `apps.py:231,244` & `doctor.py:244` | **Client detection & BOM bugs:** Both `gemini_installed` and `antigravity_installed` treat `<home>\.gemini` as proof of install; `doctor._read_json` uses `utf-8` instead of `utf-8-sig`; `apps.is_ours` crashes on non-dict JSON entries. | False-positive client registration; `doctor` fails on BOM JSON files. |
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
1. **Open-sketch check implemented 7 different ways** across `shapes.py`, `holes.py`, `editing.py`, `patterns.py`, `equations.py`, `weldments.py`, `sheet_metal.py` (should be a declarative runner check, e.g. `needs_closed_sketch=True` or one helper `sketch.require_closed(doc)`).
2. **Sketch-to-model transform inversion** written 3 separate times (`tools/sheet_metal.py:518`, `tools/sheet_metal.py:935` [ignoring scale!], `core/assembly.py:460`).
3. **`_null()` duplicating `com.null_object()`** in `core/model.py` and `core/selecting.py`; raw `VARIANT(VT_DISPATCH, None)` in `core/sketch.py:1143,1182`; raw `VARIANT(VT_BYREF|VT_I4, 0)` in `core/sw/mates.py:18`.
4. **`_mm(v, unit)`** duplicated verbatim in `tools/drawings.py:224` and `tools/annotations.py:27`.
5. **`_library_years()`** duplicated between `tools/sheet_metal.py:706` and `tools/weldments.py`.
6. **`_first_that_works()`** duplicated between `core/sw/features.py` and `core/sw/patterns.py`.
7. **Rebuild-error diffing (`_error_keys`/`_new_problems`)** in `tools/equations.py` duplicates `core/model.py:error_keys`/`new_rebuild_errors`.
8. **Doc open/activate/copy wrappers** split across `core/sw/documents.py`, `core/sw/assembly.py`, and `core/sw/sheet_metal.py`.
9. **View creation (`_views_from_main` vs `_grid_views`)** duplicated in `tools/drawings.py`.
10. **Cross-file magic constant coupling:** `TITLE_CORNER = (0.112, 0.0452)` in `tools/drawings.py:99` silently couples to table widths/margins hardcoded in `tools/annotations.py:660-668`.
11. **Stale refactoring leftovers:** Empty `# ---- SolidWorks calls` headers in `tools/inspection.py`, `tools/editing.py`, `tools/appearance.py`, `tools/drawings.py`, `tools/annotations.py`, `tools/assembly.py`, `tools/mates.py`; stale docstrings claiming `sw_*` live in tool files; dead helpers (`core/dimensions.py:_is_derived`, unused helpers in `core/planes.py`).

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
2. **Batch Drawing Rebuilds:** `add_drawing_dimension(more=...)` and `add_centerlines` (all views) invoke `sw_finish` (full `ForceRebuild3`) on *every* item instead of once at batch end.
3. **`core/drawing.py:free_spot` Brute-Force Grid:** 2 mm step scans ~245,000 positions on an A0 sheet in pure Python.
4. **Single STA Thread & Cross-Process Mutex:** Necessary for SOLIDWORKS stability, so all calls serialize globally; long-running tools (`step_mate`, `create_drawing`, `structural_member`) block read-only queries (`list_open_documents`, `measure_part`).
5. **Reactive Win32 Dialog Polling vs. Event Sinks:** 1-second `EnumWindows` polling can miss transient dialogs or misclassify add-in popups, and leaves the STA thread wedged until a human clicks.
6. **Zero Automated Test Suite in Repo:** Despite `core/headless.py` and `set_override()` hooks explicitly designed for tests, no `tests/` directory is shipped in the repository. Every refactor currently relies on manual verification (`TESTING.md`) or `doctor --check`.
