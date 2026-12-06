# FelixAI – System & Technical Architecture

> **Verification Status:** 100% source-verified by tracing every module in `files/solidworks_mcp/`.

---

## 1. Architectural Rationale: Why It Is Built This Way

The architecture is shaped directly by four hard constraints of automating **SOLIDWORKS via out-of-process Windows COM** from an **asynchronous Python MCP server**:

1. **Single-Threaded Apartment (STA) COM Affinity:** `pywin32` late-bound COM proxies (`IDispatch`) are bound to the thread that called `pythoncom.CoInitialize()`. Any cross-thread COM access fails or deadlocks. Therefore, all SOLIDWORKS access is serialized onto **one dedicated worker thread** (`core/worker.py`).
2. **Unkillable Blocking Calls & Modal Dialogs:** When a SOLIDWORKS API call triggers a modal UI dialog (license warning, save prompt, rebuild warning), the COM RPC call blocks indefinitely, and Python threads cannot be forcibly killed. The asyncio event loop must therefore poll out-of-band via Win32 `EnumWindows` (`core/dialogs.py`) and **abandon** the future cleanly, refusing subsequent calls until the human dismisses the dialog.
3. **Multi-Process Contention Across AI Chats:** Each chat tab or CLI session spawns its own `solidworks-mcp` OS process, yet all processes talk to the **single desktop `SLDWORKS.exe` instance**. An OS-level Windows Named Mutex (`Local\solidworks-mcp-call` in `core/lock.py`) serializes calls across processes.
4. **Toolbar Repaint Latency & Stale State:** SOLIDWORKS refreshes UI toolbars whenever it goes idle between API calls, causing dramatic slowdowns in sketch loops. Setting `app.CommandInProgress = True` (`core/uiguard.py`) suppresses idle toolbar repaints for the duration of a tool call.

---

## 2. Layered Component Architecture

```mermaid
graph TB
    subgraph Entry ["1. Entrypoints & Diagnostics"]
        CLI["cli.py / __main__.py"]
        Main["main.py (MCP Server)"]
        Doctor["doctor.py (Health + Live Build Check)"]
        Apps["apps.py (AI Client Config Editor)"]
    end

    subgraph Infra ["2. Execution Frame & Concurrency"]
        Headless["core/headless.py<br/>Non-Windows Stand-ins"]
        Registry["core/registry.py<br/>@tool + Strict Schema Check"]
        Groups["core/groups.py<br/>Dynamic Group Switchboard"]
        Worker["core/worker.py<br/>STA Executor + Watchdog"]
        Dialogs["core/dialogs.py<br/>Win32 Modal Detector"]
        Lock["core/lock.py<br/>Local\\solidworks-mcp-call Mutex"]
        Runner["core/runner.py<br/>GuardedContext + 12-Step Pipeline"]
        UIGuard["core/uiguard.py<br/>CommandInProgress Ref-Count"]
        Results["core/results.py<br/>Err Enum + Compact JSON + Pruning"]
    end

    subgraph Safety ["3. File Safety & Configuration"]
        Settings["core/settings.py<br/>%APPDATA%\\solidworks-mcp"]
        Files["core/files.py<br/>protected_paths Guard"]
        Backup["core/backup.py<br/>Copy-First Original Protection"]
        AutoSave["core/autosave.py<br/>Server-Part Periodic Snapshots"]
        Log["core/log.py<br/>Per-PID SafeRotatingFileHandler"]
    end

    subgraph Facade ["4. Public Contract Facade"]
        API["core/api.py (API_VERSION = 1)<br/>Single Import Boundary for tools/"]
    end

    subgraph Domain ["5. CAD Domain Engines (core/)"]
        Sketch["core/sketch.py (1,202L)<br/>Order, Pending DrawnN, Solver"]
        Model["core/model.py (341L)<br/>Tree, Volume, Feature Verify"]
        Geom["core/geometry.py (283L)<br/>3D Closest-Point & Curves"]
        Select["core/selecting.py (181L)<br/>SHA-1 Geometry Stamps"]
        Planes["core/planes.py (314L)<br/>i18n Plane & Origin Resolver"]
        Dims["core/dimensions.py (342L)<br/>Multi-Config Safety Plans"]
        Asm["core/assembly.py (852L)<br/>Transforms, Refs, Interference"]
        Dwg["core/drawing.py (661L)<br/>View/Sheet Math, Entities, Tables"]
        Cap["core/capture.py + images.py<br/>Viewport Capture + Pure-Py PNG"]
        Doc["core/document.py + units.py"]
    end

    subgraph Tools ["6. MCP Tools (27 Modules, 121 Tools)"]
        ToolMods["tools/*.py (10,841L)<br/>Loaded via core/loading.py"]
    end

    subgraph COMLayer ["7. COM Interop Layer"]
        Conn["core/connection.py<br/>Singleton SldWorks.Application"]
        COM["core/com.py<br/>value(), byref_int(), call_token()"]
        SW["core/sw/*.py (22 Modules, 2,110L)<br/>Version Fallbacks & VARIANTs"]
    end

    CLI --> Main
    CLI --> Doctor
    Main --> Headless
    Main --> Registry
    Main --> Groups
    Main --> Worker
    Worker --> Dialogs
    Worker --> Lock
    Lock --> Runner
    Runner --> UIGuard
    Runner --> Files
    Runner --> Backup
    Runner --> AutoSave
    Runner --> Results
    Runner --> ToolMods
    ToolMods --> API
    API --> Domain
    API --> SW
    API --> Conn
    API --> COM
    Domain --> SW
    Domain --> COM
    SW --> COM
    Conn --> COM
```

