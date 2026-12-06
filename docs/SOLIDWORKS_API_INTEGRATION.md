# FelixAI – SOLIDWORKS API Integration & COM Interop Deep Dive

> **Verification Status:** 100% source-verified against `core/com.py`, `core/connection.py`, `core/sw/*.py`, and all domain modules at commit `00f59d3` (v0.5.3).

---

## 1. Connection & Lifecycle Architecture (`core/connection.py`, `core/install.py`)

### 1.1. 3-Stage Attachment & Startup Fallback
1. `pythoncom.CoInitialize()` on the STA worker thread.
2. **Attach to running process:** `win32com.client.GetActiveObject("SldWorks.Application")`.
3. **COM-managed launch:** `win32com.client.Dispatch("SldWorks.Application")`.
4. **Direct EXE launch fallback:** `install.find_exe(config["exe_path"])` scans:
   - Registry: `HKLM\SOFTWARE\SolidWorks\SOLIDWORKS\<ver>\SolidWorks Exe`, `WOW6432Node`, and `HKCU`.
   - Common paths: `{C,D,E}:\Program Files\SOLIDWORKS Corp\SOLIDWORKS[ 20*]\SLDWORKS.exe`.
   - Launches via `os.startfile(exe)` and polls `GetActiveObject` every `connection_retry_interval` (5s) until `startup_timeout` (120s).
5. Sets `app.Visible = True`, caches `self.pid = int(value(app, "GetProcessID"))` for `core/dialogs.py`, and triggers `selfcheck.solidworks(app, self.pid)`.

### 1.2. Version Gating
$$\text{SOLIDWORKS Year} = \text{Major Revision} + 1992$$
- `MIN_MAJOR = 30` (SOLIDWORKS 2022). Older versions raise `ToolError(..., Err.VERSION)`.
- `TESTED_MAJOR = 34` (SOLIDWORKS 2026) and `TESTED_LANGUAGE = "english"` in `core/selfcheck.py` (non-2026 / non-English emit logged warnings; `doctor.py` currently escalates these to `PROBLEM`).

---

## 2. Hard-Won `pywin32` Late-Bound COM Workarounds (Confirmed in Source)

This codebase contains an extraordinarily valuable catalog of empirical workarounds for `pywin32` late-bound `IDispatch` and SOLIDWORKS 2022–2026 API quirks. **Preserving these workarounds is critical when refactoring FelixAI.**

