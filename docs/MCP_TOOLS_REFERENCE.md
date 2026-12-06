# FelixAI – MCP Tools Reference (100% Source-Verified)

> **Verification Status:** Every single one of the **121 tools**, its `group`, `needs`, `clears_selection`, `writes`, `timeout`, required parameters, optional parameters, and accepted enum values was verified directly against the `@tool(...)` decorators and Python signatures in `files/solidworks_mcp/tools/*.py`.

---

## 1. Group Overview & Settings Control

Groups can be toggled via `%APPDATA%\solidworks-mcp\settings.json` (`"groups": {"assembly": false}`).

| Group | Tools | Switch Behavior |
| :--- | :---: | :--- |
| `core` | 21 | Always on (`ALWAYS_ON`) |
| `sketch` | 20 | On by default |
| `features` | 26 | On by default |
| `sheetmetal` | 12 | On by default |
| `assembly` | 20 | On by default |
| `drawing` | 18 | On by default |
| `export` | 3 | On by default |
| `guide` | 1 | Own switch (`"know_how": true/false`) |
| `experimental` | 0 | Off by default (`OFF_BY_DEFAULT`) |
| **Total** | **121** | |

*Legend: `CS` = `clears_selection=True` on `@tool`; `Timeout` shown when overriding default `call_timeout_s` (120s). `unit` accepts `"mm"`, `"cm"`, `"m"`, `"inch"`, `"ft"` (plus aliases like `"in"`, `'"'`, `"'"`).*

---

## 2. Group `core` (21 Tools)

| Tool | Module | Needs | Writes / Timeout | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `connect_solidworks` | `connection` | `none` | `timeout=300` | — | — |
| `get_solidworks_info` | `connection` | `none` | — | — | — |
| `create_new_part` | `documents` | `none` | — | — | — |
| `create_new_assembly` | `documents` | `none` | — | — | — |
| `open_document` | `documents` | `none` | `timeout=300` | `filepath` | — |
| `save_document` | `documents` | `any` | `writes=(filepath)` | — | `filepath`, `save_referenced` (bool=False), `overwrite` (bool=False) |
| `close_document` | `documents` | `none` | — | — | `save` (bool=False) |
| `get_document_info` | `documents` | `any` | — | — | — |
| `copy_file` | `documents` | `none` | `writes=(target)` | `source`, `target` | `overwrite` (bool=False) |
| `list_open_documents` | `documents` | `none` | — | — | — |
| `set_custom_properties` | `documents` | `any` | — | *(min 1 of properties/delete)* | `properties` (dict str→str\|num), `delete` (list[str]), `configuration` |
| `list_custom_properties` | `documents` | `any` | — | — | `configuration` |
| `set_units` | `units` | `none` | — | `unit` (`mm\|inch\|m\|cm`)* | — |
| `capture_view` | `views` | `any` | `writes=(output_path)` | — | `view` (10 views, def `"current"`), `direction` (`{x,y,z}`), `up` (`{x,y,z}`), `zoom_to_fit` (True), `max_size` (1280), `width`, `height`, `output_path`, `hide_annotations` (False), `white_background` (False), `section` (`{plane,offset?,reverse?}`), `unit`, `return_image` (True), `region` (`{x,y,width,height}`), `zoom` |
| `list_faces` | `selection` | `part` | — | — | `unit`, `compact` (bool=True) |
| `list_edges` | `selection` | `part` | — | — | `unit`, `edge_type` (`line\|circle\|arc\|other`), `parallel_to` (`x\|y\|z`), `compact` (bool=True) |
| `clear_selection` | `selection` | `any` | — | — | — |
| `select_edges` | `selection` | `part` | — | — | `points`, `face_points` (1–2 pts), `edge_ids`, `edge_type` (`line\|circle\|arc`), `parallel_to` (`x\|y\|z`), `loop` (`all\|outer\|inner`, def `all`), `append` (False), `tolerance`, `unit` |
| `select_faces` | `selection` | `part` | — | — | `points`, `face_ids`, `normal` (`+x\|-x\|+y\|-y\|+z\|-z`), `append` (False), `tolerance`, `unit` |
| `measure_part` | `measuring` | `part` | — | — | `unit` |
| `measure_distance` | `inspection` | `part_or_assembly` | — | — | `point1`, `point2`, `between` (`points\|faces\|edges`, def `points`), `tolerance`, `ref1`, `ref2`, `unit` |

