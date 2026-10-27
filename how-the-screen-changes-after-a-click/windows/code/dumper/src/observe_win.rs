//! how-the-screen-changes-after-a-click on Windows: the twin of observe.rs, through UI Automation.
//!
//!   dumper events --pid P[,P2] --secs S                          task 2: event logger
//!   (events and poll also take --hwnd H instead of --pid: that one window's subtree)
//!   dumper poll   --pid P[,P2] [--title T] --every-ms 50 --secs 5 --out F.jsonl.gz   task 3
//!   dumper diffbench --a A.jsonl.gz --b B.jsonl.gz --runs 100    task 6 (diffcore.rs)
//!
//!   dumper gridprobe --title T --rows R --cols C --far ROW,COL   PR 4: cells of a big grid
//!
//! Every timestamp printed is QueryPerformanceCounter in milliseconds (`mono_ms`),
//! the clock Python's time.perf_counter() reads on Windows, so the driver (which
//! does the click), the logger and the poller share one time line.
//!
//! Events: handlers are registered on the desktop root with subtree scope, as a
//! screen reader does, and only events whose sender belongs to one of the --pid
//! processes are kept (the Linux logger filters by application the same way).
//! Each handler is given a cache request for ProcessId/ControlType/Name, so
//! reading the sender inside the handler costs no extra cross-process call.
//!
//! Poll: every top-level UIA element owned by a --pid process, plus (for UWP
//! apps, whose frame belongs to ApplicationFrameHost) any top-level element whose
//! name contains --title, read with ONE cache request per window (the cachetree
//! walk of windows.rs: the batched read the spec prescribes for Windows).

use std::io::Write;
use std::sync::Mutex;
use std::time::{Duration, Instant};

use windows::Win32::System::Com::{CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED, CoCreateInstance, CoInitializeEx, SAFEARRAY};
use windows::Win32::System::Performance::{QueryPerformanceCounter, QueryPerformanceFrequency};
use windows::Win32::System::Variant::{VARIANT, VT_BSTR, VT_I4, VT_BOOL};
use windows::Win32::UI::Accessibility::*;
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};
use windows::core::{BSTR, Interface, Ref, implement};

use crate::diffcore::{arg, fingerprints};
use crate::model::{Node, Snapshot, WindowInfo};
use crate::windows::{Mode, walk_cached};

/// QueryPerformanceCounter in ms (Rust's Instant uses the same counter but hides its value).
pub fn mono_ms() -> f64 {
    let (mut c, mut f) = (0i64, 0i64);
    unsafe {
        let _ = QueryPerformanceCounter(&mut c);
        let _ = QueryPerformanceFrequency(&mut f);
    }
    c as f64 * 1000.0 / f as f64
}

fn pids() -> Vec<i32> {
    arg("--pid").map(|s| s.split(',').filter_map(|p| p.trim().parse().ok()).collect()).unwrap_or_default()
}

fn hwnd_arg() -> Option<windows::Win32::Foundation::HWND> {
    arg("--hwnd").map(|h| windows::Win32::Foundation::HWND(h.parse::<isize>().expect("--hwnd") as *mut core::ffi::c_void))
}

fn init() -> IUIAutomation {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        CoInitializeEx(None, COINIT_MULTITHREADED).ok().expect("CoInitializeEx");
        CoCreateInstance(&CUIAutomation8, None, CLSCTX_INPROC_SERVER).expect("create CUIAutomation8")
    }
}

fn json_str(s: &str) -> String {
    serde_json::to_string(s).unwrap()
}

// ------------------------------------------------------------------ events

