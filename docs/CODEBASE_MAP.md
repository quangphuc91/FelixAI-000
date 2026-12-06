# FelixAI – Complete Codebase Map

> **Verification Status:** 100% source-verified. Baseline `00f59d3` (v0.5.3), synced through FelixAI M4 (AESI PDM `C:\AESI` & US/ANSI Inch standards: `core/standards.py`, ANSI A–E drawings, AESI Materials & 3-level Weldment Profiles, ANSI Inch Hole Wizard).

---

## 1. Repository Layout & Line Count Summary

| Directory / Group | Files | Exact Lines | Purpose |
| :--- | :---: | :---: | :--- |
| Root & `.github/` | 6 | 145 | `README.md` (65), `LICENSE` (21), `glama.json` (4), `Install SolidWorks MCP.cmd` (6), `.github/ISSUE_TEMPLATE/*` (45), `files/.python-version` (1) |
| `files/` scripts & config | 5 | 701 | `setup.ps1` (642), `pyproject.toml` (29), `TESTING.md` (25), `Uninstall SolidWorks MCP.cmd` (5), `uv.lock` (frozen lockfile) |
| `files/solidworks_mcp/` (top-level) | 7 `.py` + 1 `.md` | 995 `.py` + 250 `.md` | Entrypoints, MCP server, client registration, diagnostics, AI know-how |
| `files/solidworks_mcp/core/` | 37 `.py` | 7,920 | Execution frame, concurrency, safety, COM helpers, CAD domain engines, pure layout/DXF/library helpers |
| `files/solidworks_mcp/core/sw/` | 23 `.py` | 2,121 | Low-level mutating SOLIDWORKS COM adapters by domain |
| `files/solidworks_mcp/tools/` | 28 `.py` | 10,604 | 121 MCP `@tool` definitions across 27 functional modules |
| **Total Python Code** | **95 `.py`** | **21,640** | Complete server implementation |

---

## 2. Top-Level Package (`files/solidworks_mcp/`)

| File | Lines | Responsibility | Key Symbols |
| :--- | ---: | :--- | :--- |
| `__init__.py` | 7 | Package metadata | `__version__`, `__author__ = "Adino Myerson"` |
| `__main__.py` | 5 | `python -m solidworks_mcp` entrypoint | Calls `cli.run()` |
| `version.py` | 3 | Single source of version | `__version__ = "0.5.3"` |
| `cli.py` | 20 | CLI dispatcher (`""`, `doctor`, `doctor --check`) | `run()`, `USAGE` |
| `main.py` | 124 | MCP STDIO server, group filtering, worker/lock dispatch, text capping | `server`, `list_tools()`, `call_tool()`, `instructions()`, `main()`, `run()` |
| `apps.py` | 310 | AI client MCP config editor (`register`, `unregister`, `snippet`) | `desktop_configs()`, `gemini_settings()`, `antigravity_config()`, `claude_code_config()`, `vscode_config()`, `register()`, `unregister()`, `server_entries()` |
| `doctor.py` | 513 | Standalone health check, redacted report writer, live CAD build verifier (`--check`) | `Report`, `redact()`, `check_system()`, `check_packages()`, `check_server()`, `check_settings()`, `check_app_configs()`, `check_solidworks()`, `install_check()` |
| `know_how.md` | 250 | AI operator handbook (`In short`, workflow, 8 draft recipes A–H, pitfalls, error codes) | Parsed by `core/knowhow.py` |

---

## 3. Core Infrastructure & Domain Engines (`files/solidworks_mcp/core/`)

