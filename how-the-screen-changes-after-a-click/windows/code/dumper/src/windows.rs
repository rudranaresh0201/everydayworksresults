//! Windows: UI Automation (UIA) through COM, `windows` crate.
//!
//! Three ways to read the same tree (--mode):
//!   plain      one property per call, children by TreeWalker (Task 3; the Q2 walk)
//!   cache      a cache request per node: one call returns that node's children
//!              with every property already filled in (Task 5, level by level)
//!   cachetree  one cache request for the whole subtree in a single call (Task 5,
//!              the spec's "fetch the tree with BuildUpdatedCache"); not safe on
//!              huge grids, so the runner skips it for the sheet
//! and two views (--view): control (the default UIA clients and Accessibility
//! Insights use) or raw (everything).

use std::time::{Duration, Instant};

use windows::Win32::Foundation::{CloseHandle, HWND, LPARAM, RECT};
use windows::Win32::System::Com::{CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED, CoCreateInstance, CoInitializeEx};
use windows::Win32::System::Ole::{SafeArrayDestroy, SafeArrayGetElement, SafeArrayGetLBound, SafeArrayGetUBound};
use windows::Win32::System::Power::{GetSystemPowerStatus, SYSTEM_POWER_STATUS};
use windows::Win32::System::Threading::{OpenProcess, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION, QueryFullProcessImageNameW};
use windows::Win32::System::Variant::{VARIANT, VT_ARRAY, VT_BOOL, VT_BSTR, VT_I4, VariantClear};
use windows::Win32::UI::Accessibility::*;
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};
use windows::Win32::UI::WindowsAndMessaging::{EnumWindows, GetForegroundWindow, GetWindowTextW, GetWindowThreadProcessId, IsWindowVisible};
use windows::core::{BOOL, PWSTR};

use crate::Walker;
use crate::model::{Bounds, Node, Snapshot, WindowInfo};

/// Guards so a pathological tree can never hang the run.
const MAX_CHILDREN_PER_NODE: usize = 20_000;
const MAX_NODES: usize = 200_000;
const MAX_WALK: Duration = Duration::from_secs(300);
/// A grid with more cells than this is not expanded (LibreOffice reports ~2^31 on Linux).
/// 10,000 by default; `--grid-limit N` raises it (the >10,000-node runs for PR 4).
pub static MAX_GRID_CELLS: std::sync::atomic::AtomicI64 = std::sync::atomic::AtomicI64::new(10_000);
fn grid_limit() -> i64 {
    MAX_GRID_CELLS.load(std::sync::atomic::Ordering::Relaxed)
}

const PROPS: &[UIA_PROPERTY_ID] = &[
    UIA_ControlTypePropertyId,
    UIA_NamePropertyId,
    UIA_AutomationIdPropertyId,
    UIA_BoundingRectanglePropertyId,
    UIA_IsEnabledPropertyId,
    UIA_IsOffscreenPropertyId,
    UIA_HasKeyboardFocusPropertyId,
    UIA_IsInvokePatternAvailablePropertyId,
    UIA_IsTogglePatternAvailablePropertyId,
    UIA_IsExpandCollapsePatternAvailablePropertyId,
    UIA_IsSelectionItemPatternAvailablePropertyId,
    UIA_IsValuePatternAvailablePropertyId,
    UIA_ValueValuePropertyId,
    UIA_ValueIsReadOnlyPropertyId,
    UIA_GridRowCountPropertyId,
    UIA_GridColumnCountPropertyId,
    UIA_RuntimeIdPropertyId,
];

#[derive(Clone, Copy, PartialEq)]
pub enum Mode {
    Plain,
    Cache,
    CacheTree,
}

pub struct WindowsWalker {
    uia: IUIAutomation,
    hwnd: HWND,
    root: IUIAutomationElement,
    mode: Mode,
    raw_view: bool,
}