*\*Note: `set_units` schema enum omits `"ft"` even though `core/units.py` supports `"ft"`.*

---

## 3. Group `sketch` (20 Tools)

| Tool | Module | Needs | CS | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `create_sketch` | `sketches` | `any` | | — | `plane` (def `"Front"`) |
| `create_sketch_on_face` | `sketches` | `part` | | `x`, `y`, `z` | `unit` |
| `create_offset_plane` | `sketches` | `any` | ✓ | `distance` | `reference` (def `"Front"`), `flip` (False), `unit`, `face_x`, `face_y`, `face_z` |
| `close_sketch` | `sketches` | `any` | ✓ | — | — |
| `edit_sketch` | `sketches` | `part_or_assembly` | | `sketch` | — |
| `get_sketch_status` | `sketches` | `any` | | — | — |
| `draw_line` | `sketch_draw` | `any` | | `x1`, `y1`, `x2`, `y2` | `unit` |
| `draw_polyline` | `sketch_draw` | `any` | | `points` (`[{x,y},...]`, min 2) | `closed` (False), `unit` |
| `draw_circle` | `sketch_draw` | `any` | | `x`, `y`, `radius` | `unit` |
| `draw_rectangle` | `sketch_draw` | `any` | | `x1`, `y1`, `x2`, `y2` | `unit` |
| `draw_arc` | `sketch_draw` | `any` | | `cx`, `cy`, `radius`, `start_angle`, `end_angle` | `unit` |
| `draw_polygon` | `sketch_draw` | `any` | | `cx`, `cy`, `radius`, `sides` (3..100) | `unit` |
| `draw_slot` | `sketch_draw` | `any` | | `x`, `y`, `centre_distance`, `width` | `angle` (deg, def 0), `unit` |
| `draw_point` | `sketch_draw` | `any` | | `x`, `y` | `unit` |
| `draw_centerline` | `sketch_draw` | `any` | | `x1`, `y1`, `x2`, `y2` | `unit` |
| `list_sketch_entities` | `sketch_define` | `any` | | — | `unit` |
| `add_sketch_relation` | `sketch_define` | `any` | | `relation` (`horizontal\|vertical\|coincident\|merge\|midpoint\|parallel\|perpendicular\|collinear\|equal\|tangent\|concentric\|coradial\|symmetric\|fix`), `entities` | `unit` (for `edge:x,y,z`) |
| `add_sketch_dimension` | `sketch_define` | `any` | | `entities` | `value`, `orientation` (`auto\|horizontal\|vertical`, def `auto`), `more` (batch list), `unit`, `configurations` |
| `fully_define_sketch` | `sketch_define` | `part` | ✓ | — | — |
| `fit_spline` | `sketch_define` | `any` | ✓ | — | `tolerance` (def 0.001 mm, max 1 mm), `unit` |

---

## 4. Group `features` (26 Tools)

