//! Linux: AT-SPI over D-Bus, through the `atspi` crate (zbus).
//!
//! Every property read below is its own D-Bus round trip to the application:
//! proxies are built with property caching OFF, so nothing is served from a
//! local copy. That is the "one property at a time" walk of Q2.

use std::time::Instant;

use atspi::proxy::accessible::{AccessibleProxy, ObjectRefExt};
use atspi::proxy::action::ActionProxy;
use atspi::proxy::application::ApplicationProxy;
use atspi::proxy::component::ComponentProxy;
use atspi::proxy::text::TextProxy;
use atspi::proxy::value::ValueProxy;
use atspi::zbus::proxy::CacheProperties;
use atspi::{AccessibilityConnection, CoordType, Interface, ObjectRefOwned, State};
use tokio::runtime::Runtime;

use crate::model::{role_norm, Bounds, Node, Snapshot, WindowInfo};
use crate::Walker;

/// Apps that report an "active" window but are not what the user clicked.
const NOT_USER_APPS: &[&str] = &["gnome-shell", "mutter-x11-frames"];
/// Text values are stored up to this many characters (the whole text is still read).
const MAX_VALUE_CHARS: usize = 500;

pub struct LinuxWalker {
    rt: Runtime,
    conn: AccessibilityConnection,
    window: ObjectRefOwned,
}

impl LinuxWalker {
    pub fn new(app_filter: Option<&str>, title_filter: Option<&str>) -> Self {
        let rt = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
        let conn = rt.block_on(AccessibilityConnection::new()).expect("connect to the AT-SPI bus (is accessibility on?)");
        let window = rt.block_on(find_window(&conn, app_filter, title_filter)).unwrap_or_else(|| {
            eprintln!("no matching window found");
            std::process::exit(1)
        });
        LinuxWalker { rt, conn, window }
    }
}

impl Walker for LinuxWalker {
    fn window_info(&mut self) -> WindowInfo {
        self.rt.block_on(window_info(&self.conn, &self.window))
    }

    fn snapshot(&mut self) -> Snapshot {
        let window = self.window.clone();
        let info = self.window_info();
        self.rt.block_on(walk(self.conn.connection(), window, info))
    }
}

async fn find_window(conn: &AccessibilityConnection, app_filter: Option<&str>, title_filter: Option<&str>) -> Option<ObjectRefOwned> {
    let root = conn.root_accessible_on_registry().await.ok()?;
    let mut fallback = None;
    for app in root.get_children().await.ok()? {
        let Ok(app_proxy) = app.as_accessible_proxy(conn.connection()).await else { continue };
        let app_name = app_proxy.name().await.unwrap_or_default();
        match app_filter {
            Some(f) if !app_name.to_lowercase().contains(&f.to_lowercase()) => continue,
            None if NOT_USER_APPS.contains(&app_name.as_str()) => continue,
            _ => {}
        }
        for win in app_proxy.get_children().await.unwrap_or_default() {
            let Ok(w) = win.as_accessible_proxy(conn.connection()).await else { continue };
            // A first-start pop-up (LibreOffice's "Tip of the Day") is a window of the
            // same app; --title keeps the dumper on the window that was asked for.
            if let Some(t) = title_filter {
                if !w.name().await.unwrap_or_default().contains(t) {
                    continue;
                }
            }
            let Ok(states) = w.get_state().await else { continue };
            if states.contains(State::Active) {
                return Some(win);
            }
            if app_filter.is_some() && fallback.is_none() && states.contains(State::Showing) {
                fallback = Some(win.clone());
            }
        }
    }
    fallback
}

async fn window_info(conn: &AccessibilityConnection, window: &ObjectRefOwned) -> WindowInfo {
    let bus = window.name_as_str().unwrap_or_default().to_string();
    let (title, active) = match window.as_accessible_proxy(conn.connection()).await {
        Ok(p) => (
            p.name().await.unwrap_or_default(),
            p.get_state().await.is_ok_and(|s| s.contains(State::Active)),
        ),
        Err(_) => (String::new(), false),
    };
    let pid = match atspi::zbus::fdo::DBusProxy::new(conn.connection()).await {
        Ok(dbus) => dbus.get_connection_unix_process_id(bus.as_str().try_into().unwrap()).await.unwrap_or(0),
        Err(_) => 0,
    };
    // argv[0]'s file name; /proc/PID/comm would cut it at 15 characters.
    let process = std::fs::read(format!("/proc/{pid}/cmdline"))
        .ok()
        .and_then(|c| c.split(|b| *b == 0).next().map(|a| String::from_utf8_lossy(a).rsplit('/').next().unwrap_or("").to_string()))
        .unwrap_or_default();
    let toolkit = match ApplicationProxy::builder(conn.connection())
        .destination(bus.clone())
        .unwrap()
        .path("/org/a11y/atspi/accessible/root")
        .unwrap()
        .cache_properties(CacheProperties::No)
        .build()
        .await
    {
        Ok(app) => format!("{} {}", app.toolkit_name().await.unwrap_or_default(), app.version().await.unwrap_or_default()),
        Err(_) => String::new(),
    };
    WindowInfo { process, title, pid, toolkit, active, screen_rect: None, hwnd: None }
}

/// Builds a proxy for another interface on the same object, cache off.
macro_rules! iface {
    ($proxy:ty, $conn:expr, $obj:expr) => {
        <$proxy>::builder($conn)
            .destination($obj.name_as_str().unwrap_or_default().to_string())
            .and_then(|b| b.path($obj.path_as_str().to_string()))
            .map(|b| b.cache_properties(CacheProperties::No))
    };
}