impl WindowsWalker {
    pub fn new(app: Option<&str>, title: Option<&str>, mode: Mode, raw_view: bool) -> Self {
        unsafe {
            // Physical pixels everywhere (150% scaling): the recorder's mouse position is
            // read DPI-aware too, so both sides use the same units.
            let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
            CoInitializeEx(None, COINIT_MULTITHREADED).ok().expect("CoInitializeEx");
            let uia: IUIAutomation = CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER).expect("create CUIAutomation");
            let hwnd = find_window(app, title).unwrap_or_else(|| {
                eprintln!("no matching window found");
                std::process::exit(1)
            });
            let root = uia.ElementFromHandle(hwnd).expect("ElementFromHandle");
            WindowsWalker { uia, hwnd, root, mode, raw_view }
        }
    }
}

impl Walker for WindowsWalker {
    fn window_info(&mut self) -> WindowInfo {
        unsafe {
            let mut pid = 0u32;
            GetWindowThreadProcessId(self.hwnd, Some(&mut pid));
            WindowInfo {
                process: process_name(pid),
                title: window_title(self.hwnd),
                pid,
                toolkit: self.root.CurrentFrameworkId().map(|s| s.to_string()).unwrap_or_default(),
                active: GetForegroundWindow() == self.hwnd,
                screen_rect: self.root.CurrentBoundingRectangle().ok().map(|r| [r.left, r.top, r.right, r.bottom]),
                hwnd: Some(self.hwnd.0 as usize as u64),
            }
        }
    }

    fn snapshot(&mut self) -> Snapshot {
        let info = self.window_info();
        unsafe {
            match self.mode {
                Mode::Plain => walk_plain(&self.uia, &self.root, info, self.raw_view),
                Mode::Cache | Mode::CacheTree => walk_cached(&self.uia, &self.root, info, self.raw_view, self.mode),
            }
        }
    }
}

// --- finding the window -------------------------------------------------------

unsafe extern "system" fn collect(hwnd: HWND, lparam: LPARAM) -> BOOL {
    unsafe {
        let list = &mut *(lparam.0 as *mut Vec<HWND>);
        if IsWindowVisible(hwnd).as_bool() {
            list.push(hwnd);
        }
    }
    BOOL(1)
}

/// The foreground window, or with --app/--title the visible top-level window
/// whose process name / title contains the text (the foreground one first).
pub(crate) fn find_window(app: Option<&str>, title: Option<&str>) -> Option<HWND> {
    unsafe {
        let fg = GetForegroundWindow();
        if app.is_none() && title.is_none() {
            return (!fg.is_invalid()).then_some(fg);
        }
        let mut all: Vec<HWND> = Vec::new();
        EnumWindows(Some(collect), LPARAM(&mut all as *mut _ as isize)).ok()?;
        all.sort_by_key(|h| *h != fg); // foreground first
        all.into_iter().find(|&h| {
            let mut pid = 0u32;
            GetWindowThreadProcessId(h, Some(&mut pid));
            let t = window_title(h);
            !t.is_empty()
                && title.is_none_or(|want| t.contains(want))
                && app.is_none_or(|want| process_name(pid).to_lowercase().contains(&want.to_lowercase()))
        })
    }
}