| Tool | Module | Needs | CS / Timeout | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `extrude_sketch` | `features` | `part` | CS | — *(runtime: `depth` for blind/mid_plane)* | `depth`, `end_condition` (`blind\|through_all\|mid_plane\|up_to_next`), `flip` (False), `merge` (True), `both_directions` (False), `unit` |
| `cut_extrude` | `features` | `part` | CS | — *(runtime: `depth` for blind/mid_plane)* | `depth`, `end_condition` (`blind\|through_all\|mid_plane\|through_all_both`), `flip` (False), `through_all` (False), `both_directions` (False), `unit` |
| `fillet_edges` | `features` | `part` | CS | `radius` | `unit` *(uses pre-selected edges/faces)* |
| `chamfer_edges` | `features` | `part` | CS | `distance` | `angle` (def 45, 0<a<90), `flip` (False), `unit` *(uses pre-selected edges/faces)* |
| `revolve_sketch` | `shapes` | `part` | CS | — | `angle` (def 360), `cut` (False), `flip` (False), `axis`, `merge` (True) |
| `sweep` | `shapes` | `part` | CS | — | `profile`, `path`, `diameter` (circular profile), `merge` (True), `cut` (False), `unit` |
| `loft` | `shapes` | `part` | CS | — | `profiles` (list[str], def last 2 sketches), `merge` (True), `cut` (False) |
| `shell` | `shapes` | `part` | CS | `thickness` | `open_faces` (`[{x,y,z}]`), `open_normal` (`±x\|±y\|±z`), `outward` (False), `unit` |
| `linear_pattern` | `patterns` | `part` | CS | `count`, `spacing`, `direction` (`±x\|±y\|±z`) | `features`, `direction2`, `count2` (1), `spacing2`, `unit` |
| `circular_pattern` | `patterns` | `part` | CS | `count` (≥2) | `features`, `axis` (`x\|y\|z`), `axis_point` (`{x,y,z}`), `angle_between`, `flip` (False), `unit` |
| `mirror_feature` | `patterns` | `part` | CS | `plane` (`Front\|Top\|Right\|<name>\|face`) | `features`, `face_x`, `face_y`, `face_z`, `unit` |
| `hole_wizard` | `holes` | `part` | CS | `size` (ISO drill or `M...`) | `hole_type` (`simple\|counterbore\|countersink\|tapped`, def `simple`), `x`, `y`, `z`, `points` (`[{x,y,z}]`), `dimension_from` (1–2 edge pts), `depth`, `unit` |
| `extrude_surface` | `surfaces` | `part` | CS | — *(bug: `depth` mandatory at runtime)* | `depth`, `end_condition` (`blind\|mid_plane`, def `blind`), `flip` (False), `unit` |
| `list_features` | `editing` | `any` | — | — | — |
| `list_dimensions` | `editing` | `any` | — | — | `feature`, `unit` |
| `set_dimension` | `editing` | `any` | CS | `name` (must include `@`), `value` | `unit`, `configurations` |
| `delete_feature` | `editing` | `any` | — | `name` | `delete_sketch` (False), `delete_children` (False) |
| `list_equations` | `equations` | `part_or_assembly` | — | — | — |
| `set_equation` | `equations` | `part_or_assembly` | — | `expression` *(+ XOR `name`/`index`)* | `name`, `index` |
| `delete_equation` | `equations` | `part_or_assembly` | — | *(XOR `name`/`index`)* | `name`, `index` |
| `list_materials` | `materials` | `none` | — | — | `search`, `category` |
| `set_material` | `materials` | `part` | CS | `name` | — |
| `set_color` | `appearance` | `part_or_assembly` | — | *(min 1 of color/rgb/transparency)* | `color` (20 names or `#rrggbb`), `rgb` (`[r,g,b]`), `transparency` (0..1), `components`, `component` |
| `get_color` | `appearance` | `part_or_assembly` | — | — | `components`, `component` |
| `structural_member` | `weldments` | `part` | CS, `timeout=300` | `sketch`, `type`, `size`, `standard` | `corner` (`miter\|butt1\|butt2\|none`, def `miter`) |
| `get_cut_list` | `weldments` | `part` | — | — | `unit` |

---

## 5. Group `sheetmetal` (12 Tools, all `tools/sheet_metal.py`, `needs="part"`)

