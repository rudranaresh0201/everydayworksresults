//! The output format, shared by every OS: the spec's flat node array
//! (replay-engine.md, "Serialization format") plus role_norm and per-snapshot
//! bookkeeping. Keep it identical across OSes so one analysis script reads all.

use serde::Serialize;

#[derive(Serialize, Clone, Debug)]
pub struct WindowInfo {
    pub process: String,
    pub title: String,
    pub pid: u32,
    pub toolkit: String,
    /// Whether the OS reported this window as the active (frontmost) one.
    pub active: bool,
    /// Windows only: the window's screen rectangle (left, top, right, bottom) in
    /// physical pixels, the corner every node's window-relative bounds start from,
    /// and its HWND, so the recorder can move the mouse and size the window.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub screen_rect: Option<[i32; 4]>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub hwnd: Option<u64>,
}

#[derive(Serialize, Clone, Copy, Debug)]
/// Relative to the window's top-left corner (see linux.rs for why).
pub struct Bounds {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

#[derive(Serialize, Debug)]
pub struct Node {
    pub idx: usize,
    pub parent_idx: Option<usize>,
    pub depth: usize,
    pub role: String,
    pub role_norm: &'static str,
    pub name: String,
    pub automation_id: Option<String>,
    pub value: Option<String>,
    pub states: Vec<String>,
    pub actions: Vec<String>,
    pub bounds: Option<Bounds>,
    pub child_count: i64,
    /// Children reported but not walked (a grid that "manages descendants").
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub children_skipped: bool,
    /// The OS's own handle for this element, as text, so two reads can be
    /// compared (Q6). Linux: AT-SPI bus name + object path. Windows: RuntimeId.
    pub handle: Option<String>,
    /// Property reads on this node that failed.
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub errors: Vec<String>,
}

#[derive(Serialize, Debug)]
pub struct Snapshot {
    pub snapshot_id: String,
    pub window: WindowInfo,
    pub node_count: usize,
    pub max_depth: usize,
    pub walk_ms: f64,
    /// Number of IPC calls the walk made (one property per call).
    pub calls: usize,
    pub failed_calls: usize,
    /// Set if a guard (node count or time limit) stopped the walk early.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub truncated: Option<String>,
    pub nodes: Vec<Node>,
}

/// One line of the .jsonl file: everything except the nodes.
#[derive(Serialize, Debug)]
pub struct SnapshotRecord {
    pub label: String,
    pub snapshot_no: usize,
    pub warmup: bool,
    pub window: WindowInfo,
    pub node_count: usize,
    pub max_depth: usize,
    pub walk_ms: f64,
    pub calls: usize,
    pub failed_calls: usize,
    pub nodes_with_skipped_children: Vec<(usize, String, i64)>,
    pub json_ms: f64,
    pub json_bytes: usize,
    pub gzip_bytes: usize,
    pub session: String,
    pub on_ac_power: Option<bool>,
    pub mode: String,
    pub truncated: Option<String>,
}

impl SnapshotRecord {
    pub fn new(label: &str, n: usize, s: &Snapshot, json_ms: f64, json_bytes: usize, gzip_bytes: usize, mode: &str) -> Self {
        SnapshotRecord {
            label: label.into(),
            snapshot_no: n,
            warmup: n == 0,
            window: s.window.clone(),
            node_count: s.node_count,
            max_depth: s.max_depth,
            walk_ms: s.walk_ms,
            calls: s.calls,
            failed_calls: s.failed_calls,
            nodes_with_skipped_children: s
                .nodes
                .iter()
                .filter(|n| n.children_skipped)
                .map(|n| (n.idx, n.role.clone(), n.child_count))
                .collect(),
            json_ms,
            json_bytes,
            gzip_bytes,
            session: if cfg!(windows) { "windows".into() } else { std::env::var("XDG_SESSION_TYPE").unwrap_or_default() },
            on_ac_power: on_ac_power(),
            mode: mode.into(),
            truncated: s.truncated.clone(),
        }
    }
}

#[cfg(windows)]
fn on_ac_power() -> Option<bool> {
    crate::windows::on_ac_power()
}

#[cfg(target_os = "linux")]
fn on_ac_power() -> Option<bool> {
    #[cfg(target_os = "linux")]
    {
        for entry in std::fs::read_dir("/sys/class/power_supply").ok()?.flatten() {
            if let Ok(t) = std::fs::read_to_string(entry.path().join("type")) {
                if t.trim() == "Mains" {
                    return std::fs::read_to_string(entry.path().join("online")).ok().map(|v| v.trim() == "1");
                }
            }
        }
    }
    None
}

/// Map each OS's raw role string to one common word. The raw string is kept
/// too; this is only so one analysis script can compare OSes.
#[cfg_attr(windows, allow(dead_code))] // Windows maps UIA control types itself (windows.rs)
pub fn role_norm(raw: &str) -> &'static str {
    match raw.to_ascii_lowercase().replace(['_', '-'], " ").as_str() {
        // Linux AT-SPI names                       // Windows UIA ControlType names
        "push button" | "button" | "push button menu" => "button",
        "toggle button" => "toggle_button",
        "check box" | "checkbox" => "check_box",
        "radio button" | "radiobutton" => "radio_button",
        "menu item" | "check menu item" | "radio menu item" | "menuitem" | "tearoff menu item" => "menu_item",
        "menu" => "menu",
        "menu bar" | "menubar" => "menu_bar",
        "text" | "entry" | "password text" | "edit" | "spin button" | "spinner" => "text_field",
        "document" | "document text" | "document frame" | "document web" => "document",
        "paragraph" => "paragraph",
        "label" | "static" | "caption" => "label",
        "image" | "icon" => "image",
        "separator" => "separator",
        "table" | "data grid" | "datagrid" | "tree table" => "table",
        "table cell" | "dataitem" | "data item" | "cell" => "table_cell",
        "table row" | "row" => "table_row",
        "column header" | "table column header" | "header item" | "headeritem" | "row header" | "table row header" => "header",
        "list" | "list box" => "list",
        "list item" | "listitem" => "list_item",
        "tree" => "tree",
        "tree item" | "treeitem" => "tree_item",
        "combo box" | "combobox" => "combo_box",
        "page tab" | "tabitem" | "tab item" => "tab",
        "page tab list" | "tab" => "tab_list",
        "frame" | "window" => "window",
        "dialog" | "alert" | "file chooser" => "dialog",
        "panel" | "filler" | "grouping" | "group" | "pane" | "section" | "split pane" | "layered pane" | "viewport" | "custom" => "group",
        "scroll pane" | "scroll bar" | "scrollbar" => "scroll",
        "slider" => "slider",
        "tool bar" | "toolbar" => "toolbar",
        "status bar" | "statusbar" => "status_bar",
        "link" | "hyperlink" => "link",
        "heading" | "title bar" | "titlebar" => "heading",
        "progress bar" | "progressbar" => "progress_bar",
        "tool tip" | "tooltip" => "tooltip",
        _ => "other",
    }
}