| File | Lines | Responsibility | Key Classes, Constants & Functions |
| :--- | ---: | :--- | :--- |
| `__init__.py` | 1 | Package docstring | — |
| `api.py` | 41 | Public facade contract (`API_VERSION = 1`) for all `tools/` | Re-exports `tool`, `ok`, `ToolError`, `Err`, `Context`, `registered_tools`, `load_errors`, all domain modules, `sw`, COM helpers |
| `assembly.py` | 832 | Assembly component hierarchy, 3D transforms, faces/edges/vertices/sketches in assembly coords, reference resolution/selection, mate tree (recursive `FtrFolder`), interference detection | `components()`, `all_components()`, `find_component()`, `top_level_component()`, `component_row()`, `face_info()`, `edge_info()`, `vertex_info()`, `sketch_point_rows()`, `sketch_segment_rows()`, `resolve_reference()`, `select_reference()`, `positions()`, `moved_since()`, `mate_features()`, `mate_rows()`, `mate_error_codes()`, `mate_problems()`, `delete_mate()`, `interferences()` |
| `autosave.py` | 236 | Interval-based in-place auto-save & `_vN` versioning for server-created `.sldprt` files | `after()`, `saving()`, `user_files_allowed()`, `version_path()`, `forget()`, `PARTS` |
| `backup.py` | 462 | Copy-first protection for user originals (`~/FelixAI backups/`) before edits/saves/replaces | `before()`, `after()`, `folder()`, `changes()`, `active_this_call()`, `may_save()`, `saved_by_server()`, `READ_ONLY`, `SAVING_TOOLS`, `FOLDER_NAME` |
| `capture.py` | 390 | Viewport capture, custom camera direction, section views, cropping/zoom, white background, view state restore | `capture()`, `view_state()`, `restore_view()`, `_set_direction()`, `_native_size()`, `VIEW_NAMES`, `STANDARD_VIEWS` |
| `com.py` | 154 | Late-bound COM helpers, error classification, per-call cache lifecycle | `value()`, `byref_int()`, `null_object()`, `call_token()`, `at_call_end()`, `end_call()`, `GONE`, `BUSY`, `gone_code()`, `busy_code()`, `doc_type()`, `doc_title()`, `doc_path()`, `same_path()`, `open_documents()`, `plane_feature_name()` |
| `connection.py` | 177 | Singleton `SldWorks.Application` lifecycle, version gating (`MIN_MAJOR = 30`), post-error health probe | `Connection`, `connection`, `connect()`, `alive()`, `after_error()`, `gone()`, `check_version()`, `year_of()`, `major_of()` |
| `dialogs.py` | 114 | Win32 `EnumWindows` modal dialog detector (ignores progress windows) | `find_dialogs()`, `describe()`, `_texts()`, `_is_progress()` |
| `dimensions.py` | 342 | Multi-configuration dimension write/read/restore safety plans & weldment derived-config awareness | `Where`, `ACTIVE`, `EVERY`, `owner()`, `where()`, `set_value()`, `values()`, `restore()`, `value_in()`, `configuration_names()`, `active_name()` |
| `document.py` | 98 | Default template lookup, template metadata, scoped doc length-unit switching, silent save/open | `template()`, `template_info()`, `length_unit_during()`, `save_in_place()`, `load()`, `TEMPLATE_PREFS`, `OPEN_TYPES`, `UNIT_SYSTEMS`, `LENGTH_UNITS`, `STANDARDS` |
| `drawing.py` | 796 | Drawing sheets, views, Model↔View↔Sheet↔Sketch transforms, visible entity/point indexing, dimensions (`full_name`), dangling checks, 2-stage coarse→fine `free_spot`, active-sheet `sheet_tables`, title tables, balloons, `to_mm` | `SHEETS`, `SCALES`, `VIEW_TYPES`, `DIM_KINDS`, `TITLE_ROWS`, `to_mm()`, `sheet_names()`, `sheet_size()`, `to_view()`, `view_to_sheet()`, `view_to_sketch()`, `view_entities()`, `dimension_rows()`, `dangling_dimensions()`, `free_spot()`, `tables()`, `sheet_tables()`, `title_table()`, `table_box()`, `balloons()` |
| `drawing_layout.py` | 150 | Pure orthographic drawing layout math & shared title-block geometry constants (no COM) | `STANDARD_VIEWS`, `ISO_AXES`, `END_VIEWS`, `TITLE_BLOCK_MARGIN_M`, `TITLE_BLOCK_COL_WIDTHS_M`, `TITLE_CORNER`, `axis_vector()`, `cross()`, `main_view_plan()`, `slots()`, `corner_holds_a_view()`, `grid()`, `packed_places()`, `fits_spread()` |
| `dxf.py` | 135 | Pure-Python DXF parser & flat-pattern `BEND` layer rewriter (`$INSUNITS`, `$HANDSEED`, `AcDbLayerTableRecord`) | `BEND_LAYER`, `TEXT_ENTITIES`, `DXF_UNITS`, `dxf_unit()`, `dxf_lines()`, `dxf_texts()`, `drop_texts()`, `bend_layer()`, `final_dxf()` |
| `files.py` | 41 | Protected folder (`protected_paths`) write guard | `protected_root()`, `check_writable()`, `_norm()` |
| `geometry.py` | 283 | View-independent 3D body/face/edge queries, closest-point picking, Rodrigues arc midpoint, face/edge geometry extraction | `FACE_POINT_TOLERANCE_M`, `PICK_TOLERANCE_M`, `faces_at_point()`, `edge_at()`, `nearest_edges()`, `parallel_to_plane()`, `solid_bodies()`, `all_faces()`, `all_edges()`, `face_at_point()`, `edge_geometry()`, `face_geometry()`, `rotate()` |
| `groups.py` | 60 | Tool group switchboard & dynamic group registration (`guide`) | `GROUPS`, `ALWAYS_ON`, `OFF_BY_DEFAULT`, `add_group()`, `is_on()`, `refusal()`, `reports()` |
| `headless.py` | 72 | Non-Windows stand-in modules for 11 Win32/pywin32 packages | `NAMES`, `NotOnWindows`, `_StandIn`, `install()`, `active()`, `refusal()` |
| `images.py` | 76 | Pure-stdlib 24/32-bit BMP parser & RGB PNG encoder with crop/pad | `bmp_size()`, `bmp_to_png()` |
| `install.py` | 113 | SOLIDWORKS executable & template discovery via Registry and common paths | `find_exe()`, `exe_version()`, `find_template()`, `info()`, `TEMPLATE_FILES` |
| `knowhow.py` | 103 | Markdown parser & topic matcher for `know_how.md` with mtime-keyed cache | `clear_cache()`, `enabled()`, `topics()`, `summary()`, `matches()`, `find()` |
| `library.py` | 35 | Shared SOLIDWORKS ProgramData library discovery (forming tools, weldment profiles) | `library_years()`, `find_library()` |
| `loading.py` | 36 | Isolated dynamic module loader with partial-registration rollback | `load_modules()` |
| `lock.py` | 79 | Process-wide Windows Named Mutex (`Local\solidworks-mcp-call`) + temp note | `CallLock`, `locked()`, `NAME`, `NOTE` |
| `log.py` | 92 | Per-PID `SafeRotatingFileHandler` + 7-day log pruning | `SafeRotatingFileHandler`, `file_for()`, `log_path()`, `prune()`, `setup()` |
| `model.py` | 355 | Solid body count, volume, tree walking (skipping localized standard planes), rebuild errors, dead-feature deletion, active-sketch guards, sketch-usage checks | `solid_body_count()`, `volume_mm3()`, `tree_features()`, `last_feature_name()`, `feature_error()`, `rebuild_errors()`, `new_rebuild_errors()`, `rebuild()`, `delete_feature()`, `feature_problem()`, `remove_new_features()`, `has_active_sketch()`, `require_closed_sketch()`, `close_and_select_sketch()`, `refuse_used_sketches()` |
| `planes.py` | 314 | Localized standard plane & origin resolver via `OriginProfileFeature` + `IRefPlane.Transform` normal extraction (LRU 64) | `word_of()`, `typed()`, `_normal_axis()`, `_walk()`, `fallback_name()`, `fallback_origin_point()`, `select()`, `select_origin()`, `feature()` |
| `registry.py` | 90 | `@tool` decorator, `ToolDef` dataclass, strict schema/signature validation | `NEEDS`, `ToolDef`, `TOOLS`, `LOAD_ERRORS`, `load_errors()`, `tool()` |
| `results.py` | 125 | `Err` codes, `Result`, `ToolError`, `ok()`, compact JSON, whole-record list pruning | `SUPPORT_LINE`, `Err`, `Result`, `ToolError`, `ok()`, `shorten_records()`, `cap_text()` |
| `runner.py` | 227 | Central 12-step call pipeline, `Context`/`GuardedContext`, fuzzy input error hints | `Context`, `GuardedContext`, `run()`, `_run_call()`, `_check_needs()`, `_gone()` |
| `selecting.py` | 190 | SHA-1 geometry stamps (`_listed`), stale ID validation, `tolerance_m` validation, face selection & row formatters | `stamp_of()`, `geometry_stamp()`, `remember_listing()`, `check_ids()`, `tolerance_m()`, `edge_row()`, `face_row()`, `check_edge_filters()`, `edge_passes()`, `pick_faces()` |
| `selfcheck.py` | 69 | Startup & per-SW-PID compatibility warnings (`TESTED_MAJOR = 34`, `"english"`) | `startup()`, `solidworks()` |
| `settings.py` | 109 | `settings.json` loader over `DEFAULTS` (AESI/US defaults: `inch`, `third`, `B`, `ansi_inch`, `C:\AESI`), writable home folder fallback | `DEFAULTS`, `home()`, `user_file()`, `load()`, `set_override()` |
| `sketch.py` | 1,211 | Sketch state engine: persistent drawing-order IDs (`_order`), `AddToDB`, silent dimensions, deferred `DrawnN` sizing, `claim_drawn`, `give_way`/`restore_drawn` conflict resolution, `free_entities`, `sizes_missing`, `auto_define`, `require_defined`, `tie_to_origin` | `active_sketch()`, `check_input()`, `exact_input()`, `silent_dimensions()`, `segment_key()`, `segments()`, `new_entity_ids()`, `defined()`, `free_entities()`, `pend_size()`, `apply_sizes()`, `claim_drawn()`, `give_way()`, `restore_drawn()`, `auto_define()`, `define_before_closing()`, `require_defined()`, `define_and_report()`, `tie_to_origin()`, `add_horizontal_vertical()` |
| `standards.py` | 254 | AESI PDM vault (`C:\AESI`) & SOLIDWORKS File Locations (`swconst.tlb`) resolver for US/ANSI templates, sheet formats, BOM/table templates, material DBs, weldment profiles & stamps | `FILE_LOCATION_PREFS`, `profile()`, `is_us()`, `standards_root()`, `default_projection()`, `default_sheet_size()`, `default_hole_standard()`, `normalize_sheet_size()`, `search_dirs()`, `find_template()`, `find_sheet_format()`, `find_table_template()`, `find_stamp()`, `material_databases()`, `weldment_profile_roots()`, `summary()` |
| `uiguard.py` | 64 | Reference-counted `app.CommandInProgress` guard | `enter()`, `leave()`, `depth()`, `unwind()` |
| `units.py` | 86 | Length unit parsing/conversion (`mm`, `cm`, `m`, `inch`, `ft`) & 500 m size guard | `TO_METRES`, `ALIASES`, `parse()`, `check()`, `to_m()`, `from_m()`, `check_size()`, `size_m()`, `default()`, `set_default()` |
| `worker.py` | 159 | Single-thread STA `ThreadPoolExecutor`, timeout/dialog watchdog, job abandonment | `Worker`, `worker`, `WorkerError` |