| Tool | CS / Writes | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :--- |
| `sheet_metal_base_flange` | CS | `thickness` | `bend_radius`, `k_factor` (0.5), `depth` (req if open sketch), `sketch`, `flip` (False), `unit` |
| `convert_to_sheet_metal` | CS | `fixed_face` *(runtime also requires `thickness`, `bend_edges`)* | `method` (`convert`), `bend_edges` (`[{x,y,z}]`), `thickness`, `bend_radius`, `k_factor` (0.5), `flip` (False), `unit` |
| `edge_flange` | CS | `edge` (`{x,y,z}`), `length` | `angle` (90, 1..179), `position` (`inside\|outside\|bend_outside`, def `inside`), `radius`, `unit` |
| `miter_flange` | CS | `sketch` | `edges` (`[{x,y,z}]`), `radius`, `gap` (0.1 mm), `unit` |
| `tab` | CS | `sketch` | — |
| `hem` | CS | `edge` (`{x,y,z}`), `type` (`open\|closed\|teardrop`) | `length` (open/closed), `gap` (open), `angle` (teardrop, 180<a≤225), `radius` (teardrop), `unit` |
| `sketched_bend` | CS | `sketch`, `angle` (1..179) | `position` (`centerline\|inside\|outside\|bend_outside`, def `centerline`), `radius`, `reverse` (False), `unit` |
| `forming_tool` | CS | `tool`, `point` (`{x,y,z}`) | `rotation` (0), `flip` (False), `unit` |
| `flatten` | — | — | `unit` |
| `unflatten` | — | — | `unit` |
| `export_flat_pattern_dxf` | `writes=(filepath)` | `filepath` (`.dxf`) | `overwrite` (False), `unit`, `dxf_unit` (`mm\|inch`) |
| `get_sheet_metal_info` | — | — | `unit` |

---

## 6. Group `assembly` (20 Tools, all `needs="assembly"`)

| Tool | Module | Writes / Timeout | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :--- | :--- |
| `list_components` | `assembly` | — | — | `unit` |
| `list_component_faces` | `assembly` | — | `component` | `face_type` (`plane\|cylinder\|other`), `include` (`edges\|vertices`), `unit` |
| `list_component_sketches` | `assembly` | — | `component` | `sketch`, `unit` |
| `add_component` | `assembly` | `timeout=300` | `filepath`, `x`, `y`, `z` | `rx`, `ry`, `rz`, `axis` (`{x,y,z}`), `angle`, `unit` |
| `set_subassembly_solving` | `assembly` | — | `component` | `solving` (`flexible\|rigid`, def `flexible`) |
| `set_component_visibility` | `assembly` | — | *(min 1 of component/components)* | `visible` (False), `components`, `component` |
| `set_component_fixed` | `assembly` | — | `component` | `fixed` (True) |
| `move_component` | `assembly` | — | `component` | `x`, `y`, `z`, `rx`, `ry`, `rz`, `axis`, `angle`, `relative` (False), `unit` |
| `delete_component` | `assembly` | — | `component` | — |
| `replace_component` | `assembly` | — | `component`, `filepath` | `all_instances` (False), `configuration` |
| `create_exploded_view` | `assembly` | — | `steps` (`[{components, direction (±x/±y/±z), distance}]`) | `unit` |
| `show_exploded` | `assembly` | — | `exploded` (bool) | `name` |
| `add_mate` | `mates` | — | `mate_type` (`coincident\|concentric\|perpendicular\|parallel\|tangent\|distance\|angle`) | `point1`, `point2`, `plane1`, `plane2`, `ref1`, `ref2`, `value`, `minimum`, `maximum`, `alignment` (`closest\|aligned\|anti_aligned`, def `closest`), `flip` (False), `unit` |
| `list_mates` | `mates` | — | — | `unit` |
| `edit_mate` | `mates` | — | `name` | `value`, `flip_dimension` (False), `flip_alignment` (False), `alignment` (`aligned\|anti_aligned`), `minimum`, `maximum`, `unit` |
| `suppress_mate` | `mates` | — | `name` | — |
| `unsuppress_mate` | `mates` | — | `name` | — |
| `delete_mate` | `mates` | — | `name` | — |
| `step_mate` | `mates` | `writes=(output_folder)` | `name`, `values` (max 200) | `unit`, `output_folder`, `prefix`, `first_index` (1), `check_interference` (False), `max_seconds` (40, 5..50), `return_image` (`last\|none`, def `last`), `view`, `direction`, `up`, `width`, `height`, `hide_annotations` (False), `white_background` (False), `zoom_to_fit` (True), `max_change` |
| `check_interference` | `inspection` | — | — | `treat_coincident_as_interference` (False), `unit` |