pub(crate) fn window_title(hwnd: HWND) -> String {
    let mut buf = [0u16; 512];
    let n = unsafe { GetWindowTextW(hwnd, &mut buf) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

pub(crate) fn process_name(pid: u32) -> String {
    unsafe {
        let Ok(h) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) else { return String::new() };
        let mut buf = [0u16; 1024];
        let mut len = buf.len() as u32;
        let ok = QueryFullProcessImageNameW(h, PROCESS_NAME_WIN32, PWSTR(buf.as_mut_ptr()), &mut len).is_ok();
        let _ = CloseHandle(h);
        if !ok {
            return String::new();
        }
        let path = String::from_utf16_lossy(&buf[..len as usize]);
        path.rsplit('\\').next().unwrap_or("").to_string()
    }
}

pub fn on_ac_power() -> Option<bool> {
    let mut s = SYSTEM_POWER_STATUS::default();
    unsafe { GetSystemPowerStatus(&mut s).ok()? };
    match s.ACLineStatus {
        0 => Some(false),
        1 => Some(true),
        _ => None,
    }
}

// --- reading VARIANTs -------------------------------------------------------

fn var_bool(mut v: VARIANT) -> Option<bool> {
    unsafe {
        let inner = &v.Anonymous.Anonymous;
        let r = (inner.vt == VT_BOOL).then(|| inner.Anonymous.boolVal.0 != 0);
        let _ = VariantClear(&mut v);
        r
    }
}

fn var_str(mut v: VARIANT) -> Option<String> {
    unsafe {
        let inner = &v.Anonymous.Anonymous;
        let r = (inner.vt == VT_BSTR).then(|| inner.Anonymous.bstrVal.to_string());
        let _ = VariantClear(&mut v);
        r
    }
}

/// A cached RuntimeId: VT_ARRAY | VT_I4, written like runtime_id() below.
fn var_runtime_id(mut v: VARIANT) -> Option<String> {
    unsafe {
        let inner = &v.Anonymous.Anonymous;
        let r = if inner.vt.0 == (VT_ARRAY.0 | VT_I4.0) && !inner.Anonymous.parray.is_null() {
            let sa = inner.Anonymous.parray;
            match (SafeArrayGetLBound(sa, 1), SafeArrayGetUBound(sa, 1)) {
                (Ok(lo), Ok(hi)) => {
                    let mut parts = Vec::new();
                    for i in lo..=hi {
                        let mut x: i32 = 0;
                        if SafeArrayGetElement(sa, &i, &mut x as *mut i32 as *mut core::ffi::c_void).is_ok() {
                            parts.push(format!("{x:x}"));
                        }
                    }
                    Some(parts.join("."))
                }
                _ => None,
            }
        } else {
            None
        };
        let _ = VariantClear(&mut v);
        r
    }
}

fn var_i32(mut v: VARIANT) -> Option<i32> {
    unsafe {
        let inner = &v.Anonymous.Anonymous;
        let r = (inner.vt == VT_I4).then(|| inner.Anonymous.lVal);
        let _ = VariantClear(&mut v);
        r
    }
}

// --- one node's properties ----------------------------------------------------

#[derive(Default)]
struct Props {
    control_type: i32,
    name: String,
    automation_id: Option<String>,
    rect: Option<RECT>,
    enabled: bool,
    offscreen: bool,
    focused: bool,
    invoke: bool,
    toggle: bool,
    expand: bool,
    select: bool,
    value_pattern: bool,
    value: Option<String>,
    value_read_only: bool,
    grid_cells: Option<i64>,
}

struct Counter {
    calls: usize,
    failed: usize,
}

impl Counter {
    fn note<T>(&mut self, what: &str, r: windows::core::Result<T>, errors: &mut Vec<String>) -> Option<T> {
        self.calls += 1;
        match r {
            Ok(v) => Some(v),
            Err(_) => {
                self.failed += 1;
                errors.push(what.to_string());
                None
            }
        }
    }
}

fn is_grid(control_type: i32) -> bool {
    control_type == UIA_DataGridControlTypeId.0 || control_type == UIA_TableControlTypeId.0 || control_type == UIA_ListControlTypeId.0
}

/// Plain mode: every property is its own cross-process call.
unsafe fn read_current(el: &IUIAutomationElement, c: &mut Counter, errors: &mut Vec<String>) -> Props {
    unsafe {
        let mut p = Props::default();
        let flag = |c: &mut Counter, errors: &mut Vec<String>, id: UIA_PROPERTY_ID, what: &str| {
            c.note(what, el.GetCurrentPropertyValue(id), errors).and_then(var_bool).unwrap_or(false)
        };
        p.control_type = c.note("control_type", el.CurrentControlType(), errors).map(|t| t.0).unwrap_or(0);
        p.name = c.note("name", el.CurrentName(), errors).map(|s| s.to_string()).unwrap_or_default();
        p.automation_id = c.note("automation_id", el.CurrentAutomationId(), errors).map(|s| s.to_string()).filter(|s| !s.is_empty());
        p.rect = c.note("bounds", el.CurrentBoundingRectangle(), errors);
        p.enabled = c.note("enabled", el.CurrentIsEnabled(), errors).is_some_and(|b| b.as_bool());
        p.offscreen = c.note("offscreen", el.CurrentIsOffscreen(), errors).is_some_and(|b| b.as_bool());
        p.focused = c.note("focused", el.CurrentHasKeyboardFocus(), errors).is_some_and(|b| b.as_bool());
        p.invoke = flag(c, errors, UIA_IsInvokePatternAvailablePropertyId, "invoke?");
        p.toggle = flag(c, errors, UIA_IsTogglePatternAvailablePropertyId, "toggle?");
        p.expand = flag(c, errors, UIA_IsExpandCollapsePatternAvailablePropertyId, "expand?");
        p.select = flag(c, errors, UIA_IsSelectionItemPatternAvailablePropertyId, "select?");
        p.value_pattern = flag(c, errors, UIA_IsValuePatternAvailablePropertyId, "value?");
        if p.value_pattern {
            p.value = c.note("value", el.GetCurrentPropertyValue(UIA_ValueValuePropertyId), errors).and_then(var_str);
            p.value_read_only = flag(c, errors, UIA_ValueIsReadOnlyPropertyId, "value read-only?");
        }
        if is_grid(p.control_type) {
            let rows = c.note("grid rows", el.GetCurrentPropertyValue(UIA_GridRowCountPropertyId), errors).and_then(var_i32);
            let cols = c.note("grid cols", el.GetCurrentPropertyValue(UIA_GridColumnCountPropertyId), errors).and_then(var_i32);
            if let (Some(r), Some(k)) = (rows, cols) {
                p.grid_cells = Some(r as i64 * k as i64);
            }
        }
        p
    }
}

/// Cache modes: the properties were fetched in bulk; these reads are local (no IPC).
unsafe fn read_cached(el: &IUIAutomationElement, errors: &mut Vec<String>) -> Props {
    unsafe {
        let flag = |id: UIA_PROPERTY_ID| el.GetCachedPropertyValue(id).ok().and_then(var_bool).unwrap_or(false);
        let mut p = Props {
            control_type: el.CachedControlType().map(|t| t.0).unwrap_or_else(|_| {
                errors.push("control_type".into());
                0
            }),
            name: el.CachedName().map(|s| s.to_string()).unwrap_or_default(),
            automation_id: el.CachedAutomationId().ok().map(|s| s.to_string()).filter(|s| !s.is_empty()),
            rect: el.CachedBoundingRectangle().ok(),
            enabled: el.CachedIsEnabled().is_ok_and(|b| b.as_bool()),
            offscreen: el.CachedIsOffscreen().is_ok_and(|b| b.as_bool()),
            focused: el.CachedHasKeyboardFocus().is_ok_and(|b| b.as_bool()),
            invoke: flag(UIA_IsInvokePatternAvailablePropertyId),
            toggle: flag(UIA_IsTogglePatternAvailablePropertyId),
            expand: flag(UIA_IsExpandCollapsePatternAvailablePropertyId),
            select: flag(UIA_IsSelectionItemPatternAvailablePropertyId),
            value_pattern: flag(UIA_IsValuePatternAvailablePropertyId),
            ..Default::default()
        };
        if p.value_pattern {
            p.value = el.GetCachedPropertyValue(UIA_ValueValuePropertyId).ok().and_then(var_str);
            p.value_read_only = flag(UIA_ValueIsReadOnlyPropertyId);
        }
        if is_grid(p.control_type) {
            let rows = el.GetCachedPropertyValue(UIA_GridRowCountPropertyId).ok().and_then(var_i32);
            let cols = el.GetCachedPropertyValue(UIA_GridColumnCountPropertyId).ok().and_then(var_i32);
            if let (Some(r), Some(k)) = (rows, cols) {
                p.grid_cells = Some(r as i64 * k as i64);
            }
        }
        p
    }
}

fn make_node(p: Props, idx: usize, parent_idx: Option<usize>, depth: usize, win: RECT, errors: Vec<String>, handle: Option<String>) -> Node {
    let role = control_type_name(p.control_type);
    let mut actions = Vec::new();
    for (has, name) in [(p.invoke, "invoke"), (p.toggle, "toggle"), (p.expand, "expand_collapse"), (p.select, "select")] {
        if has {
            actions.push(name.to_string());
        }
    }
    if p.value_pattern && !p.value_read_only {
        actions.push("set_value".into());
    }
    let mut states = Vec::new();
    for (has, name) in [(p.enabled, "enabled"), (p.offscreen, "offscreen"), (p.focused, "focused")] {
        if has {
            states.push(name.to_string());
        }
    }
    Node {
        idx,
        parent_idx,
        depth,
        role_norm: role_norm_uia(p.control_type),
        role: role.to_string(),
        name: p.name,
        automation_id: p.automation_id,
        value: p.value.map(|v| v.chars().take(500).collect()),
        states,
        actions,
        // Window-relative, like Linux: subtract the window's own top-left corner.
        bounds: p.rect.map(|r| Bounds { x: r.left - win.left, y: r.top - win.top, w: r.right - r.left, h: r.bottom - r.top }),
        child_count: 0,
        children_skipped: false,
        handle,
        errors,
    }
}

// --- the walks ----------------------------------------------------------------

pub(crate) unsafe fn walk_plain(uia: &IUIAutomation, root: &IUIAutomationElement, info: WindowInfo, raw_view: bool) -> Snapshot {
    unsafe {
        let walker = if raw_view { uia.RawViewWalker() } else { uia.ControlViewWalker() }.expect("tree walker");
        let mut c = Counter { calls: 0, failed: 0 };
        let mut nodes: Vec<Node> = Vec::new();
        let mut truncated = None;
        let win = root.CurrentBoundingRectangle().unwrap_or_default(); // outside the clock: window origin only

        // (element, parent idx, depth)
        let mut stack: Vec<(IUIAutomationElement, Option<usize>, usize)> = vec![(root.clone(), None, 0)];

        // CLOCK START: walk (just before reading the root)
        let t = Instant::now();
        while let Some((el, parent_idx, depth)) = stack.pop() {
            if nodes.len() >= MAX_NODES || t.elapsed() > MAX_WALK {
                truncated = Some(format!("stopped at {} nodes / {:.0} s", nodes.len(), t.elapsed().as_secs_f64()));
                break;
            }
            let idx = nodes.len();
            let mut errors = Vec::new();
            let p = read_current(&el, &mut c, &mut errors);
            let huge = p.grid_cells.filter(|&n| n > grid_limit());
            let handle = runtime_id(&el);
            let mut node = make_node(p, idx, parent_idx, depth, win, errors, handle);

            let mut kids = Vec::new();
            if let Some(cells) = huge {
                node.children_skipped = true;
                node.child_count = cells;
            } else {
                // Children one call at a time: first child, then each next sibling.
                let mut next = walker.GetFirstChildElement(&el);
                c.calls += 1;
                loop {
                    match next {
                        Ok(child) => {
                            if kids.len() >= MAX_CHILDREN_PER_NODE {
                                node.children_skipped = true;
                                break;
                            }
                            next = walker.GetNextSiblingElement(&child);
                            c.calls += 1;
                            kids.push(child);
                        }
                        // A null result comes back as an error with code S_OK: no more children.
                        Err(e) => {
                            if e.code().is_err() {
                                c.failed += 1;
                                node.errors.push("children".into());
                            }
                            break;
                        }
                    }
                }
                node.child_count = kids.len() as i64;
            }
            nodes.push(node);
            for k in kids.into_iter().rev() {
                stack.push((k, Some(idx), depth + 1));
            }
        }
        let walk_ms = t.elapsed().as_secs_f64() * 1000.0;
        // CLOCK STOP: walk (just after the last node)

        finish(info, nodes, walk_ms, c, truncated)
    }
}

unsafe fn cache_request(uia: &IUIAutomation, scope: TreeScope, raw_view: bool) -> IUIAutomationCacheRequest {
    unsafe {
        let req = uia.CreateCacheRequest().expect("CreateCacheRequest");
        for &id in PROPS {
            req.AddProperty(id).expect("AddProperty");
        }
        req.SetTreeScope(scope).expect("SetTreeScope");
        if raw_view {
            req.SetTreeFilter(&uia.RawViewCondition().unwrap()).expect("SetTreeFilter");
        } // otherwise the default filter, which is the control view
        req
    }
}

pub(crate) unsafe fn walk_cached(uia: &IUIAutomation, root: &IUIAutomationElement, info: WindowInfo, raw_view: bool, mode: Mode) -> Snapshot {
    unsafe {
        let mut c = Counter { calls: 0, failed: 0 };
        let mut nodes: Vec<Node> = Vec::new();
        let mut truncated = None;
        let win = root.CurrentBoundingRectangle().unwrap_or_default();
        // Built before the clock: preparing the request is local, not IPC.
        let whole = TreeScope(TreeScope_Element.0 | TreeScope_Children.0);
        let first = cache_request(uia, if mode == Mode::CacheTree { TreeScope_Subtree } else { whole }, raw_view);
        let kids_only = cache_request(uia, TreeScope_Children, raw_view);

        // CLOCK START: walk (just before the first request)
        let t = Instant::now();
        let mut errs = Vec::new();
        let Some(root_c) = c.note("BuildUpdatedCache(root)", root.BuildUpdatedCache(&first), &mut errs) else {
            return finish(info, nodes, t.elapsed().as_secs_f64() * 1000.0, c, Some("root cache request failed".into()));
        };
        // (element whose children are cached, its own cached props source, parent idx, depth)
        let mut stack: Vec<(IUIAutomationElement, Option<usize>, usize)> = vec![(root_c, None, 0)];
        while let Some((el, parent_idx, depth)) = stack.pop() {
            if nodes.len() >= MAX_NODES || t.elapsed() > MAX_WALK {
                truncated = Some(format!("stopped at {} nodes / {:.0} s", nodes.len(), t.elapsed().as_secs_f64()));
                break;
            }
            let idx = nodes.len();
            let mut errors = Vec::new();
            let p = read_cached(&el, &mut errors);
            let huge = p.grid_cells.filter(|&n| n > grid_limit());
            let handle = el.GetCachedPropertyValue(UIA_RuntimeIdPropertyId).ok().and_then(var_runtime_id);
            let mut node = make_node(p, idx, parent_idx, depth, win, errors, handle);

            let mut kids = Vec::new();
            if let Some(cells) = huge {
                node.children_skipped = true;
                node.child_count = cells;
            } else {
                // The root and (in cachetree mode) everything already has its children cached.
                // In cache mode, every other node costs one request: "give me your children, filled in".
                let holder = if mode == Mode::Cache && parent_idx.is_some() {
                    c.note("BuildUpdatedCache(children)", el.BuildUpdatedCache(&kids_only), &mut node.errors)
                } else {
                    Some(el.clone())
                };
                if let Some(h) = holder {
                    if let Ok(arr) = h.GetCachedChildren() {
                        let n = arr.Length().unwrap_or(0).max(0) as usize;
                        for i in 0..n.min(MAX_CHILDREN_PER_NODE) {
                            if let Ok(k) = arr.GetElement(i as i32) {
                                kids.push(k);
                            }
                        }
                        node.children_skipped = n > MAX_CHILDREN_PER_NODE;
                    } // Err here means "no children cached": a leaf
                }
                node.child_count = kids.len() as i64;
            }
            nodes.push(node);
            for k in kids.into_iter().rev() {
                stack.push((k, Some(idx), depth + 1));
            }
        }
        let walk_ms = t.elapsed().as_secs_f64() * 1000.0;
        // CLOCK STOP: walk (just after the last node)

        finish(info, nodes, walk_ms, c, truncated)
    }
}

fn finish(window: WindowInfo, nodes: Vec<Node>, walk_ms: f64, c: Counter, truncated: Option<String>) -> Snapshot {
    Snapshot {
        snapshot_id: String::new(),
        window,
        node_count: nodes.len(),
        max_depth: nodes.iter().map(|n| n.depth).max().unwrap_or(0),
        walk_ms,
        calls: c.calls,
        failed_calls: c.failed,
        truncated,
        nodes,
    }
}

// --- role names -------------------------------------------------------------------

fn control_type_name(id: i32) -> &'static str {
    const NAMES: [&str; 41] = [
        "Button", "Calendar", "CheckBox", "ComboBox", "Edit", "Hyperlink", "Image", "ListItem", "List", "Menu", "MenuBar",
        "MenuItem", "ProgressBar", "RadioButton", "ScrollBar", "Slider", "Spinner", "StatusBar", "Tab", "TabItem", "Text",
        "ToolBar", "ToolTip", "Tree", "TreeItem", "Custom", "Group", "Thumb", "DataGrid", "DataItem", "Document",
        "SplitButton", "Window", "Pane", "Header", "HeaderItem", "Table", "TitleBar", "Separator", "SemanticZoom", "AppBar",
    ];
    usize::try_from(id - 50000).ok().and_then(|i| NAMES.get(i)).copied().unwrap_or("Unknown")
}