| # | Quirk / Trap | Exact Verified Workaround | Source Location |
| :-: | :--- | :--- | :--- |
| 1 | **Method vs. property ambiguity** across SW versions (`callable()` is always `True` on COM dispatch objects) | `core/com.py:value(obj, name)`: checks `isinstance(getattr(obj, name), types.MethodType)` before invoking. | `core/com.py:75-81` |
| 2 | **Null COM pointers** (`None` raises `DISP_E_TYPEMISMATCH`) | `null_object()` returns `VARIANT(VT_DISPATCH, None)`. | `core/com.py:89-91` |
| 3 | **ByRef out-parameters** (`errors`, `warnings`, `status`) | `byref_int()` returns `VARIANT(VT_BYREF \| VT_I4, 0)`. | `core/com.py:84-86` |
| 4 | **Raw `DISPATCH_PROPERTYPUT` for indexed COM properties** (`table.Text(r,c) = s` and `mgr.Equation(i) = s` fail late-bound; `SetEquationAndConfigurationOption` returns `-1` in SW 2026) | Direct `_oleobj_.GetIDsOfNames(...)` + `_oleobj_.Invoke(dispid, 0, DISPATCH_PROPERTYPUT, 0, ...)`. | `core/sw/drawing.py:120-122`, `core/sw/equations.py:37-38` |
| 5 | **Raw `DISPATCH_METHOD` for `InsertCenterLine2`** (late-bound attribute lookup raises `Member not found`) | `_method(drawing, "InsertCenterLine2")` via `_oleobj_.Invoke(..., DISPATCH_METHOD, True)`. | `core/sw/drawing.py:183-187` |
| 6 | **Explicit COM `SAFEARRAY` typing** (Python lists marshal as `VT_VARIANT` arrays and fail) | `VARIANT(VT_ARRAY \| VT_R8, ...)` for transforms/colors/positions; `VARIANT(VT_ARRAY \| VT_BSTR, ...)` for config names; `VARIANT(VT_ARRAY \| VT_DISPATCH, ...)` for flange edges/weldment segments. | `core/sw/appearance.py:17`, `core/sw/drawing.py:316`, `core/sw/weldments.py:94`, `core/dimensions.py:78` |
| 7 | **`Extension.IsExploded` requires ByRef BSTR** (plain Python `str` causes `Type mismatch`) | Pass `VARIANT(VT_BYREF \| VT_BSTR, name)`. | `core/sw/assembly.py:194-208` |
| 8 | **`IMathUtility.CreateTransform` fails late-bound** | Read existing `view.Orientation3` or `comp.Transform2`, overwrite `.ArrayData` with `VT_ARRAY \| VT_R8`, and reassign back. | `core/capture.py:93-96`, `core/sw/assembly.py:83-89` |
| 9 | **SOLIDWORKS 2026 `CreateMassProperty` order bug** (reading `Volume` first causes `Density == 1` and `Mass == Volume`) | Read `props.Density` and `props.Mass` **before** `props.Volume`, then cross-check `mass_kg` vs `density * volume_m3`. | `tools/measuring.py:41-48` |
| 10 | **Minimized window stale `IView.GetOutline`** (`GraphicsRedraw2` and `ForceRebuild3` do not paint) | `sw_refresh_views` calls `drawing.SaveBMP(temp_path, 1, 1)` to force a 1×1 render pass and deletes the temp BMP. | `core/sw/drawing.py:319-332` |
| 11 | **Fresh drawing view `InsertCenterLine2` finds nothing** | Warm up view edge cache with `ActivateView` + `view.GetVisibleEntities2(null_object(), 1)` before calling `InsertCenterLine2`. | `core/sw/drawing.py:243-245` |
| 12 | **`GetCenterMarks` / `GetCenterMarkCount` return empty** | Iterate `view.GetAnnotations()`, filter `GetType == 13` (`swCenterMarkSym`), unwrap `GetSpecificAnnotation`, iterate `0..GroupCount-1` skipping `IsDeleted(i)`. | `core/sw/drawing.py:190-206` |
| 13 | **`FullyDefineSketch` leaves positions unconstrained** unless origin is pre-selected | Pre-select origin with **mark 6** (`sw_select_origin(doc, False, 6)`) and pass `null_object()` for datum params. | `core/sw/sketches.py:67-82` |
| 14 | **SW 2026 `InsertSheetMetalBaseFlange2` returns `Nothing` if `Merge/UseFeatScope/UseAutoSelect` are `True`** | Must pass `(False, False, False)` for the first base flange, and pass `ICustomBendAllowance` (`Type=2`, `KFactor`) at creation time. | `core/sw/sheet_metal.py:17-35` |
| 15 | **Edge flange created with 0 length** | Two-stage flow: `InsertSketchForEdgeFlange` → `InsertSheetMetalEdgeFlange2` → `GetDefinition` / `AccessSelections` → set `OffsetType=1, OffsetDimType=1, OffsetDistance=length_m` → `ModifyDefinition`. | `core/sw/sheet_metal.py:92-120` |
| 16 | **Sketched bend has no working `Insert*` COM method** | Use `fm.CreateDefinition(35)` (`swFmSketchBend`), set properties, then `fm.CreateFeature(data)`; empirically probe fixed side afterward because SW ignores `SetFixedFace`. | `core/sw/sheet_metal.py:123-141`, `tools/sheet_metal.py:1006-1039` |
| 17 | **Forming tool ignores `Flip` flag & leaves `.sldftp` open** | Shift pick point by `-normal * thickness` to pick opposite planar face; close `.sldftp` in `finally` unless previously open. | `tools/sheet_metal.py:792-799`, `core/sw/sheet_metal.py:166-184` |
| 18 | **SW 2026 Angle Mate `FlipDimension` acts as toggle** | Compare measured component rotation `_largest_turn_deg` against `|a1-a0|` vs `a0+a1`; if wrong side, call `ModifyDefinition` again with `FlipDimension=True`. | `tools/mates.py:424-465` |
| 19 | **SW 2026 `CreateExplodedView` creates unwanted `Chain1` step & ignores direction planes** | Delete newly auto-created steps; use triad axis index `0/1/2` and verify displacement empirically, retrying `reverse=True` if backwards. | `tools/assembly.py:603-645` |
| 20 | **`IBody2.GetExtremePoint` refuses ByRef outputs in pywin32** | Unpack return tuple `(ok, px, py, pz)` directly. | `core/sw/weldments.py:103-112` |
| 21 | **`IMeasure.Calculate` method vs. property** | Call `measure.Calculate(None)`; catch `TypeError` and fall back to property `measure.Calculate`. | `core/sw/inspection.py:24-27` |
| 22 | **STL `swSTLDeviation` auto-rescaling on restore** | Allow 2% tolerance when verifying restored deviation preference (`abs(a-b) <= 0.02*abs(b)`). | `core/sw/export.py:95-102` |
| 23 | **Clean sheet metal doc marked dirty by `SetSuppression2` on FlatPattern** | For clean docs (`GetSaveFlag == False`), save temp copy (`SaveAs` flags `1\|2`), open hidden/read-only (`OpenDoc6` flags `1\|2`), measure there, close & delete temp copy. | `tools/sheet_metal.py:1530-1565` |

