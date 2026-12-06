# FelixAI – Independent Development Roadmap & Strategy

> **Foundation:** Derived from baseline `00f59d3` (v0.5.3). Built on 100% source-verified audit findings from `FEATURE_ANALYSIS.md` and `TECHNICAL_DEBT.md`.  
> *(Note: Synchronized with `FELIXAI_DEVELOPMENT_ROADMAP.md`.)*

---

## 1. Strategic Decision Matrix: Upstream vs. Independent Evolution

| Subsystem / Layer | Decision | Concrete Rationale |
| :--- | :--- | :--- |
| **`core/runner.py`, `core/worker.py`, `core/lock.py`, `core/uiguard.py`, `core/dialogs.py`** | **Preserve (High Risk)** | Battle-tested STA COM concurrency, cross-process mutex, toolbar freeze, and modal dialog detection. Keep intact; add targeted hooks only (e.g., `requires_closed_sketch`). |
| **`core/api.py` (`API_VERSION = 1`)** | **Preserve & Extend Additively** | Clean contract isolating 121 tools from internal refactors. Never break existing exports. |
| **`core/sw/*.py` COM Workarounds** | **Preserve & Fix Specific Bugs** | Contains 23+ hard-won SW 2022–2026 & pywin32 workarounds (raw `DISPATCH_PROPERTYPUT`, 1×1 BMP outline flush, SW 2026 `Density`-before-`Volume`, `CreateDefinition(35)`, etc.). Fix `sw_save_as` bug immediately without discarding working adapters. |
| **`core/backup.py`, `core/autosave.py`, `core/files.py`** | **Reuse with Branding & Config Updates** | Strong copy-first safety design. Rebrand folder to `FelixAI backups` with legacy detection and make backup root configurable. |
| **Upstream Branding (`results.py`, `headless.py`, `connection.py`, `setup.ps1`, `apps.py`, `glama.json`, `know_how.md`)** | **Replace / Rebrand Cleanly** | Remove upstream support URLs and `FullyDefined` product strings while strictly preserving MIT `LICENSE` (`Copyright (c) 2026 Adino Myerson`). |
| **Monolithic Modules (`tools/sheet_metal.py`, `tools/drawings.py`, `tools/annotations.py`, `core/sketch.py`, `core/assembly.py`)** | **Refactor & Modularize** | Decompose into cohesive submodules behind unchanged tool names and `core/api.py` so new features don't compound debt. |
| **Automated Test Suite (`tests/`)** | **Build From Scratch** | Zero tests exist in repo. Build offline `pytest` unit suite (using `core/headless.py` + mock COM) + live SOLIDWORKS integration suite before major refactors. |
| **Advanced CAD & Optional Native C# Add-In Bridge** | **Extend Independently** | Multi-body booleans, 3D sketching, GD&T/MBD, mechanical mates, multi-group weldments, and an optional in-process `.NET` IPC bridge for large-assembly speed and deterministic event sinks. |

### Upstream Conflict Radar
If cherry-picking future upstream commits, expect merge conflicts in:
1. Monolithic files we modularize (`tools/sheet_metal.py`, `tools/drawings.py`, `core/sketch.py`).
2. `core/results.py`, `core/backup.py`, `setup.ps1`, `apps.py` (branding & installer changes).
3. `core/sw/documents.py` and `core/assembly.py` (after our P0 bug fixes).
*Mitigation:* Keep `upstream/main` untouched as a read-only tracking remote; inspect upstream diffs with `git log upstream/main` and port only verified SOLIDWORKS API bug fixes selectively.

---

## 2. Recommended Target Module Structure for FelixAI

```text
files/solidworks_mcp/                 # (Keep package import path stable during Phase 1-2; optional felixai alias)
├── core/
│   ├── api.py                        # Stable public contract (additive only)
│   ├── validation.py                 # NEW: unified finite number, non-bool, unit, enum, closed-sketch guards
│   ├── sketch/                       # Split from core/sketch.py (1,202L)
│   │   ├── __init__.py               # Re-exports full core.sketch API
│   │   ├── state.py                  # Multi-sketch _order, segment_key, per-call caches
│   │   ├── drawn.py                  # Pending sizes, DrawnN (linear + angular), give_way, claim_drawn
│   │   ├── solver.py                 # free_entities, sizes_missing, auto_define, require_defined
│   │   └── origin.py                 # tie_to_origin, add_horizontal_vertical
│   ├── dxf.py                        # NEW: pure-Python DXF parser & BEND layer rewriter (from sheet_metal.py)
│   ├── drawing_layout.py             # NEW: projection/grid/scale/free_spot solver (from drawings.py)
│   ├── library.py                    # NEW: shared SW Design Library & Weldment Profile discovery
│   └── sw/                           # Pure low-level COM wrappers (no mutating COM in core/*.py)
├── tools/
│   ├── sheet_metal/                  # Split from tools/sheet_metal.py (1,633L)
│   ├── drawings/                     # Split from tools/drawings.py (1,134L) + annotations.py (828L)
│   └── ...                           # Existing focused modules + new FelixAI capability modules
└── felixai/                          # NEW isolated namespace for FelixAI-original workflows/engines
tests/
├── unit/                             # Offline pytest suite (mock COM via headless.py)
└── integration/                      # Live SOLIDWORKS regression suite (parameterized CSWA/CSWP)
```