/// UIA's own vocabulary differs from AT-SPI's ("Text" is a static label here,
/// an editable field there), so Windows has its own mapping to the common words.
fn role_norm_uia(id: i32) -> &'static str {
    match control_type_name(id) {
        "Button" | "SplitButton" => "button",
        "CheckBox" => "check_box",
        "RadioButton" => "radio_button",
        "MenuItem" => "menu_item",
        "Menu" => "menu",
        "MenuBar" => "menu_bar",
        "Edit" | "Spinner" => "text_field",
        "Document" => "document",
        "Text" => "label",
        "Image" => "image",
        "Separator" => "separator",
        "DataGrid" | "Table" => "table",
        "DataItem" => "table_cell",
        "Header" => "header",
        "HeaderItem" => "header",
        "List" => "list",
        "ListItem" => "list_item",
        "Tree" => "tree",
        "TreeItem" => "tree_item",
        "ComboBox" => "combo_box",
        "TabItem" => "tab",
        "Tab" => "tab_list",
        "Window" => "window",
        "Pane" | "Group" | "Custom" | "SemanticZoom" | "AppBar" => "group",
        "ScrollBar" | "Thumb" => "scroll",
        "Slider" => "slider",
        "ToolBar" => "toolbar",
        "StatusBar" => "status_bar",
        "Hyperlink" => "link",
        "TitleBar" => "heading",
        "ProgressBar" => "progress_bar",
        "ToolTip" => "tooltip",
        _ => "other",
    }
}

/// The element's UIA RuntimeId as text (Q6): UIA's own identity for an element,
/// the thing IUIAutomation::CompareElements compares.
unsafe fn runtime_id(el: &IUIAutomationElement) -> Option<String> {
    unsafe {
        let sa = el.GetRuntimeId().ok()?;
        if sa.is_null() {
            return None;
        }
        let (lo, hi) = (SafeArrayGetLBound(sa, 1).ok()?, SafeArrayGetUBound(sa, 1).ok()?);
        let mut parts = Vec::new();
        for i in lo..=hi {
            let mut v: i32 = 0;
            if SafeArrayGetElement(sa, &i, &mut v as *mut i32 as *mut core::ffi::c_void).is_ok() {
                parts.push(format!("{v:x}"));
            }
        }
        let _ = SafeArrayDestroy(sa);
        Some(parts.join("."))
    }
}