---

## 4. Low-Level SOLIDWORKS COM Adapters (`files/solidworks_mcp/core/sw/`)

| File | Lines | Exact Wrapped SOLIDWORKS COM APIs |
| :--- | ---: | :--- |
| `__init__.py` | 6 | Re-exports all 22 submodules |
| `appearance.py` | 28 | `MaterialPropertyValues` (`VT_ARRAY\|VT_R8`), `GetModelMaterialPropertyValues("")` |
| `assembly.py` | 209 | `OpenDoc6`, `ActivateDoc3`, `AddComponent5`, `Select4`, `FixComponent`, `UnfixComponent`, `DeleteSelection2`, `Transform2.ArrayData`, `GetSuppression2`, `CompConfigProperties4`, `Visible`, `GetConfigurationNames`, `GetActiveConfigurationName`, `ReplaceComponents2`, `GetExplodedViewNames2`, `CreateExplodedView`, `AddExplodeStep2`, `GetExplodeStep`, `DeleteExplodeStep`, `ShowExploded2`, `Extension.IsExploded` (`VT_BYREF\|VT_BSTR`) |
| `cad_advanced.py` | 150 | `ISketchManager.Insert3DSketch`, `CreateLine` (3D), `IFeatureManager.InsertCombineFeature` (`SWBODYADD/CUT/INTERSECT` Marks 1/2), `InsertDeleteBody2`, `SketchOffset2`, `SketchUseEdge3`/`SketchUseEdge2`, `IModelDoc2.SketchMirror` (Marks 1/2) |
| `common.py` | 32 | `ClearSelection2(True)`, `ForceRebuild3(True)`, `GraphicsRedraw2()`, `Extension.SelectByID2` |
| `documents.py` | 110 | `NewDocument`, `ShowNamedView2`, `ViewZoomtofit2`, `OpenDoc6`, `ActivateDoc3`, `GetDependencies2`, `SaveAs` / `Extension.SaveAs` / `Extension.SaveAs2`, `CloseDoc`, `CustomPropertyManager` (`GetNames`, `Get6`, `GetType2`, `Add3`, `Delete2`) |
| `drawing.py` | 531 | `NewDocument`, `SetupSheet5`, `NewSheet4` (custom `.slddrt`), `ActivateSheet`, `Create1stAngleViews2`, `Create3rdAngleViews2`, `CreateDrawViewFromModelView3`, `CreateUnfoldedViewAt3`, `InsertModelAnnotations3`, `CreateSectionViewAt5`, `CreateDetailViewAt4`, `InsertTableAnnotation2`, `InsertBomTable4` (`.sldbomtbt`), `InsertColumn2`, `SetColumnCustomProperty`, `SetColumnTitle2`, `AutoBalloon5`, `AlignDimensions`, `InsertCenterMark3`, raw `DISPATCH_METHOD` `InsertCenterLine2`, raw `DISPATCH_PROPERTYPUT` `table.Text`, `SaveBMP(1,1)` refresh trick, `PasteSheet`, `SaveAs` (PDF) |
| `drawing_tables.py` | 196 | `ISheet.InsertRevisionTable2`/`InsertRevisionTable`, `IRevisionTableAnnotation.AddRevision`, `IView.InsertWeldmentTable`, `IView.InsertHoleTable2` (Mark 1 origin / Mark 2 holes), `ISketchManager.MakeSketchBlockFromFile` (`LinkedToFile=False`), `IModelDoc2.InsertNote` |
| `editing.py` | 27 | `IDisplayDimension.GetDimension2(0)`, `IDimension.SetSystemValue3`, `Extension.DeleteSelection2` |
| `equations.py` | 50 | `GetEquationMgr`, `Add2`, `Delete`, raw `DISPATCH_PROPERTYPUT` `mgr.Equation(i)` |
| `export.py` | 102 | `Get/SetUserPreferenceIntegerValue` (STEP AP 75, STL quality 78, STL unit 211), `Get/SetUserPreferenceToggle` (STL 69/70/71/72/191), `Get/SetUserPreferenceDoubleValue` (STL 2/3), `Extension.SaveAs` (copy+silent) |
| `features.py` | 85 | `FeatureExtrusion2` (23p/20p) → `FeatureExtrusion3`, `FeatureCut3` → `FeatureCut4`, `FeatureFillet3` (14p) → `SimpleFillet`, `InsertFeatureChamfer` |
| `holes.py` | 46 | `CreateSelectData` + `face.Select4`, `FeatureManager.HoleWizard5` (27 args, `ISO=8`), `DeleteSelection2(2)` |
| `inspection.py` | 36 | `Select4`, `Extension.CreateMeasure` (`ArcOption=1`, `Calculate(None)` / `Calculate` fallback) |
| `materials.py` | 6 | `doc.SetMaterialPropertyName2("", database, name)` |
| `mates.py` | 55 | `asm.AddMate5`, `feat.GetDefinition` + `feat.ModifyDefinition`, `feat.SetSuppression2` |
| `patterns.py` | 69 | `SelectByID2`, `Select4`, `InsertAxis2`, `FeatureLinearPattern3` → `FeatureLinearPattern2`, `FeatureCircularPattern4` → `FeatureCircularPattern3`, `InsertMirrorFeature2` → `InsertMirrorFeature` |
| `selection.py` | 13 | `edge.Select4(True, null_object())`, `SelectionManager.GetSelectedObjectCount2(-1)` |
| `shapes.py` | 105 | `FeatureRevolve2`, `InsertCutSwept5`, `InsertProtrusionSwept4`, `InsertCutBlend`, `InsertProtrusionBlend2`, `InsertFeatureShell`, `SelectionManager` face filtering |
| `sheet_metal.py` | 218 | `InsertSheetMetalBaseFlange2`, `InsertConvertToSheetMetal2`, `SetSuppression2`, `SheetMetalFeatureData` (`KFactor`, `BendAllowanceType`, `SetOverrideDefaultParameter2`, `ModifyDefinition`), `SaveAs`/`OpenDoc6` copy helpers, `InsertSketchForEdgeFlange` + `InsertSheetMetalEdgeFlange2` + `ModifyDefinition`, `CreateDefinition(35)` + `CreateFeature` (sketched bend), `InsertSheetMetalHem2`, `InsertFormToolFeature`, `InsertSheetMetalMiterFlange`, `IPartDoc.ExportToDWG2` |
| `sketch_define.py` | 61 | `Select4`, `RelationManager.GetRelations`/`DeleteRelation`/`GetRelationsCount`, `AddHorizontalDimension2`, `AddVerticalDimension2`, `AddDimension2`, `GetAnnotation.Select2` + `EditDelete`, `FeatureManager.MakeStyledCurves2`, `EditUndo2(1)` |
| `sketch_draw.py` | 103 | `CreateLine`, `CreateCircle`, `CreateCornerRectangle`, `CreateArc`, `CreateSketchSlot`, `CreatePoint`, `CreateCenterLine`, `SketchAddConstraints`, `EditDelete` |
| `sketches.py` | 99 | `SelectByID2` (with `planes` i18n fallback), `InsertSketch2`, `SketchManager.InsertSketch`, `InsertRefPlane`, `FullyDefineSketch` (with origin mark 6), `EditSketch` |
| `surfaces.py` | 27 | `doc.GetBodies2(1, False)` (sheet bodies), `FeatureManager.FeatureExtruRefSurface2` |
| `weldments.py` | 112 | `app.GetConfigurationNames`, `InsertWeldmentFeature`, `UpdateCutList`, `CustomPropertyManager.Get6`, `CreateStructuralMemberGroup`, `InsertStructuralWeldment5`, `IBody2.GetExtremePoint` |