const EVENTS: &[(UIA_EVENT_ID, &str)] = &[
    (UIA_ToolTipOpenedEventId, "tooltip-opened"),
    (UIA_ToolTipClosedEventId, "tooltip-closed"),
    (UIA_MenuOpenedEventId, "menu-opened"),
    (UIA_MenuClosedEventId, "menu-closed"),
    (UIA_MenuModeStartEventId, "menu-mode-start"),
    (UIA_MenuModeEndEventId, "menu-mode-end"),
    (UIA_Window_WindowOpenedEventId, "window-opened"),
    (UIA_Window_WindowClosedEventId, "window-closed"),
    (UIA_Invoke_InvokedEventId, "invoked"),
    (UIA_Text_TextChangedEventId, "text-changed"),
    (UIA_Text_TextSelectionChangedEventId, "text-selection-changed"),
    (UIA_TextEdit_TextChangedEventId, "textedit-text-changed"),
    (UIA_LiveRegionChangedEventId, "live-region-changed"),
    (UIA_AsyncContentLoadedEventId, "async-content-loaded"),
    (UIA_Selection_InvalidatedEventId, "selection-invalidated"),
    (UIA_SelectionItem_ElementSelectedEventId, "element-selected"),
    (UIA_SelectionItem_ElementAddedToSelectionEventId, "element-added-to-selection"),
    (UIA_SelectionItem_ElementRemovedFromSelectionEventId, "element-removed-from-selection"),
    (UIA_LayoutInvalidatedEventId, "layout-invalidated"),
    (UIA_SystemAlertEventId, "system-alert"),
];

const PROPS: &[(UIA_PROPERTY_ID, &str)] = &[
    (UIA_NamePropertyId, "name"),
    (UIA_ValueValuePropertyId, "value"),
    (UIA_ToggleToggleStatePropertyId, "toggle-state"),
    (UIA_ExpandCollapseExpandCollapseStatePropertyId, "expand-collapse-state"),
    (UIA_IsEnabledPropertyId, "is-enabled"),
    (UIA_IsOffscreenPropertyId, "is-offscreen"),
    (UIA_HasKeyboardFocusPropertyId, "has-keyboard-focus"),
    (UIA_SelectionItemIsSelectedPropertyId, "is-selected"),
    (UIA_BoundingRectanglePropertyId, "bounding-rectangle"),
    (UIA_LegacyIAccessibleValuePropertyId, "legacy-value"),
    (UIA_LegacyIAccessibleNamePropertyId, "legacy-name"),
    (UIA_LegacyIAccessibleStatePropertyId, "legacy-state"),
    (UIA_ItemStatusPropertyId, "item-status"),
    (UIA_HelpTextPropertyId, "help-text"),
    (UIA_RangeValueValuePropertyId, "range-value"),
    (UIA_FullDescriptionPropertyId, "full-description"),
];

#[implement(
    IUIAutomationEventHandler,
    IUIAutomationPropertyChangedEventHandler,
    IUIAutomationStructureChangedEventHandler,
    IUIAutomationFocusChangedEventHandler,
    IUIAutomationNotificationEventHandler
)]
struct Logger {
    pids: Vec<i32>,
    lines: &'static Mutex<Vec<String>>,
}

impl Logger {
    /// CLOCK: the moment our handler was called. Reads only cached values.
    fn log(&self, sender: &Ref<IUIAutomationElement>, kind: &str, extra: &str) {
        let t = mono_ms();
        let Some(el) = sender.as_ref() else { return };
        // pid 0: the sender is already gone (a removed child, a closed window); kept, marked.
        let pid = unsafe { el.CachedProcessId() }.unwrap_or(0);
        if !self.pids.is_empty() && pid != 0 && !self.pids.contains(&pid) {
            return;
        }
        let role = unsafe { el.CachedControlType() }.map(|c| c.0).unwrap_or(0);
        let name: String = unsafe { el.CachedName() }.map(|b| b.to_string()).unwrap_or_default();
        let line = format!(
            "{{\"mono_ms\":{t:.3},\"event\":{},\"role\":{role},\"name\":{},\"pid\":{pid}{extra}}}",
            json_str(kind),
            json_str(&name.chars().take(120).collect::<String>())
        );
        self.lines.lock().unwrap().push(line);
    }
}

fn variant_text(v: &VARIANT) -> String {
    unsafe {
        let inner = &v.Anonymous.Anonymous;
        if inner.vt == VT_BSTR {
            inner.Anonymous.bstrVal.to_string().chars().take(120).collect()
        } else if inner.vt == VT_I4 {
            inner.Anonymous.lVal.to_string()
        } else if inner.vt == VT_BOOL {
            (inner.Anonymous.boolVal.0 != 0).to_string()
        } else {
            format!("vt{}", inner.vt.0)
        }
    }
}