---

## 3. Phased Development Milestones

```mermaid
flowchart LR
    M0["Milestone 0<br/>Git Hygiene &<br/>Baseline Docs"] --> M1["Milestone 1<br/>Offline Test Harness<br/>(pytest + Mocks)"]
    M1 --> M2["Milestone 2<br/>P0/P1 Bug Fixes &<br/>Brand Independence"]
    M2 --> M3["Milestone 3<br/>Safe Modularization<br/>of Monoliths"]
    M3 --> M4["Milestone 4<br/>New CAD Features<br/>(3D Sketch, Booleans, MBD)"]
    M4 --> M5["Milestone 5<br/>Native C# Add-In Bridge<br/>& Multi-Agent Workflows"]
```

### Milestone 0: Git Hygiene & Baseline Lock
- **Scope:** Keep `main` aligned with the clean baseline + committed `docs/`; create dedicated `develop` branch for independent FelixAI work; add `.gitignore` for `__pycache__/`, `.venv/`, `.pytest_cache/`, `*.log`.
- **Risk:** None (zero runtime impact).

### Milestone 1: Automated Offline Test Harness (`tests/unit/`) — *First Code Priority*
- **Why first:** Fixing P0 bugs and decomposing 1,600-line files without tests risks silent regressions.
- **Scope:**
  - Add `pytest` under `[dependency-groups] dev` in `files/pyproject.toml` (zero runtime dependency bloat).
  - Build lightweight COM mock fixtures over `core/headless.py`.
  - Write unit tests covering:
    - Registry schema/signature verification across all 121 tools (catching `extrude_surface`/`convert_to_sheet_metal`/`set_units` schema mismatches automatically).
    - `core/runner.py` input validation, `difflib` typo hints, `protected_paths`, `Result.text()` pruning (`shorten_records`).
    - `core/units.py` (`size_m` string bug), `core/images.py` (BMP→PNG), pure-Python DXF layer rewriter, `core/drawing.py` transforms & `_corner_holds_a_view`, `core/backup.py` & `core/autosave.py` rules, `apps.py` config editing, `doctor.py` redaction.
- **Verification:** `uv run pytest tests/unit` runs in < 2 seconds offline on any machine.

### Milestone 2: Critical Bug Fixes (P0/P1) & Brand Independence
- **Priority Bug Fixes (each in its own small, tested commit):**
  1. **`core/sw/documents.py:sw_save_as` (P0):** Fix `SaveAs` return-code inversion (`0 == success`), pass `swSaveAsOptions_Silent` (`1`), honor `save_referenced`, and check `errors.value == 0`.
  2. **`core/assembly.py` mate folders (P0):** Unify `mate_rows` and `mate_error_codes` to use `mate_features` (recursing `FtrFolder`) and `GetErrorCode2`.
  3. **Schema & Default Fixes (P1):** Add missing `required` fields (`extrude_surface: depth`, `convert_to_sheet_metal: thickness, bend_edges`), add `"ft"` to `set_units`, resolve `end_condition` default vs `through_all`/`both_directions` conflict in `tools/features.py`.
  4. **Sketch Fixes (P1):** Fix angled slot `DrawnN` angular flag & unit formatting, `add_sketch_relation` retry `unit` & `['origin','origin']` guard, centered rectangle 5th diagonal tracking, `_last_define` scoping & clearing, `core/model.py` `ToolError` swallowing.
  5. **Drawing & Annotation Fixes (P1):** Fix `_corner_holds_a_view`, call `sw_refresh_views` in `move_drawing_view`, scope `tables()` to active sheet, key drawing dimensions by full identity (`FullName` / `app.IsSame`), fix angular dangling dim scaling.
  6. **Materials, Mates, Export & Units Fixes (P1/P2):** Fix poisoned `materials._cache`, angle-mate rollback & alignment edit check, `units.size_m` string bug, `export_step` `stamp_before` check, `tolerance=0` handling, `apps.py` Gemini vs Antigravity detection.
- **Brand Independence:**
  - Update `SUPPORT_LINE`, `headless.MESSAGE`, `connection.py`, `glama.json`, `know_how.md`, `setup.ps1`, and backup folder (`FelixAI backups` with legacy `FullyDefined backups` detection).
  - Preserve `LICENSE` (`Copyright (c) 2026 Adino Myerson`) intact.
- **Risk:** Medium — mitigated by Milestone 1 unit tests + live `doctor --check` + targeted live SOLIDWORKS smoke tests.