---

## 5. MCP Tool Modules (`files/solidworks_mcp/tools/`)

| File | Lines | Tools | Group(s) | Registered Tool Names |
| :--- | ---: | :---: | :--- | :--- |
| `__init__.py` | 15 | — | — | Loads 27 `MODULES` + any `dev_*.py` via `core/loading.py` |
| `annotations.py` | 867 | 11 | `drawing` | `add_drawing_dimension`, `arrange_dimensions`, `add_center_marks`, `add_centerlines`, `set_dimension_precision`, `delete_drawing_dimension`, `set_dimension_style`, `set_title_block`, `add_bom_column`, `add_bom_table`, `add_balloons` |
| `appearance.py` | 209 | 2 | `features` | `set_color`, `get_color` |
| `assembly.py` | 704 | 12 | `assembly` | `list_components`, `list_component_faces`, `list_component_sketches`, `add_component`, `set_subassembly_solving`, `set_component_visibility`, `set_component_fixed`, `move_component`, `delete_component`, `replace_component`, `create_exploded_view`, `show_exploded` |
| `cad_advanced.py` | 357 | 8 | `sketch` (6), `features` (2) | `create_3d_sketch`, `draw_3d_line`, `draw_3d_polyline`, `offset_sketch_entities`, `convert_entities`, `mirror_sketch_entities`, `combine_bodies`, `delete_keep_bodies` |
| `connection.py` | 28 | 2 | `core` | `connect_solidworks`, `get_solidworks_info` |
| `documents.py` | 418 | 10 | `core` | `create_new_part`, `create_new_assembly`, `open_document`, `save_document`, `close_document`, `get_document_info`, `copy_file`, `list_open_documents`, `set_custom_properties`, `list_custom_properties` |
| `drawings.py` | 1,032 | 8 | `drawing` (7), `export` (1) | `create_drawing`, `list_drawing_views`, `add_sheet`, `activate_sheet`, `add_section_view`, `add_detail_view`, `move_drawing_view`, `export_pdf` |
| `drawing_tables.py` | 328 | 5 | `drawing` | `add_revision_table`, `add_weldment_cut_list`, `add_hole_table`, `add_drawing_stamp`, `add_drawing_note` |
| `editing.py` | 313 | 4 | `features` | `list_features`, `list_dimensions`, `set_dimension`, `delete_feature` |
| `equations.py` | 251 | 3 | `features` | `list_equations`, `set_equation`, `delete_equation` |
| `export.py` | 236 | 2 | `export` | `export_step`, `export_stl` |
| `features.py` | 310 | 4 | `features` | `extrude_sketch`, `cut_extrude`, `fillet_edges`, `chamfer_edges` |
| `guide.py` | 44 | 1 | `guide` | `solidworks_guide` |
| `holes.py` | 355 | 1 | `features` | `hole_wizard` |
| `inspection.py` | 299 | 2 | `core` (1), `assembly` (1) | `measure_distance`, `check_interference` |
| `materials.py` | 163 | 2 | `features` | `list_materials`, `set_material` |
| `mates.py` | 781 | 7 | `assembly` | `add_mate`, `list_mates`, `edit_mate`, `suppress_mate`, `unsuppress_mate`, `delete_mate`, `step_mate` |
| `measuring.py` | 82 | 1 | `core` | `measure_part` |
| `patterns.py` | 417 | 3 | `features` | `linear_pattern`, `circular_pattern`, `mirror_feature` |
| `selection.py` | 258 | 5 | `core` | `list_faces`, `list_edges`, `clear_selection`, `select_edges`, `select_faces` |
| `shapes.py` | 399 | 4 | `features` | `revolve_sketch`, `sweep`, `loft`, `shell` |
| `sheet_metal.py` | 1,475 | 12 | `sheetmetal` | `flatten`, `unflatten`, `export_flat_pattern_dxf`, `miter_flange`, `tab`, `forming_tool`, `hem`, `sketched_bend`, `edge_flange`, `sheet_metal_base_flange`, `convert_to_sheet_metal`, `get_sheet_metal_info` |
| `sketch_define.py` | 803 | 5 | `sketch` | `list_sketch_entities`, `add_sketch_relation`, `add_sketch_dimension`, `fully_define_sketch`, `fit_spline` |
| `sketch_draw.py` | 511 | 9 | `sketch` | `draw_line`, `draw_polyline`, `draw_circle`, `draw_rectangle`, `draw_arc`, `draw_polygon`, `draw_slot`, `draw_point`, `draw_centerline` |
| `sketches.py` | 291 | 6 | `sketch` | `create_sketch`, `create_sketch_on_face`, `create_offset_plane`, `close_sketch`, `edit_sketch`, `get_sketch_status` |
| `surfaces.py` | 69 | 1 | `features` | `extrude_surface` |
| `units.py` | 14 | 1 | `core` | `set_units` |
| `views.py` | 55 | 1 | `core` | `capture_view` |
| `weldments.py` | 228 | 2 | `features` | `structural_member`, `get_cut_list` |
