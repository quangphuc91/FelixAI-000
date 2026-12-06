# FelixAI – Deep Functional & Feature Analysis

> **Verification Status:** 100% source-verified across all 121 tools and 92 Python files at baseline `00f59d3` (v0.5.3). Every implementation detail, limitation, and defect below is backed by direct code inspection.

---

## 1. Document Management, Session & Configuration

- **Files:** `tools/connection.py`, `tools/documents.py`, `tools/units.py`, `tools/views.py`, `core/connection.py`, `core/document.py`, `core/backup.py`, `core/autosave.py`, `core/files.py`, `core/capture.py`, `core/images.py`.
- **How it works:**
  - `create_new_part` / `create_new_assembly`: resolves template via SW prefs (`8`/`9`) or `install.find_template`, creates doc, sets isometric zoom-to-fit, returns template metadata (unit system, length unit, drafting standard).
  - `open_document`: attaches or opens via `OpenDoc6` (`timeout=300`), explicitly activates via `ActivateDoc3(..., Option=1)` (no rebuild on activate) and verifies `same_path(active, path)`.
  - `save_document`: refuses overwriting existing unrelated files unless `overwrite=True`; checks `GetDependencies2` on assemblies/drawings and refuses to silently save dirty referenced files unless `save_referenced=True`; integrates tightly with `core/backup.py` (`before`/`after`).
  - `copy_file`: atomic temp-file copy (`mkstemp` + `shutil.copy2` + `os.replace`); refuses copying *from* a `protected_paths` root or copying an open dirty source / open target.
  - `set_custom_properties` / `list_custom_properties`: manages file-level and configuration-specific text properties with full pre-write snapshot and rollback; warns on unresolved `"SW-..."` links (`links_empty`).
  - `capture_view`: captures native-aspect BMP, converts to PNG in pure Python (`core/images.py`), supports custom camera `(direction, up)`, temporary section views, `white_background`, `hide_annotations`, `region`/`zoom` crop, and restores view state in `finally`.
- **Confirmed Defects / Limitations:**
  - **CRITICAL BUG (`core/sw/documents.py:56-62`):** `sw_save_as` calls `doc.SaveAs(path)` and tests `if save():`, inverting SOLIDWORKS' `swFileSaveError_e` (`0` = success, non-zero = error). Success saves twice; failure falsely reports success. Also uses `Options=0` (non-silent) and ignores `save_referenced` during Save As.
  - `copy_file` triggers `ctx.app` (launching SOLIDWORKS even though `needs="none"`) just to check `open_documents`.
  - `close_document(save=True)` skips `_unsaved_references` check.
  - `set_units` schema omits `"ft"` despite `core/units.py` supporting `"ft"`.
  - `capture_view` creates `output_path` directories before validating `section`.

---

## 2. Sketch Creation, Primitives & Fully Defined Constraint Engine