---

## 3. SOLIDWORKS User Preferences Mutated & Restored

| Preference API | ID | Meaning | Where Used | Risk if SW Crashes Mid-Call |
| :--- | :---: | :--- | :--- | :--- |
| `app.Get/SetUserPreferenceToggle` | `10` | `swInputDimValOnCreate` (off) | `core/sketch.py:silent_dimensions` | User loses popup dim input until re-enabled |
| `app.Get/SetUserPreferenceToggle` | `100` | `swSketchOverdefiningDimsPromptToSetState` (off) | `core/sketch.py:silent_dimensions` | Over-defining prompt stays suppressed |
| `app.Get/SetUserPreferenceToggle` | `101` | `swSketchOverdefiningDimsSetDrivenByDefault` (on) | `core/sketch.py:silent_dimensions` | Driven-by-default stays on |
| `app.Get/SetUserPreferenceToggle` | `69,70,71,72,191` | STL binary, show info, keep coords, one file, preview | `core/sw/export.py` | STL export prefs stay modified |
| `app.Get/SetUserPreferenceIntegerValue` | `75` | `swStepAP` (214 vs 203) | `core/sw/export.py` | STEP AP stays at last exported version |
| `app.Get/SetUserPreferenceIntegerValue` | `78, 211` | `swSTLQuality`, `swExportStlUnits` | `core/sw/export.py` | STL quality/unit stays modified |
| `app.Get/SetUserPreferenceDoubleValue` | `2, 3` | `swSTLDeviation`, `swSTLAngleTolerance` | `core/sw/export.py` | STL tolerances stay modified |
| `app.Get/SetUserPreferenceToggle` | `86` | `swAutoScaleNewDrawingViews` (off) | `core/sw/drawing.py:sw_auto_view_scaling` | Drawing auto-scale stays off |
| `app.Get/SetUserPreferenceIntegerValue` | `305, 99` | Background appearance & viewport color (`0xFFFFFF`) | `core/capture.py` (`white_background`) | **High UX impact:** Viewport stays permanently white |
| `doc.Extension.Get/SetUserPreferenceToggle` | `198` | `swViewDisplayHideAllTypes` | `core/capture.py` (`hide_annotations`) | Annotations remain hidden in that doc |
| `doc.Extension.Get/SetUserPreferenceInteger` | `47, 263` | `swUnitsLinear`, `swUnitSystem` | `core/document.py:length_unit_during` | Document unit system switched to Custom |
| `doc.SketchManager.AddToDB` | prop | Exact coordinate sketch input (disable snap) | `core/sketch.py:exact_input`, `core/sw/drawing.py` | Sketch snapping disabled until restart |
| `app.CommandInProgress` | prop | Freeze toolbar refreshes | `core/uiguard.py` | Logged and cleared automatically on next call |

---

## 4. COM Selection Marks Matrix

SOLIDWORKS requires exact integer `Mark` values on `ISelectData` / `SelectByID2` for multi-input features:

| Feature / Operation | Selected Entity | Mark | Source |
| :--- | :--- | :---: | :--- |
| `FullyDefineSketch` | Origin (`EXTSKETCHPOINT`) | `6` | `core/sw/sketches.py:72` |
| `revolve_sketch` | Centerline (`EXTSKETCHSEGMENT`) / Profile (`SKETCH`) | `16` / `0` | `tools/shapes.py:70-71` |
| `sweep` | Profile (`SKETCH`) / Path (`SKETCH`) | `1` / `4` | `tools/shapes.py:166-167` |
| `loft` | Profile sketches (`SKETCH`, in order) | `1` | `tools/shapes.py:251` |
| `linear_pattern` | Features (`BODYFEATURE`) / Dir 1 (`PLANE`) / Dir 2 (`PLANE`) | `4` / `1` / `2` | `tools/patterns.py:157-166` |
| `circular_pattern` | Features (`BODYFEATURE`) / Axis (`AXIS`/face/edge) | `4` / `1` | `tools/patterns.py:263-270` |
| `mirror_feature` | Mirror plane/face / Features (`BODYFEATURE`) | `2` / `1` | `tools/patterns.py:372-389` |
| `convert_to_sheet_metal` | Fixed face / Bend edges | `1` / `2` | `core/sw/sheet_metal.py:42-46` |
| `miter_flange` | Profile sketch / Chain edges | `0` / `1` | `core/sw/sheet_metal.py:194-198` |
| `add_mate` | Both mating references | `1` | `tools/mates.py:224-225` |
| `create_exploded_view` | Components in step | `1` | `core/sw/assembly.py:154` |
| `add_center_marks` / `add_drawing_dimension` / `delete_feature` | Entities / features | `0` | Various |

---

## 5. Multi-Version Positional Signature Fallbacks (`_first_that_works`)

| Operation | Fallback Sequence | Source |
| :--- | :--- | :--- |
| Boss Extrude | `FeatureExtrusion2` (23p) → `FeatureExtrusion2` (20p) → `FeatureExtrusion3` (22p) | `core/sw/features.py:44-48` |
| Cut Extrude | `FeatureCut3` (26p) → `FeatureCut4` (27p) | `core/sw/features.py:59-62` |
| Fillet | `FeatureFillet3` (14p, option `195`) → `SimpleFillet` (4p) | `core/sw/features.py:71-74` |
| Linear Pattern | `FeatureLinearPattern3` (10p) → `FeatureLinearPattern2` (9p) | `core/sw/patterns.py:45-52` |
| Circular Pattern | `FeatureCircularPattern4` (7p) → `FeatureCircularPattern3` (6p) | `core/sw/patterns.py:55-61` |
| Mirror Feature | `InsertMirrorFeature2` (5p) → `InsertMirrorFeature` (4p) | `core/sw/patterns.py:64-69` |
| Save As | `doc.SaveAs` *(BUG: 0=ok inverted!)* → `Extension.SaveAs` → `Extension.SaveAs2` | `core/sw/documents.py:55-63` |
| Hole Wizard | `HoleWizard5` (27p) across `Value1..Value12` retry tuples (`(0,-1)`, `(-1,0)`, `[d]+[-1]*11`) | `tools/holes.py:166-205` |
| Sketch Segment Select | `Select4(False, null)` → `Select2(False, 0)` → `Select(False)` | `core/sw/drawing.py:457-464` |

---

## 6. Coordinate & Transform Mathematics

1. **Component → Assembly (`core/assembly.py`, `core/drawing.py:220-227`):**
   16-double `IMathTransform.ArrayData` stores 3×3 rotation in **column-major** layout (`m[0..8]`), translation (`m[9..11]`), and scale (`m[12]`):
   $$p_{\text{asm}} = s \cdot \begin{bmatrix} m_0 & m_3 & m_6 \\ m_1 & m_4 & m_7 \\ m_2 & m_5 & m_8 \end{bmatrix} p_{\text{part}} + \begin{bmatrix} m_9 \\ m_{10} \\ m_{11} \end{bmatrix}$$
2. **Model → Sketch (`tools/sketches.py:92-104`, `tools/holes.py:239-243`):**
   `ISketch.ModelToSketchTransform.ArrayData` uses **row-vector** multiplication `[sketch] = [model]*R + T`, so sketch origin in model coords is $-R^T T$, X-axis is column 0 `(a[0], a[3], a[6])`, Y-axis is column 1 `(a[1], a[4], a[7])`, and plane normal is column 2 `(a[2], a[5], a[8])`.
3. **Model → View → Sheet → View-Sketch (`core/drawing.py:193-217`):**
   - `to_view`: unscaled model metres projected via `ModelToViewTransform` rotation.
   - `view_to_sheet`: `origin + view * scale` (already incorporates `view.Angle`).
   - `view_to_sketch`: shifts from `view.Position`, divides by `scale`, and rotates by `-view.Angle` so sketch lines/circles land accurately inside rotated views.
4. **Arc Midpoint (`core/geometry.py:rotate`):** Uses Rodrigues' rotation formula around `CircleParams` axis, testing `±sweep/2` against the end point to handle reversed edge parametrization.