struct Counter {
    calls: usize,
    failed: usize,
}

impl Counter {
    /// Count one IPC call; on failure, note which property failed.
    fn note<T>(&mut self, what: &str, r: atspi::zbus::Result<T>, errors: &mut Vec<String>) -> Option<T> {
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

pub async fn walk(conn: &atspi::zbus::Connection, window: ObjectRefOwned, info: WindowInfo) -> Snapshot {
    let mut nodes: Vec<Node> = Vec::new();
    let mut c = Counter { calls: 0, failed: 0 };
    // Depth-first with an explicit stack: (object, parent index, depth).
    let mut stack: Vec<(ObjectRefOwned, Option<usize>, usize)> = vec![(window, None, 0)];

    // CLOCK START: walk (just before reading the root)
    let t = Instant::now();
    while let Some((obj, parent_idx, depth)) = stack.pop() {
        let idx = nodes.len();
        let mut errors = Vec::new();
        let Ok(acc): Result<AccessibleProxy, _> = obj.as_accessible_proxy(conn).await else {
            c.failed += 1;
            continue;
        };

        let role = c.note("role", acc.get_role().await, &mut errors);
        let Some(role) = role else {
            // The node vanished (or never answered): record it, do not descend.
            nodes.push(empty_node(idx, parent_idx, depth, errors));
            continue;
        };
        let name = c.note("name", acc.name().await, &mut errors).unwrap_or_default();
        let states = c.note("states", acc.get_state().await, &mut errors);
        let ifaces = c.note("interfaces", acc.get_interfaces().await, &mut errors);
        let automation_id = c.note("accessible_id", acc.accessible_id().await, &mut errors).filter(|s| !s.is_empty());

        let has = |i: Interface| ifaces.is_some_and(|set| set.contains(i));
        let mut actions = Vec::new();
        if has(Interface::Action) {
            if let Ok(p) = iface!(ActionProxy, conn, obj) {
                if let Ok(p) = p.build().await {
                    // GetActions returns each action's localised name (English here: "Click").
                    actions = c.note("actions", p.get_actions().await, &mut errors).unwrap_or_default().into_iter().map(|a| a.name).collect();
                }
            }
        }
        let mut bounds = None;
        if has(Interface::Component) {
            if let Ok(p) = iface!(ComponentProxy, conn, obj) {
                if let Ok(p) = p.build().await {
                    // Window-relative: GTK4 answers 0,0 for every element in screen
                    // coordinates (X11 and Wayland alike), but correct positions
                    // relative to the window. LibreOffice answers both ways.
                    bounds = c.note("bounds", p.get_extents(CoordType::Window).await, &mut errors).map(|(x, y, w, h)| Bounds { x, y, w, h });
                }
            }
        }
        let mut value = None;
        if has(Interface::Value) {
            if let Ok(p) = iface!(ValueProxy, conn, obj) {
                if let Ok(p) = p.build().await {
                    value = c.note("value", p.current_value().await, &mut errors).map(|v| v.to_string());
                }
            }
        } else if has(Interface::Text) {
            if let Ok(p) = iface!(TextProxy, conn, obj) {
                if let Ok(p) = p.build().await {
                    value = c.note("text", p.get_text(0, -1).await, &mut errors).map(|s| s.chars().take(MAX_VALUE_CHARS).collect());
                }
            }
        }

        // A grid that "manages descendants" (LibreOffice's sheet) reports up to
        // 2^31-1 children: read only the count, and do not descend.
        let manages = states.is_some_and(|s| s.contains(State::ManagesDescendants));
        let (child_count, children) = if manages {
            (c.note("child_count", acc.child_count().await, &mut errors).unwrap_or(-1) as i64, Vec::new())
        } else {
            let kids = c.note("children", acc.get_children().await, &mut errors).unwrap_or_default();
            (kids.len() as i64, kids)
        };

        nodes.push(Node {
            idx,
            parent_idx,
            depth,
            role_norm: role_norm(role.name()),
            role: role.name().to_string(),
            name,
            automation_id,
            value,
            states: states.map(|s| s.iter().map(|st| format!("{st:?}").to_lowercase()).collect()).unwrap_or_default(),
            actions,
            bounds,
            child_count,
            children_skipped: manages,
            handle: Some(format!("{}{}", obj.name_as_str().unwrap_or_default(), obj.path_as_str())),
            errors,
        });
        // Push in reverse so the first child is walked first.
        for child in children.into_iter().rev() {
            stack.push((child, Some(idx), depth + 1));
        }
    }
    let walk_ms = t.elapsed().as_secs_f64() * 1000.0;
    // CLOCK STOP: walk (just after the last node)

    Snapshot {
        snapshot_id: String::new(),
        window: info,
        node_count: nodes.len(),
        max_depth: nodes.iter().map(|n| n.depth).max().unwrap_or(0),
        walk_ms,
        calls: c.calls,
        failed_calls: c.failed,
        truncated: None,
        nodes,
    }
}

fn empty_node(idx: usize, parent_idx: Option<usize>, depth: usize, errors: Vec<String>) -> Node {
    Node {
        idx,
        parent_idx,
        depth,
        role: String::new(),
        role_norm: "other",
        name: String::new(),
        automation_id: None,
        value: None,
        states: Vec::new(),
        actions: Vec::new(),
        bounds: None,
        child_count: 0,
        children_skipped: false,
        handle: None,
        errors,
    }
}