---

## 7. Group `drawing` (18 Tools, all `needs="drawing"` except `create_drawing`)

| Tool | Module | Needs / Timeout | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :--- | :--- |
| `create_drawing` | `drawings` | `none`, `timeout=300` | `projection` (`first\|third`) | `front_direction` (`{x,y,z}`), `up` (`{x,y,z}`), `model_path`, `sheet_size` (`A4..A0`, def `A3`), `scale`, `isometric` (True), `dimensions` (False), `end_view` (`front\|back\|right\|left\|top\|bottom`), `spread` (True) |
| `list_drawing_views` | `drawings` | `drawing` | — | `view` |
| `add_sheet` | `drawings` | `drawing` | `name` | `sheet_size` (`A4..A0`), `copy_from` (`{drawing?, sheet}`), `activate` (True) |
| `activate_sheet` | `drawings` | `drawing` | `name` | — |
| `add_section_view` | `drawings` | `drawing` | `view`, `x1`, `y1`, `x2`, `y2` | `label`, `x_sheet`, `y_sheet`, `unit` |
| `add_detail_view` | `drawings` | `drawing` | `view`, `x`, `y`, `radius` | `scale`, `label`, `x_sheet`, `y_sheet`, `unit` |
| `move_drawing_view` | `drawings` | `drawing` | `view`, `x_sheet`, `y_sheet` | `keep_alignment` (True), `unit` |
| `add_drawing_dimension` | `annotations` | `drawing` | `view`, `first` (`E1`/`P1`) | `second`, `direction` (`horizontal\|vertical`), `x_sheet`, `y_sheet`, `more`, `unit` |
| `arrange_dimensions` | `annotations` | `drawing` | — | `view`, `spacing` (def 6 mm, 1..100), `unit` |
| `add_center_marks` | `annotations` | `drawing` | `view` | — |
| `add_centerlines` | `annotations` | `drawing` | — | `view` |
| `set_dimension_precision` | `annotations` | `drawing` | `decimals` (0..8) *(+ XOR `dimension`/`view`)* | `dimension`, `view`, `tolerance_decimals` (0..8) |
| `delete_drawing_dimension` | `annotations` | `drawing` | `view`, `dimension` | — |
| `set_dimension_style` | `annotations` | `drawing` | `dimension` *(+ min 1 of kind/text_color)* | `kind` (`radius\|diameter`), `text_color` (`{r,g,b}`) |
| `set_title_block` | `annotations` | `drawing` | — | `title`, `drawn_by`, `date`, `scale`, `material`, `sheet_size` |
| `add_bom_table` | `annotations` | `drawing` | — | `view`, `bom_type` (`top_level\|parts_only\|indented`, def `top_level`), `x_sheet`, `y_sheet`, `unit` |
| `add_bom_column` | `annotations` | `drawing` | `property` | `title` |
| `add_balloons` | `annotations` | `drawing` | — | `view`, `layout` (`square\|circle\|top\|bottom\|left\|right`, def `square`) |

---

## 8. Groups `export` (3 Tools) & `guide` (1 Tool)

| Tool | Module | Group | Needs | Writes / Timeout | Required Params | Optional Params (Exact Names & Enums) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `export_step` | `export` | `export` | `any` | `writes=(filepath)` | `filepath` (`.step/.stp`) | `protocol` (`AP214\|AP203`, def `AP214`) |
| `export_stl` | `export` | `export` | `any` | `writes=(filepath)` | `filepath` (`.stl`) | `resolution` (`coarse\|fine\|custom`, def `fine`), `deviation`, `angle` (0<a≤90), `file_unit` (`mm\|cm\|m\|inch\|ft`), `format` (`binary\|ascii`, def `binary`), `unit` |
| `export_pdf` | `drawings` | `export` | `drawing` | `writes=(filepath)`, `timeout=300` | — | `filepath` (`.pdf`, defaults to `<drawing_stem>.pdf`) |
| `solidworks_guide` | `guide` | `guide` | `none` | — | — | `topic` |
