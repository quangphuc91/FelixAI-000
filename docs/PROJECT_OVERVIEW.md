# FelixAI – Project Overview

> **Verification Status:** 100% source-verified against baseline commit `00f59d356b9df944386e88bb3beb8937867038b8` (v0.5.3). All figures, paths, modules, and behaviors below are confirmed from actual source code.

---

## 1. Executive Summary

**FelixAI** is an independently maintained software product derived from the open-source MIT-licensed repository [`FullyDefined-AI-for-SOLIDWORKS`](https://github.com/adinomyerson/FullyDefined-AI-for-SOLIDWORKS) (by Adino Myerson).

At its core, the software is a **local Model Context Protocol (MCP) server** written in Python that runs on Windows alongside Dassault Systèmes **SOLIDWORKS** (2022–2026+) and exposes **121 MCP tools** over JSON-RPC STDIO to local AI clients (Claude Desktop, Claude Code, Antigravity App & CLI, Gemini CLI, VS Code GitHub Copilot, and any STDIO-compatible MCP host).

### Core Engineering Tenets (Confirmed in Source)
1. **Parametric, Fully Defined CAD Rigor (`core/sketch.py`):** Part feature tools (`extrude_sketch`, `cut_extrude`, `revolve_sketch`, `sweep`, `loft`, `extrude_surface`, `sheet_metal_base_flange`, `miter_flange`, `tab`, `sketched_bend`, `structural_member`) enforce `sk.require_defined()` before building features. Drawn primitives (`draw_rectangle`, `draw_circle`, `draw_arc`, `draw_polygon`, `draw_slot`) defer sizing into `DrawnN` dimensions at sketch close, which automatically yield (`give_way`) if a user dimension or relation conflicts, and convert to permanent user dimensions (`DN`) if explicitly edited via `set_dimension` (`claim_drawn`).
2. **Closed-Loop Measurement & Rollback (`core/model.py`, `tools/*.py`):** Almost every mutating tool snapshots prior state (volume, body count, feature names, rebuild error keys, component poses, or dimension values) and reads the model back after execution. Dead features (error code != 0 or zero volume change) are deleted automatically (`feature_problem`, `remove_new_features`, `sw_delete_with_sketches`).
3. **Non-Destructive File Safety (`core/backup.py`, `core/autosave.py`, `core/files.py`):**
   - **Protected folders (`protected_paths`):** Any tool declaring `writes=(...)` or saving in place refuses to write inside protected directories.
   - **Copy-first original backups:** Files created outside the server (`kind="user"`) are copied exclusively (`open(..., "xb")`) to `~/FullyDefined backups/` before their first change or overwrite; if a backup fails before a save/replace, the save is refused.
   - **Server-only Auto-Save:** Only server-created `.sldprt` files (`kind="ours"`) are auto-saved (default every 5 minutes on the next changing tool call, never on a background timer, never for assemblies/drawings, never while a sketch is open).
4. **Resilient Windows COM Execution (`core/worker.py`, `core/lock.py`, `core/uiguard.py`, `core/dialogs.py`):**
   - Single dedicated STA COM worker thread (`ThreadPoolExecutor(max_workers=1)`) with timeout watchdog.
   - Cross-process Windows named mutex (`Local\solidworks-mcp-call`) so multiple concurrent AI chats cannot collide inside SOLIDWORKS.
   - UI toolbar suppression (`app.CommandInProgress = True`) during tool execution for 5x–10x faster multi-call operations.
   - Win32 `EnumWindows` modal dialog detector that aborts stuck calls early and reports exact dialog text (while ignoring modal progress windows holding `msctls_progress32` or titled `"Open Progress..."`).

---

## 2. Provenance, Licensing & Git Strategy

### License Compliance
- **Original License (`LICENSE`):** MIT License — `Copyright (c) 2026 Adino Myerson`.
- **Policy:** Preserve original copyright and license text verbatim in `LICENSE`. Append FelixAI attribution notices for newly authored modules without removing upstream attribution.

### Git Remote Configuration (Verified)
- **`origin`:** `https://github.com/quangphuc91/FelixAI.git` (Private independent development repository)
- **`upstream`:** `https://github.com/adinomyerson/FullyDefined-AI-for-SOLIDWORKS.git` (Original reference repository)
- **Baseline Commit:** `00f59d356b9df944386e88bb3beb8937867038b8` (`FullyDefined – AI for SOLIDWORKS 0.5.3`, matching `origin/main` and `upstream/main`).

### Upstream Sync Policy
- Never blindly merge `upstream/main` into FelixAI development branches.
- Never overwrite FelixAI-specific code or rewrite shared Git history.
- Evaluate upstream commits individually (especially SOLIDWORKS API workarounds or version compatibility fixes) and cherry-pick or re-implement cleanly after impact analysis.

---

## 3. Verified Technology Stack & Codebase Scale

| Aspect | Verified Implementation | Source Reference |
| :--- | :--- | :--- |
| **Language & Runtime** | Python `>=3.10` (runtime pinned to `3.12` via `.python-version`) | `files/pyproject.toml`, `files/.python-version` |
| **Build Backend** | `setuptools>=77` (`setuptools.build_meta`), dynamic version from `solidworks_mcp.version.__version__` (`"0.5.3"`) | `files/pyproject.toml`, `files/solidworks_mcp/version.py` |
| **Direct Dependencies** | `mcp>=1.25,<2` (Anthropic/official MCP Python SDK), `pywin32>=306` (Windows only) | `files/pyproject.toml` |
| **Zero Extra Image/DXF Deps** | Pure-Python stdlib BMP→PNG encoder (`struct`, `zlib`), pure-Python DXF parser/layer rewriter, pure-Python STL binary/ASCII parser | `core/images.py`, `tools/sheet_metal.py`, `tools/export.py` |
| **Packaging / Installer** | Astral `uv` (`uv.lock` frozen sync with `UV_PYTHON_PREFERENCE=only-managed`), `files/setup.ps1` (642 lines), `Install SolidWorks MCP.cmd`, `Uninstall SolidWorks MCP.cmd` | `files/setup.ps1`, `files/uv.lock` |
| **MCP Transport** | JSON-RPC over STDIO (`mcp.server.stdio.stdio_server`) with `NotificationOptions(tools_changed=True)` | `files/solidworks_mcp/main.py` |
| **CAD Target** | SOLIDWORKS 2022 (`MIN_MAJOR = 30`) through 2026 (`TESTED_MAJOR = 34`), 64-bit Windows | `core/connection.py`, `core/selfcheck.py` |
| **Codebase Size** | **21,360 lines** across **92 Python files** (`core/`: 7,427 lines / 34 files; `core/sw/`: 2,110 lines / 23 files; `tools/`: 10,841 lines / 28 files; top-level pkg: 982 lines / 7 files) + `know_how.md` (250 lines) + `setup.ps1` (642 lines) | Verified line counts in `CODEBASE_MAP.md` |

---

## 4. High-Level System Data & Control Flow

```mermaid
flowchart LR
    subgraph Clients ["AI Clients (MCP Hosts)"]
        C1["Antigravity (App & CLI)"]
        C2["Claude Desktop / Code"]
        C3["Gemini CLI / VS Code"]
    end

    subgraph Server ["MCP Server Process (solidworks-mcp)"]
        Main["main.py<br/>STDIO Server + Tool Filter"]
        Worker["core/worker.py<br/>1-Thread STA Executor + Watchdog"]
        Dialogs["core/dialogs.py<br/>Win32 Modal Detector"]
        Lock["core/lock.py<br/>Named Mutex"]
        Runner["core/runner.py<br/>Validation, UIGuard, Backup, AutoSave"]
        Tools["tools/*.py (121 Tools)<br/>via core/api.py facade"]
        Core["core/*.py Domain Engines<br/>sketch, geometry, assembly, drawing"]
        SWWrap["core/sw/*.py<br/>COM Adapters & Fallbacks"]
    end

    subgraph Host ["Windows Desktop"]
        COM["pywin32 IDispatch COM"]
        SW["SLDWORKS.exe (2022–2026)"]
    end

    Clients <-->|"JSON-RPC STDIO"| Main
    Main --> Worker
    Worker -.->|"Poll after 5s"| Dialogs
    Worker --> Lock
    Lock --> Runner
    Runner --> Tools
    Tools --> Core
    Tools --> SWWrap
    Core --> SWWrap
    SWWrap --> COM
    COM <-->|"Out-of-process RPC"| SW
```

---

## 5. Summary of Capabilities (121 Registered Tools across 8 Groups)

| Group | Tools | Always On / Switch | Scope |
| :--- | :---: | :--- | :--- |
| **`core`** | 21 | Always on | Connection, install info, document lifecycle, custom properties, units, viewport capture, face/edge listing & selection, `measure_part`, `measure_distance` |
| **`sketch`** | 20 | Settings switch | Sketches on planes/faces, offset planes, edit/close/status, 9 `draw_*` primitives, entities, relations, dimensions, `fully_define_sketch`, `fit_spline` |
| **`features`** | 26 | Settings switch | Extrude/cut/fillet/chamfer, revolve/sweep/loft/shell, linear/circular/mirror patterns, Hole Wizard, extruded surface, feature/dimension editing, equations, materials, colors, weldments & cut list |
| **`sheetmetal`** | 12 | Settings switch | Base/edge/miter flanges, tab, hem, sketched bend, forming tool, convert to sheet metal, flatten/unflatten, DXF flat pattern with `BEND` layer, sheet metal inspection |
| **`assembly`** | 20 | Settings switch | Component CRUD/move/fix/visibility/replace, flexible/rigid subassembly solving, face/sketch listing in assembly coords, exploded views, 7 mate tools (incl. `step_mate`), `check_interference` |
| **`drawing`** | 18 | Settings switch | Drawing creation (1st/3rd angle, auto-scale, spread/grid layout), sheets (blank & copy), section/detail views, move view, drawing dimensions/arrange/precision/style, center marks/lines, title block, BOM & columns, auto-balloons |
| **`export`** | 3 | Settings switch | `export_step` (AP214/AP203), `export_stl` (binary/ASCII with mesh & bbox validation), `export_pdf` (atomic write with `%PDF-` check) |
| **`guide`** | 1 | Own switch (`know_how`) | `solidworks_guide` — contextual lookup of `know_how.md` sections and recipes A–H |
| **Total** | **121** | | *(Note: `experimental` group is defined in `core/groups.py` as off-by-default, currently 0 tools)* |

---

## 6. Deployment, Diagnostics & Client Integration

- **One-Click Installer (`Install SolidWorks MCP.cmd` → `files/setup.ps1`):**
  - Installs Astral `uv` if missing; copies shipped files to `%LOCALAPPDATA%\solidworks-mcp\app`; runs `uv sync --frozen --no-dev` with isolated Python 3.12 (`<InstallDir>\python`).
  - Adds `<InstallDir>\bin\solidworks-mcp.cmd` to HKCU `Path` preserving `REG_EXPAND_SZ`.
  - Creates per-user Windows Installed Apps uninstall registry entry (`HKCU\...\Uninstall\SolidWorksMCP`, no admin required).
  - Registers the `"solidworks"` server entry in Claude Desktop (standard + Store + Claude-Data paths), Claude Code (via `claude mcp add --scope user`), Gemini CLI, Antigravity (shared `.gemini\config\mcp_config.json`), and VS Code (`mcp.json`) via `python -m solidworks_mcp.apps register`.
  - Runs an automated end-to-end live CAD verification (`solidworks-mcp doctor --check`) that builds a 40×20×10 mm block with a Ø6 mm Hole Wizard hole and checks the measured volume against `7717.2567 ± 0.01 mm³`.
- **Diagnostics (`solidworks-mcp doctor`):** Runs independently of the MCP server; checks OS, 64-bit Python, packages, settings, MSIX AppData redirection copies, AI app configs, SOLIDWORKS registry/running instance/templates, tail of logs, and writes a PII-redacted `doctor-YYYYMMDD-HHMMSS.txt` report.