impl IUIAutomationEventHandler_Impl for Logger_Impl {
    fn HandleAutomationEvent(&self, sender: Ref<IUIAutomationElement>, eventid: UIA_EVENT_ID) -> windows::core::Result<()> {
        let kind = EVENTS.iter().find(|e| e.0 == eventid).map(|e| e.1).unwrap_or("other");
        self.log(&sender, &format!("automation:{kind}"), "");
        Ok(())
    }
}

impl IUIAutomationPropertyChangedEventHandler_Impl for Logger_Impl {
    #[allow(invalid_reference_casting)] // deliberate, see the end of this function
    fn HandlePropertyChangedEvent(&self, sender: Ref<IUIAutomationElement>, propertyid: UIA_PROPERTY_ID, newvalue: &VARIANT) -> windows::core::Result<()> {
        let kind = PROPS.iter().find(|p| p.0 == propertyid).map(|p| p.1).unwrap_or("other");
        self.log(&sender, &format!("property-changed:{kind}"), &format!(",\"new\":{}", json_str(&variant_text(newvalue))));
        // windows 0.62's generated shim receives UIA's VARIANT BY VALUE (a bitwise
        // copy) and, since VARIANT implements Drop, frees it when we return; UIA then
        // frees its original: a double free, heap corruption (0xC0000374) after a few
        // string-valued events. That killed the logger and lost every event of a rep
        // in the first run. Blank the shim's copy so its drop frees nothing. A
        // volatile write, so the compiler cannot drop it as a write through `&`.
        unsafe { std::ptr::write_volatile(newvalue as *const VARIANT as *mut VARIANT, VARIANT::default()) };
        Ok(())
    }
}

impl IUIAutomationStructureChangedEventHandler_Impl for Logger_Impl {
    #[allow(non_upper_case_globals)]
    fn HandleStructureChangedEvent(&self, sender: Ref<IUIAutomationElement>, changetype: StructureChangeType, _runtimeid: *const SAFEARRAY) -> windows::core::Result<()> {
        let kind = match changetype {
            StructureChangeType_ChildAdded => "child-added",
            StructureChangeType_ChildRemoved => "child-removed",
            StructureChangeType_ChildrenInvalidated => "children-invalidated",
            StructureChangeType_ChildrenBulkAdded => "children-bulk-added",
            StructureChangeType_ChildrenBulkRemoved => "children-bulk-removed",
            StructureChangeType_ChildrenReordered => "children-reordered",
            _ => "other",
        };
        self.log(&sender, &format!("structure-changed:{kind}"), "");
        Ok(())
    }
}

impl IUIAutomationFocusChangedEventHandler_Impl for Logger_Impl {
    fn HandleFocusChangedEvent(&self, sender: Ref<IUIAutomationElement>) -> windows::core::Result<()> {
        self.log(&sender, "focus-changed", "");
        Ok(())
    }
}

impl IUIAutomationNotificationEventHandler_Impl for Logger_Impl {
    fn HandleNotificationEvent(
        &self,
        sender: Ref<IUIAutomationElement>,
        _kind: NotificationKind,
        _processing: NotificationProcessing,
        displaystring: &BSTR,
        _activityid: &BSTR,
    ) -> windows::core::Result<()> {
        self.log(&sender, "notification", &format!(",\"new\":{}", json_str(&displaystring.to_string())));
        Ok(())
    }
}