- **Files:** `tools/sketches.py`, `tools/sketch_draw.py`, `tools/sketch_define.py`, `core/sketch.py`, `core/planes.py`, `core/sw/sketches.py`, `core/sw/sketch_draw.py`, `core/sw/sketch_define.py`.
- **How it works:**
  - **Localized Planes (`core/planes.py`):** Tries `"Front Plane"`/`"Top Plane"`/`"Right Plane"` and `"Point1@Origin"` first at zero extra cost. On miss, walks up to 40 top features until `OriginProfileFeature`, reads `IRefPlane.Transform` normals (Z=front, Y=top, X=right), caches plain names in a 64-entry LRU, and falls back to object-level `Select4` on the origin sketch point.
  - **Exact Drawing (`exact_input`):** Sets `AddToDB = True` during `draw_*` calls so SOLIDWORKS never pixel-snaps or injects unwanted auto-relations. `draw_polygon` manually builds `N` lines + 1 construction circle with `sgCOINCIDENT` + `sgSAMELENGTH` (avoiding SW's buggy polygon API).
  - **Persistent 1-Based Entity IDs (`_order`):** Maps each segment by `(GetType, *GetID)` so adding arcs/circles doesn't renumber earlier lines.
  - **Deferred `DrawnN` Sizing & Conflict Resolution (`pend_size` → `apply_sizes` → `give_way` / `claim_drawn`):**
    - `draw_rectangle`, `draw_circle`, `draw_arc`, `draw_polygon`, `draw_slot`, and lone `draw_line` register sizes in `_pending_sizes` instead of dimensioning immediately.
    - On `close_sketch`, `fully_define_sketch`, or feature creation (`define_before_closing`), still-free sizes become `Drawn1`, `Drawn2`, etc.
    - If a later `add_sketch_relation` or `add_sketch_dimension` over-defines the sketch, `give_way` automatically deletes conflicting `DrawnN` dimensions and retries (restoring them via `restore_drawn` if the user's constraint still fails).
    - If the user explicitly edits a `DrawnN` via `set_dimension` or `set_equation`, `claim_drawn` renames it to `DN` so it becomes protected user intent.
  - **Origin Tying (`tie_to_origin`):** Automatically constrains endpoints/centers drawn at `(0,0)` to origin; for origin-centered rectangles, inserts a construction diagonal with `sgATMIDDLE`.
  - **Feature Gate (`require_defined`):** Every part feature refuses under-defined sketches, calling `free_entities` and `sizes_missing` (which propagates `equal` relations and connected line chains) to produce actionable fix hints.
- **Confirmed Defects / Limitations:**
  - **Angled slot `DrawnN` bug (`core/sketch.py:477,835,892`, `tools/sketch_draw.py:430-432`):** Angled slot pends a 2-segment angle dimension, which `apply_sizes`/`close_sketch`/`auto_define` format as **length (`rad * 1000 mm`)**, and `give_way` cannot replace it (`_entity_key` expects 1 segment). Plus dead reflex-angle branch at `sketch_draw.py:430`.
  - **`add_sketch_relation` bugs (`tools/sketch_define.py:384,428`):** Drops `unit` on `give_way` retry (breaks `edge:x,y,z` in non-mm units); crashes with `StopIteration` on `entities=['origin', 'origin']`.
  - **Centered `draw_rectangle` orphan entity (`tools/sketch_draw.py:198-215`):** Creates a 5th construction diagonal *after* `new_entity_ids`, omitting it from `data["ids"]` and `_order`.
  - **Stale `_last_define` (`core/sketch.py:880,942`):** Never cleared after read and keyed only by sketch name (not document).
  - **Functional gaps:** No 3D sketches, no sketch trim/extend/offset/mirror/convert-entities tools, no ellipse/parabola tools, `_order` tracks only one sketch globally.

---

## 3. 3D Solid Modeling, Features, Holes, Patterns, Surfaces, Editing, Equations & Materials

- **Files:** `tools/features.py`, `tools/shapes.py`, `tools/patterns.py`, `tools/holes.py`, `tools/surfaces.py`, `tools/editing.py`, `tools/equations.py`, `tools/materials.py`, `tools/appearance.py`, `core/model.py`, `core/dimensions.py`.
- **How it works:**
  - **Extrude & Cut (`features.py`):** Multi-version fallbacks (`FeatureExtrusion2/3`, `FeatureCut3/4`), automatic direction flip retry if a merged boss separates or a blind cut misses the body, and `model.feature_problem` auto-deletion of dead features.
  - **Revolve, Sweep, Loft, Shell (`shapes.py`):** Strict selection marks (`16/0`, `1/4`, `1`); `sweep` supports circular profiles via `diameter`; `shell` strips non-face selections (`sw_keep_only_faces`) and detects creation via feature tree diff.
  - **Patterns & Mirror (`patterns.py`):** Creates/reuses persistent `"Axis X/Y/Z"` reference axes via `InsertAxis2(True)` when patterning about coordinate axes; supports 2-direction linear patterns and planar-face mirrors.
  - **Hole Wizard (`holes.py`):** Supports ISO `simple`, `counterbore`, `countersink`, and `tapped` holes with multi-point placement (`points`) and automatic edge-referenced placement-sketch dimensioning (`dimension_from`). Retries `HoleWizard5` across `Value1..Value12` signatures and deletes failed attempts with absorbed sketches.
  - **Multi-Config Dimension Editing (`editing.py`, `core/dimensions.py`):** `set_dimension` refuses silent active-only edits on multi-config models (except weldment `"As Machined"` / `"As Welded"` derived pairs), snapshots and rolls back on rebuild errors, detects equation overrides, and claims `DrawnN` dims.
  - **Equations (`equations.py`):** Uses raw `DISPATCH_PROPERTYPUT` for in-place edits; blocks deleting global variables referenced by other equations; rolls back on rebuild errors.
  - **Materials & Appearance (`materials.py`, `appearance.py`):** Scans `.sldmat` XML databases across SW install paths; sets RGB + transparency while preserving specular/ambient optical slots `[3..6, 8]`.
- **Confirmed Defects / Limitations:**
  - `extrude_surface` omits `depth` from schema `required` (fails at runtime).
  - `extrude_sketch`/`cut_extrude` schema `'default': 'blind'` on `end_condition` silently overrides legacy `through_all=True`/`both_directions=True` when MCP clients materialize defaults.
  - `materials.py` caches `[]` permanently if called before SW connects on a non-default install path; loads duplicate multi-language `.sldmat` packs and doesn't unescape XML entities.
  - `patterns.py` `_dead_feature` ignores rebuild errors/partial failures, and `NON_BODY_FEATURE_TYPES` misses weldment/sheet-metal/folder types.
  - `holes.py` hardcodes `ISO = 8` (no ANSI/DIN/JIS), fails to refresh `face` COM ref when `HoleWizard5` returns `None`, and reports sketch-local coords in error messages.
  - `delete_feature(delete_children=True)` is non-atomic (children deleted before target with no rollback).
  - **Functional gaps:** No multi-body `combine_bodies`/`split_body`, no draft angles or thin-wall extrudes, no `up_to_surface`/`up_to_vertex` end conditions, no variable fillets or 2-distance chamfers, no guide curves on loft, no body mirroring.

---

## 4. Sheet Metal

- **Files:** `tools/sheet_metal.py` (1,633 lines), `core/sw/sheet_metal.py` (218 lines).
- **How it works:**
  - Full 12-tool suite: `sheet_metal_base_flange` (open or closed profile verified via union-find + degree graph), `convert_to_sheet_metal` (with `thickness <= min(bbox)/4` hang guard), `edge_flange` (2-stage create + `ModifyDefinition` + `sk.define_and_report` on SW's auto-sketch), `miter_flange` (matches perpendicular straight edge to open profile), `tab` (2-side thicken retry), `hem` (`open`/`closed`/`teardrop`), `sketched_bend` (`CreateDefinition(35)` + empirical fixed-side probe), `forming_tool` (discovers `.sldftp` in Design Library, flips via opposite-face translation, closes `.sldftp` afterward), `flatten`/`unflatten`, `get_sheet_metal_info` (measures clean docs on hidden temp copy to preserve dirty flag, reads bends geometrically via coaxial cylindrical face pairs).
  - **`export_flat_pattern_dxf`:** Exports twice (`bend_lines=True` vs `False`) into temp dir, diffs `LINE` entities and `MTEXT`/`TEXT` bend notes in pure Python, rewrites their group-8 layer to `BEND`, and injects a valid `AcDbLayerTableRecord` with updated `$HANDSEED` — guaranteeing laser cutters on layer `0` never cut bend lines/notes.
- **Confirmed Defects / Limitations:**
  - `convert_to_sheet_metal` schema `required` omits `thickness` and `bend_edges`.
  - `tab` wrong-side check uses smallest overall bbox extent (`extents[2]`), which breaks once a part has bends/flanges.
  - `export_flat_pattern_dxf` overwrites target `path` *before* checking `$INSUNITS` match; swallows COM/unit-switch root cause in broad `except Exception`.
  - `_bend_list` only detects cylindrical coaxial face pairs (misses lofted bends or notched bends).
  - **Functional gaps:** No lofted bends, no corner relief/rip tools, no rolled hem, no jog/vent/gusset sheet metal features.

---

## 5. Weldments & Structural Members

- **Files:** `tools/weldments.py` (252 lines), `core/sw/weldments.py` (112 lines).
- **How it works:**
  - `structural_member` (`timeout=300`): discovers `.sldlfp` profile libraries under `%ProgramData%\SOLIDWORKS\SOLIDWORKS <year>\weldment profiles`, validates size configs via `app.GetConfigurationNames(path)`, inserts `WeldmentFeature` if absent, creates one `StructuralMemberGroup`, invokes `InsertStructuralWeldment5`, closes `.sldlfp` in `finally`, and rolls back on failure/errors.
  - `get_cut_list`: calls `SolidBodyFolder.UpdateCutList()`, walks `CutListFolder` sub-features, reads resolved `LENGTH`/`DESCRIPTION`/`MATERIAL`/`ANGLE1`/`ANGLE2` properties via `Get6`, and computes exact tip-to-tip body lengths via `IBody2.GetExtremePoint`.
- **Confirmed Defects / Limitations:**
  - `structural_member` puts all segments into **one** `StructuralMemberGroup` (cannot handle multi-group disconnected/non-parallel frames in one call), discards `sk.require_defined`'s note, and `size` normalization (`replace("x", " x ")`) is case-sensitive.
  - `get_cut_list` claims `"Read-only."` despite calling `UpdateCutList()` (mutating the model), and cannot compute true arc length of curved members.
  - **Functional gaps:** No gussets, no end caps, no trim/extend structural member tool, no custom `.sldlfp` profile generator.

---

## 6. Assemblies, Mates & Kinematics

- **Files:** `tools/assembly.py` (704 lines), `tools/mates.py` (785 lines), `core/assembly.py` (852 lines), `core/sw/assembly.py`, `core/sw/mates.py`, `tools/inspection.py`.
- **How it works:**
  - **Components:** `add_component` (`timeout=300`), `move_component` (absolute/relative Euler or axis-angle via `Transform2.ArrayData`), `set_component_fixed`, `set_component_visibility`, `set_subassembly_solving` (`rigid`/`flexible` via `CompConfigProperties4`), `delete_component`, `replace_component` (checks filename collisions across open docs, categorizes `mates_kept`/`mates_broken`/`mates_gone`), `create_exploded_view` (strips SW 2026 `Chain1`, verifies direction empirically, checks stray movement), `show_exploded`.
  - **Unified Reference System (`core/assembly.py:resolve_reference`):** Addresses faces, edges, vertices, sketch points/segments, planes, axes, and origins in global assembly coordinates across nested sub-assemblies (`Sub-1/Part-1`).
  - **Mates:** `add_mate` supports 7 types (`coincident`, `concentric`, `perpendicular`, `parallel`, `tangent`, `distance` [with optional `minimum`/`maximum` limits], `angle`), deletes mate on new rebuild/mate errors. `edit_mate` includes SW 2026 angle-mate `FlipDimension` side verification.
  - **Kinematic Stepping (`step_mate`):** Steps distance/angle mate across up to 200 target values (with `max_change` subdivision up to 2,000 sub-moves), respects `max_seconds` time budget (`5..50s`), optionally runs `check_interference` and captures viewport PNGs per step without overwriting existing files.
  - **Inspection:** `measure_distance` computes exact analytic plane-plane, cylinder-cylinder, plane-cylinder, and plane-point geometry in assembly coordinates alongside `IMeasure`; `check_interference` wraps `InterferenceDetectionManager`.
- **Confirmed Defects / Limitations:**
  - **Mate-folder blindness (`core/assembly.py:248-282`):** `mate_rows` and `mate_error_codes` do not recurse into `FtrFolder` mate folders (unlike `mate_features`) and report folders as phantom mates.
  - **Angle-mate rollback & alignment edit bug (`tools/mates.py:414-443`):** `restore_old` hardcodes `FlipDimension=False`, and alignment-only edits on angle mates can falsely trigger `on_other_side()`.
  - `add_mate` lacks `bool`/`isfinite` checks on `value`, silently takes `abs(distance)` for negatives, and ignores rotations/flexible sub-assembly motion in `moved`.
  - `measure_distance` ignores `tolerance` in assembly mode, discards `tolerance=0`, and refuses `between="edges"` in assemblies.
  - **Functional gaps:** No mechanical mates (gear, rack-pinion, cam, screw, slot, width, symmetric, path), no linear/circular component patterns, no assembly-level cuts/holes.

---

## 7. Engineering Drawings & Annotations

- **Files:** `tools/drawings.py` (1,134 lines), `tools/annotations.py` (828 lines), `core/drawing.py` (661 lines), `core/sw/drawing.py` (511 lines).
- **How it works:**
  - **Drawing Creation (`create_drawing`, `timeout=300`):** Supports 1st-angle (ISO) and 3rd-angle (ANSI) projection, custom axis-aligned `front_direction`/`up`, automatic standard scale selection (`10:1`..`1:100`), 2-pass spread/grid settlement (`_grid` + `_settle` using measured `GetOutline`), optional rotated/auto-scaled isometric view, and optional model-dimension import (`InsertModelAnnotations3`).
  - **Sheets & Views:** `add_sheet` (blank or clipboard-copied across drawings with rollback and dangling-dim parity report), `activate_sheet`, `add_section_view` (Liang-Barsky box clip + auto free-space placement), `add_detail_view` (circle outline intersection + position centering), `move_drawing_view` (respects/breaks alignment, reverts if any dependent view goes off-sheet), `list_drawing_views` (exposes `E1..En` edges, `P1..Pm` points, dimensions, dangling dims).
  - **Annotations:** `add_drawing_dimension` (batch `more`, auto-staggered placement, duplicate detection via `app.IsSame`, rollback on `ToolError`), `arrange_dimensions` (`AlignDimensions` + off-sheet mirroring), `add_center_marks` (filters coaxial circles normal to view), `add_centerlines` (with edge-cache warmup + raw `DISPATCH_METHOD`), `set_dimension_precision` (atomic multi-dim rollback), `set_dimension_style` (`radius`/`diameter`, RGB `COLORREF`), `set_title_block` (2×6 general table with defaults), `add_bom_table` / `add_bom_column` (with `$PRP:` detection) / `add_balloons` (`AutoBalloon5`).
  - **PDF Export (`export_pdf`, `group="export"`, `timeout=300`):** Atomic temp-file write + `%PDF-` header check + page count estimate.
- **Confirmed Defects / Limitations:**
  - **Title-block collision bug (`tools/drawings.py:123-125`):** `_corner_holds_a_view` misses the bottom-right main view (3rd-angle + `end_view="left"`).
  - **Stale outline in `move_drawing_view` (`tools/drawings.py:1035`):** Calls `sw_redraw` instead of `sw_refresh_views`, failing on minimized detail views.
  - **BOM multi-sheet scoping bug (`core/drawing.py:559-598`):** `tables(drawing)` walks all sheets instead of the active sheet.
  - **Short-name dimension collisions (`tools/annotations.py:159,255,480`):** Keying by `FullName.split("@")[0]` breaks duplicate check, rollback, `arrange_dimensions`, and `set_dimension_precision` when two features share `D1`.
  - **Angular dangling dims multiplied by 1000 (`core/drawing.py:138-139`).**
  - **Performance:** `free_spot` scans ~245k grid points on A0; `add_drawing_dimension(more=...)` rebuilds on every item instead of once per batch.
  - **Functional gaps:** No GD&T feature control frames or datum symbols, no surface finish/weld symbols, no notes/leaders, no custom `.slddrt`/`.sldbomtbt` template selection, no broken/crop/auxiliary views.

---

## 8. Export & Knowledge Base

- **Files:** `tools/export.py` (236 lines), `core/sw/export.py` (102 lines), `tools/guide.py` (44 lines), `core/knowhow.py` (87 lines), `know_how.md` (250 lines).
- **How it works:**
  - `export_step`: toggles `swStepAP` (214/203), saves silent copy, validates `ISO-10303-21` header, counts solids/surfaces/components/colors from STEP text.
  - `export_stl`: saves/restores all 9 STL preferences, exports binary/ASCII with coarse/fine/custom `(deviation, angle)`, parses STL mesh in pure Python to verify non-zero valid triangles and compare `file_box_mm` vs `model_box_mm`.
  - `solidworks_guide`: dynamically registers group `"guide"` tied to `"know_how"` setting; serves `know_how.md` sections and recipes A–H.
- **Confirmed Defects / Limitations:**
  - `export_step` computes `stamp_before` at L48 and never checks it (stale pre-existing file not detected); lacks `overwrite` guard (as does `export_stl`).
  - `know_how.md` still has all 8 recipes marked `(draft)` and is re-read from disk on every call.
  - **Functional gaps:** No Parasolid (`.x_t`/`.x_b`), IGES, OBJ, 3MF, glTF, or 3D PDF export.