---

## 3. Startup & Module Loading Lifecycle

1. **`cli.py:run()`:**
   - No args → imports `.main.run` lazily and launches `asyncio.run(main())`.
   - `doctor` / `doctor --check` → imports `.doctor` lazily so diagnostics still run even if `mcp` or `pywin32` is missing.
2. **`main.py` import sequence (order-sensitive):**
   - Calls `headless.install()` **first**: on non-Windows, inserts `_StandIn` mock modules into `sys.modules` for all 11 Win32 names (`pythoncom`, `pywintypes`, `win32api`, `win32con`, `win32event`, `win32gui`, `win32process`, `win32ts`, `winreg`, `win32com`, `win32com.client`) so `initialize` and `tools/list` work on macOS/Linux/CI while refusing tool execution.
   - Calls `log.setup()` — creates per-PID rotating log (`solidworks_mcp-<pid>.log`), prunes logs older than 7 days, suppresses noisy third-party loggers.
   - Imports `.tools` → `tools/__init__.py` invokes `core/loading.py:load_modules(__name__, MODULES + DEV_MODULES)`.
     - Loads all 27 built-in modules plus any `dev_*.py` modules present during local development.
     - **Failure isolation:** Snapshots `set(TOOLS)` before each module import. If a module raises, any tools it partially registered are popped and the error is recorded in `LOAD_ERRORS[module]`, leaving all other tool modules operational.
   - Registers `@tool(...)` descriptors in `core/registry.py:TOOLS`:
     - **Strict import-time contract checks:** Rejects duplicate names across modules, schema keys not in Python signature, non-default params missing from `required`, `required` params that have defaults, and `writes` names not in signature.
   - Instantiates `Server("solidworks-mcp-server", version=__version__, instructions=instructions() or None)` where `instructions()` extracts `## In short` from `know_how.md` (unless `"know_how": false`).
3. **`main()` async loop:**
   - Runs `selfcheck.startup()` (logs version and any `LOAD_ERRORS`).
   - Serves MCP over `stdio_server()` with `NotificationOptions(tools_changed=True)`.

---

## 4. End-to-End Tool Execution Pipeline