pub fn events() {
    let secs: f64 = arg("--secs").map(|s| s.parse().unwrap()).unwrap_or(10.0);
    let pids = pids();
    let uia = init();
    let lines: &'static Mutex<Vec<String>> = Box::leak(Box::new(Mutex::new(Vec::with_capacity(4096))));
    unsafe {
        // --hwnd H: listen to that window's subtree only (File Explorer shares its
        // process with the taskbar, so a pid filter would let the taskbar in).
        let root = match hwnd_arg() {
            Some(h) => uia.ElementFromHandle(h).expect("ElementFromHandle(--hwnd)"),
            None => uia.GetRootElement().expect("root"),
        };
        let cache = uia.CreateCacheRequest().unwrap();
        for id in [UIA_ProcessIdPropertyId, UIA_ControlTypePropertyId, UIA_NamePropertyId] {
            cache.AddProperty(id).unwrap();
        }
        let logger: Logger = Logger { pids: if hwnd_arg().is_some() { Vec::new() } else { pids.clone() }, lines };
        let unknown: windows::core::IUnknown = logger.into();
        let ev: IUIAutomationEventHandler = unknown.cast().unwrap();
        let pc: IUIAutomationPropertyChangedEventHandler = unknown.cast().unwrap();
        let sc: IUIAutomationStructureChangedEventHandler = unknown.cast().unwrap();
        let fc: IUIAutomationFocusChangedEventHandler = unknown.cast().unwrap();
        let nt: IUIAutomationNotificationEventHandler = unknown.cast().unwrap();
        let scope = TreeScope_Subtree;
        let mut failed = Vec::new();
        let skip = std::env::var("DUMPER_EVENTS_SKIP").unwrap_or_default();
        let on = |g: &str| !skip.split(',').any(|x| x == g);
        for (id, name) in EVENTS.iter().filter(|_| on("auto")) {
            if uia.AddAutomationEventHandler(*id, &root, scope, &cache, &ev).is_err() {
                failed.push(name.to_string());
            }
        }
        let ids: Vec<UIA_PROPERTY_ID> = PROPS.iter().map(|p| p.0).collect();
        if on("prop") && uia.AddPropertyChangedEventHandlerNativeArray(&root, scope, &cache, &pc, &ids).is_err() {
            failed.push("property-changed".into());
        }
        if on("struct") && uia.AddStructureChangedEventHandler(&root, scope, &cache, &sc).is_err() {
            failed.push("structure-changed".into());
        }
        if on("focus") && uia.AddFocusChangedEventHandler(&cache, &fc).is_err() {
            failed.push("focus-changed".into());
        }
        match uia.cast::<IUIAutomation5>() {
            Ok(u5) => {
                if on("notif") && u5.AddNotificationEventHandler(&root, scope, &cache, &nt).is_err() {
                    failed.push("notification".into());
                }
            }
            Err(_) => failed.push("notification (no IUIAutomation5)".into()),
        }
        eprintln!("listening to pids {pids:?} for {secs} s; registration failed for {failed:?}");
        println!("{{\"ready\":true,\"mono_ms\":{:.3},\"pids\":{pids:?},\"failed\":{}}}", mono_ms(), serde_json::to_string(&failed).unwrap());
        std::io::stdout().flush().ok();

        std::thread::sleep(Duration::from_secs_f64(secs));
        let _ = uia.RemoveAllEventHandlers();
    }
    // Printed only at the end, so writing never delays a handler.
    let mut out = std::io::stdout().lock();
    for l in lines.lock().unwrap().iter() {
        writeln!(out, "{l}").ok();
    }
}

// ------------------------------------------------------------------ poll

/// Every top-level element of the target processes (or titled like --title).
unsafe fn targets(uia: &IUIAutomation, root: &IUIAutomationElement, pids: &[i32], title: Option<&str>) -> Vec<IUIAutomationElement> {
    unsafe {
        if let Some(h) = hwnd_arg() {
            return uia.ElementFromHandle(h).ok().into_iter().collect();
        }
        let req = uia.CreateCacheRequest().unwrap();
        req.AddProperty(UIA_ProcessIdPropertyId).unwrap();
        req.AddProperty(UIA_NamePropertyId).unwrap();
        let cond = uia.CreateTrueCondition().unwrap();
        let Ok(all) = root.FindAllBuildCache(TreeScope_Children, &cond, &req) else { return Vec::new() };
        let n = all.Length().unwrap_or(0);
        let mut out = Vec::new();
        for i in 0..n {
            let Ok(el) = all.GetElement(i) else { continue };
            let pid = el.CachedProcessId().unwrap_or(0);
            let name = el.CachedName().map(|b| b.to_string()).unwrap_or_default();
            if pids.contains(&pid) || title.is_some_and(|t| name.contains(t)) {
                out.push(el);
            }
        }
        out
    }
}