### Milestone 3: Safe Modularization & Performance Quick Wins
- **Modularization (Zero Breaking Changes to Tool Names or `core/api.py`):**
  - Introduce `core/validation.py` (centralize non-bool finite number checks, `require_closed_sketch`, `_mm`).
  - Extract `core/dxf.py`, `core/drawing_layout.py`, `core/library.py`.
  - Split `tools/sheet_metal.py`, `tools/drawings.py`, `tools/annotations.py`, and `core/sketch.py` into focused submodules.
  - Consolidate duplicated COM helpers (`_null`, `sw_open`/`sw_save_copy`, `_first_that_works`).
- **Performance Wins (No Native Bridge Needed Yet):**
  - Batch `sw_finish` once at the end of `add_drawing_dimension(more=...)` and `add_centerlines` all-views.
  - Replace brute-force 2 mm A0 grid scan in `core/drawing.py:free_spot` with coarse-to-fine / interval placement.
  - Cache `know_how.md` parsed topics in memory with mtime invalidation.
- **Live Regression Suite (`tests/integration/`):** Automated pytest markers (`@pytest.mark.solidworks`) testing parts, sketches, sheet metal DXF, weldments, assemblies/mates, and drawings against a running SOLIDWORKS instance.

### Milestone 4: Independent FelixAI CAD Capabilities
Develop cleanly isolated new tool modules under `tools/` and `core/sw/`:
1. **Multi-Body & Advanced Part Modeling:** `combine_bodies` (Add/Subtract/Common), `split_body`, `delete_keep_bodies`, draft angles & thin-feature extrudes, `up_to_surface`/`up_to_vertex` end conditions, body mirroring, variable-radius fillets, 2-distance chamfers.
2. **Advanced Sketching & 3D Sketches:** `trim_sketch`, `extend_sketch`, `offset_sketch_entities`, `convert_entities`, `mirror_sketch_entities`; `create_3d_sketch`, `draw_3d_line`, `draw_3d_spline` (unlocking pipe/cable routing & 3D weldment frames).
3. **Hole Wizard & Weldments Expansion:** Support ANSI Metric/Inch, DIN, JIS standards in `hole_wizard` + cylindrical-face placement; multi-group `structural_member`, `trim_structural_member`, `add_gusset`, `add_end_cap`.
4. **Advanced Sheet Metal:** `lofted_bend`, `rip_corners`, rolled hems, custom corner relief.
5. **Assemblies & Mechanical Mates:** Gear, rack-and-pinion, screw, width, symmetric, and slot mates; assembly component patterns (`linear_component_pattern`, `circular_component_pattern`).
6. **Drawings, MBD & Exports:** Custom `.slddrt`/`.sldbomtbt` template support, GD&T feature control frames & datum symbols, surface finish & weld symbols, leader notes, Parasolid (`.x_t`) / 3MF / OBJ export.

### Milestone 5: Optional High-Performance Native C# Add-In Bridge & Multi-Agent Workflows
- **Why optional (not replacing Python COM immediately):** Keeping pure-Python COM preserves zero-admin one-click install for everyday users, while power users with large assemblies (500+ components) gain massive speedups via an optional in-process C# add-in (`FelixAI.AddIn.dll`).
- **Architecture:**
  - `ISwAddin` running inside `SLDWORKS.exe` communicating with the Python MCP server over a local Windows Named Pipe (`\\.\pipe\felixai-sw`).
  - Early-bound `SolidWorks.Interop.sldworks` eliminates cross-process `IDispatch` marshaling overhead on bulk face/edge/mesh/view queries.
  - Native `DSolidWorksEvents` (`FileSaveAsNotify2`, `PromptForSaveNotify`, `DestroyNotify`) replace reactive Win32 polling with deterministic event handling.
- **Multi-Agent CAD Workflows:** Build reusable FelixAI workflow templates (Design Architect → Parametric Modeler → DFMA/Interference Checker → Drawing & DXF Detailing Agent) serialized safely through the FelixAI server.

---

## 4. Risk Register

| Risk | Likelihood | Impact | Mitigation |
| :--- | :---: | :---: | :--- |
| Breaking undocumented SW 2022–2026 COM quirks during refactor | High | High | Never simplify a `core/sw/*` workaround without live SOLIDWORKS verification; document every workaround in tests. |
| Regressing `core/backup.py` / `core/autosave.py` safety guarantees | Low | Critical | Write exhaustive offline unit tests for every backup/overwrite/protected-path edge case before touching safety modules. |
| Breaking existing MCP clients by renaming tools or changing schemas | Medium | High | Treat all 121 tool names and `core/api.py` as stable v1 contracts; make schema additions strictly backward-compatible. |
| Global state drift during long sessions | Medium | Medium | Migrate `_order`, `_listed`, `_pending_sizes`, `_cache` to explicit session-scoped state keyed by `(sw_pid, doc_key)` with LRU caps. |