```mermaid
sequenceDiagram
    autonumber
    participant Client as MCP Client
    participant Main as main.py
    participant Worker as core/worker.py
    participant Lock as core/lock.py
    participant Runner as core/runner.py
    participant UIGuard as core/uiguard.py
    participant Backup as core/backup.py
    participant Tool as tools/*.py
    participant AutoSave as core/autosave.py
    participant SW as SOLIDWORKS

    Client->>Main: tools/call(name, arguments)
    Main->>Main: Check TOOLS, headless, groups.is_on()
    Main->>Worker: await worker.run(name, job, timeout)
    alt Abandoned job still running
        Worker-->>Main: WorkerError(Err.BUSY)
    end
    Worker->>Lock: STA thread: WaitForSingleObject(mutex, lock_wait_s)
    Lock->>Runner: runner.run(name, arguments)
    Runner->>Runner: Increment com.call_number[0]
    Runner->>Runner: Check units, unknown args (difflib), required args, writes (protected_paths)
    Runner->>UIGuard: On first ctx.app access -> CommandInProgress = True
    Runner->>Runner: _check_needs(ctx, tool) + handoff doc
    Runner->>Backup: backup.before() -> copy replaced files & dirty user docs before save
    Runner->>Tool: tool.func(ctx, **args)
    loop Every dialog_poll_s (1s) after dialog_check_after_s (5s)
        Worker-->>SW: EnumWindows(pid) via core/dialogs.py
    end
    Tool->>SW: COM calls via core/sw/* & domain engines
    SW-->>Tool: Return data / geometry
    Tool-->>Runner: Result (ok or ToolError)
    Runner->>Backup: backup.after() -> copy untouched user file on first change
    Runner->>AutoSave: autosave.after() -> save server-owned .sldprt if interval elapsed
    opt result.success and tool.clears_selection
        Runner->>SW: doc.ClearSelection2(True)
    end
    Runner->>Runner: com.end_call() -> flush per-call caches
    Runner->>UIGuard: finally: unwind() -> CommandInProgress = False
    Lock->>Lock: finally: ReleaseMutex()
    Runner-->>Main: Result
    opt outcome.success and tool.changes_tool_list
        Main->>Client: send_tool_list_changed()
    end
    Main->>Main: Result.text(max_result_chars) + cap_text() + base64 PNG
    Main-->>Client: [TextContent, optional ImageContent]
```

### Key Architectural Details in the Pipeline
1. **Context Handoff Optimization (`core/runner.py:37-59`):** `_check_needs` reads `ctx.doc` once to verify `doc_type`. It stores that COM reference in `ctx._handoff` so the tool's *first* `ctx.doc` read avoids a duplicate COM round-trip. Accessing `ctx.app` clears `_handoff`.
2. **Error Classification (`core/connection.py:61-89`, `core/runner.py:151-175`):** When an unexpected exception escapes a tool, `connection.after_error(e)` checks in order:
   - `com.GONE` HRESULTs (`RPC_S_SERVER_UNAVAILABLE`, `RPC_S_CALL_FAILED`, `RPC_S_CALL_FAILED_DNE`, `RPC_E_DISCONNECTED`, `CO_E_OBJNOTCONNECTED`) → drops `connection.app/pid` and returns `Err.CONNECTION`.
   - `com.BUSY` HRESULTs (`RPC_E_CALL_REJECTED`, `RPC_E_SERVERCALL_RETRYLATER`) → checks open dialogs, keeps connection, returns `Err.BUSY`.
   - Active modal dialogs (`dialogs.find_dialogs(pid)`) → returns `Err.BUSY` naming the dialog.
   - Live probe `value(self.app, "RevisionNumber")` → if it answers, the error is a server bug (`Err.INTERNAL` + `SUPPORT_LINE`); if it fails, returns `Err.BUSY` or `Err.CONNECTION` (`NO_ANSWER`).