/// One snapshot of the whole app: each top-level window walked with one cache
/// request, then concatenated (window roots have no parent).
pub unsafe fn snapshot_app(uia: &IUIAutomation, root: &IUIAutomationElement, pids: &[i32], title: Option<&str>) -> Snapshot {
    unsafe {
        let info = WindowInfo { process: String::new(), title: String::new(), pid: 0, toolkit: String::new(), active: true, screen_rect: None, hwnd: None };
        let t = Instant::now();
        let mut nodes: Vec<Node> = Vec::new();
        let (mut calls, mut failed) = (1, 0);
        for w in targets(uia, root, pids, title) {
            let s = walk_cached(uia, &w, info.clone(), false, Mode::CacheTree);
            calls += s.calls;
            failed += s.failed_calls;
            let off = nodes.len();
            for mut n in s.nodes {
                n.idx += off;
                n.parent_idx = n.parent_idx.map(|p| p + off);
                nodes.push(n);
            }
        }
        let walk_ms = t.elapsed().as_secs_f64() * 1000.0;
        Snapshot {
            snapshot_id: String::new(),
            window: info,
            node_count: nodes.len(),
            max_depth: nodes.iter().map(|n| n.depth).max().unwrap_or(0),
            walk_ms,
            calls,
            failed_calls: failed,
            truncated: None,
            nodes,
        }
    }
}

pub fn poll() {
    let pids = pids();
    let title = arg("--title");
    let every = Duration::from_secs_f64(arg("--every-ms").map(|s| s.parse::<f64>().unwrap()).unwrap_or(50.0) / 1000.0);
    let secs: f64 = arg("--secs").map(|s| s.parse().unwrap()).unwrap_or(5.0);
    let out = arg("--out").expect("--out");
    let uia = init();
    let root = unsafe { uia.GetRootElement() }.expect("root");
    println!("{{\"ready\":true,\"mono_ms\":{:.3}}}", mono_ms());
    std::io::stdout().flush().ok();

    let mut snaps: Vec<(f64, f64, Snapshot)> = Vec::new();
    let start = Instant::now();
    let end = start + Duration::from_secs_f64(secs);
    let mut due = start;
    while Instant::now() < end {
        if let Some(d) = due.checked_duration_since(Instant::now()) {
            std::thread::sleep(d);
        }
        // CLOCK: walk start and end, both QPC ms
        let t0 = mono_ms();
        let snap = unsafe { snapshot_app(&uia, &root, &pids, title.as_deref()) };
        let t1 = mono_ms();
        snaps.push((t0, t1, snap));
        // next walk starts `every` after this one STARTED, or at once if the walk took longer
        due += every;
        if due < Instant::now() {
            due = Instant::now();
        }
    }
    // Written only after polling, so writing never slows the polling down.
    let f = std::fs::File::create(&out).expect("create --out");
    let mut gz = flate2::write::GzEncoder::new(f, flate2::Compression::fast());
    for (i, (t0, t1, s)) in snaps.iter().enumerate() {
        let fps = fingerprints(&s.nodes);
        let nodes: Vec<serde_json::Value> = s
            .nodes
            .iter()
            .zip(&fps)
            .map(|(n, fp)| serde_json::json!([fp, n.name, n.value, n.states, n.actions, n.bounds.as_ref().map(|b| [b.x, b.y, b.w, b.h]), n.role, n.handle]))
            .collect();
        let rec = serde_json::json!({"i": i, "t0": t0, "t1": t1, "walk_ms": s.walk_ms, "n": s.node_count, "failed": s.failed_calls, "nodes": nodes});
        writeln!(gz, "{rec}").unwrap();
    }
    gz.finish().unwrap();
    eprintln!("{} snapshots written to {out}", snaps.len());
}

// ------------------------------------------------------------------ gridprobe (PR 4 follow-up)
/// `dumper gridprobe --title T [--app A] [--rows R] [--cols C] [--far ROW,COL]`
///
/// Can UIA reach the cells of a big sheet? Finds the first element with the Grid
/// pattern in the window, prints its row/column counts, reads cells (0..R, 0..C)
/// through GridPattern.GetItem (name + value, one call each), then the far
/// cells given by --far (default: the last row and column the grid reports, and
/// the given data corner), timing each read.
pub fn gridprobe() {
    let uia = init();
    let title = arg("--title");
    let app = arg("--app");
    let rows: i32 = arg("--rows").map(|s| s.parse().unwrap()).unwrap_or(40);
    let cols: i32 = arg("--cols").map(|s| s.parse().unwrap()).unwrap_or(15);
    unsafe {
        let Some(hwnd) = crate::windows::find_window(app.as_deref(), title.as_deref()) else {
            eprintln!("no matching window");
            std::process::exit(1)
        };
        let root = uia.ElementFromHandle(hwnd).expect("ElementFromHandle");
        let cond = uia.CreatePropertyCondition(UIA_IsGridPatternAvailablePropertyId, &VARIANT::from(true)).unwrap();
        let t = Instant::now();
        let found = root.FindFirst(TreeScope_Descendants, &cond);
        let find_ms = t.elapsed().as_secs_f64() * 1000.0;
        let Ok(grid_el) = found else {
            println!("{{\"grid\":null,\"find_ms\":{find_ms:.1}}}");
            return;
        };
        let grid: IUIAutomationGridPattern = grid_el.GetCurrentPatternAs(UIA_GridPatternId).expect("grid pattern");
        let (rc, cc) = (grid.CurrentRowCount().unwrap_or(-1), grid.CurrentColumnCount().unwrap_or(-1));
        let gname = grid_el.CurrentName().map(|b| b.to_string()).unwrap_or_default();
        let gtype = grid_el.CurrentControlType().map(|c| c.0).unwrap_or(0);
        println!("{{\"grid\":{},\"control_type\":{gtype},\"rows\":{rc},\"cols\":{cc},\"find_ms\":{find_ms:.1}}}", json_str(&gname));
        let read = |r: i32, c: i32| -> String {
            let t = Instant::now();
            let item = grid.GetItem(r, c);
            let (name, value, offscreen, ok) = match &item {
                Ok(el) => (
                    el.CurrentName().map(|b| b.to_string()).unwrap_or_default(),
                    el.GetCurrentPropertyValue(UIA_ValueValuePropertyId).ok().map(|v| variant_text(&v)).unwrap_or_default(),
                    el.CurrentIsOffscreen().map(|b| b.as_bool()).unwrap_or(false),
                    true,
                ),
                Err(_) => (String::new(), String::new(), false, false),
            };
            let ms = t.elapsed().as_secs_f64() * 1000.0;
            format!("{{\"r\":{r},\"c\":{c},\"ok\":{ok},\"name\":{},\"value\":{},\"offscreen\":{offscreen},\"ms\":{ms:.3}}}", json_str(&name), json_str(&value))
        };
        // CLOCK START: the visible block
        let t = Instant::now();
        let mut n_ok = 0;
        let mut first = Vec::new();
        for r in 0..rows.min(rc.max(0)) {
            for c in 0..cols.min(cc.max(0)) {
                let l = read(r, c);
                if l.contains("\"ok\":true") {
                    n_ok += 1;
                }
                if first.len() < 5 || (r == rows - 1 && c == cols - 1) {
                    first.push(l);
                }
            }
        }
        let block_ms = t.elapsed().as_secs_f64() * 1000.0;
        // CLOCK STOP
        println!("{{\"block\":[{rows},{cols}],\"ok\":{n_ok},\"ms\":{block_ms:.1},\"per_cell_ms\":{:.3}}}", block_ms / (rows * cols).max(1) as f64);
        for l in first {
            println!("{l}");
        }
        let mut far: Vec<(i32, i32)> = vec![(rc - 1, cc - 1)];
        if let Some(f) = arg("--far") {
            for p in f.split(';') {
                let v: Vec<i32> = p.split(',').map(|x| x.parse().unwrap()).collect();
                far.push((v[0], v[1]));
            }
        }
        for (r, c) in far {
            println!("{}", read(r, c));
        }
    }
}