3. **Abandoned Call & Auto-Save Awareness (`core/worker.py:124-152`):** If a timeout or dialog hits while `autosave.saving()` is active, `WorkerError` explicitly tells the AI `"{name} made its change (do not repeat it); the auto-save of {saving} is waiting..."` so the AI doesn't duplicate a feature.
4. **Per-Call Cache Scoping (`core/com.py:14-38`):** Caches (`com._types`, `sketch._listing`, `sketch._keyed_read`, `sketch._keys_read`) are keyed by `com.call_token() = (call_number[0], threading.get_ident())` and explicitly emptied via `@com.at_call_end` hooks at the end of every tool call so COM object references never leak across calls or threads.
5. **Token-Safe Result Compaction (`core/results.py:58-108`):**
   - Format: `[SUCCESS]` / `[ERROR]` + `Error Code: <code> (<NAME>)` + compact JSON (`separators=(",", ":")`, `ensure_ascii=False`).
   - If rendered length exceeds `max_result_chars` (default `40,000`), `shorten_records()` cuts 10% slices off the end of the longest top-level or 1-level-nested lists (whole records only), inserting `data["omitted"]` and a summary note. `main._capped()` then applies `cap_text()` as a final hard backstop.

---

## 5. Persistent State, Storage & Configuration

| Store | Path / Key | Lifetime | Notes |
| :--- | :--- | :--- | :--- |
| **User Settings** | `%APPDATA%\solidworks-mcp\settings.json` (or `SWMCP_HOME`, fallback `%TEMP%\solidworks-mcp`) | Persistent | Merged over 19 keys in `core/settings.py:DEFAULTS`. Unknown keys warned once. |
| **Logs** | `<home>\solidworks_mcp-<pid>.log` (+ `.1`..`.3`) | 7 days (pruned) | `SafeRotatingFileHandler` (5 MB × 3 backups); per-PID avoids multi-process file-lock crashes. |
| **User Backups** | `~/FullyDefined backups/<stem> YYYY-MM-DD HHMMSS[ (n)].ext` | Persistent | Outside AppData intentionally (MSIX Store Claude Desktop redirects AppData writes). |
| **Mutex Note** | `%TEMP%\solidworks-mcp-lock.json` | Per active call | Records `{pid, tool, since}` so contending chats can name who holds SOLIDWORKS. |
| **In-Memory Session State** | `connection`, `worker`, `backup._docs/_written`, `autosave._last`, `sketch._order/_pending_sizes/_last_define`, `selecting._listed`, `planes._known` (LRU 64), `materials._cache`, `units._default` | Process lifetime | **Architectural risk:** Multiple module-level mutable globals (see `TECHNICAL_DEBT.md`). |

---

## 6. Design Patterns Identified in the Codebase

1. **Facade Pattern (`core/api.py`):** Enforces a single documented public boundary (`API_VERSION = 1`, `__all__`) between `tools/` and `core/`.
2. **Decorator Registry + Introspection Validation (`core/registry.py`):** `@tool` validates Python signatures against JSON schemas at import time.
3. **Adapter + Strategy Fallback (`core/sw/features.py`, `core/sw/patterns.py`):** `_first_that_works` dynamically probes version-specific COM signatures (`FeatureExtrusion2` 23p → 20p → `FeatureExtrusion3`, `FeatureCut3` → `FeatureCut4`, `FeatureFillet3` → `SimpleFillet`).
4. **Scoped Context Managers for COM State Mutation:**
   - `sketch.exact_input(doc)` (`AddToDB`)
   - `sketch.silent_dimensions(app)` (preferences 10/100/101)
   - `document.length_unit_during(doc, unit)` (preferences 47/263 with restore check)
   - `sw.drawing.sw_auto_view_scaling(app)` (preference 86)
   - `uiguard` depth-counted `CommandInProgress` guard.
5. **Optimistic Transaction + Rollback:** Feature, dimension, equation, mate, and batch-annotation tools snapshot pre-call state and roll back on COM failure, rebuild errors, or zero geometric effect.
6. **Geometry Fingerprinting (Optimistic Concurrency Control):** `core/selecting.py` hashes face/edge geometry (SHA-1) so stale 1-based IDs from earlier turns are rejected if the model changed.
7. **Zero-Cost English Fast Path + Lazy i18n Fallback (`core/planes.py`):** Always tries English names (`"Front Plane"`, `"Point1@Origin"`) first; only walks the feature tree and checks `IRefPlane.Transform` normals on miss.
