//! fswatch — the measuring instrument for files-and-clipboard-side-effects (Linux).
//!
//!   fswatch files DIR...   every raw file event under DIR (recursive), one JSON line each
//!   fswatch clip           every CLIPBOARD / PRIMARY owner change (XFixes), one JSON line each
//!
//! CLOCK: every line carries "t", seconds on CLOCK_MONOTONIC read with clock_gettime the moment the
//! event reaches this program. The driver stamps its keypresses with Python's time.monotonic(),
//! which is the same clock, so "event t - keypress t" is the delay the brief asks for.
//!
//! Files: the `notify` crate's RecommendedWatcher, which on Linux is inotify (stated in findings).
//! Clipboard: XFixesSelectSelectionInput on CLIPBOARD and PRIMARY. On each change the owner window
//! is resolved to a PID two ways: (a) the spec's way, _NET_WM_PID on the owner window, then on its
//! WM_CLIENT_LEADER; (b) the X server's own record of which process opened the connection that
//! created the window (X-Resource extension, XResQueryClientIds with LocalClientPID).
use notify::{RecursiveMode, Watcher};
use std::io::Write;
use x11rb::connection::Connection;
use x11rb::protocol::res::{self, ClientIdMask, ClientIdSpec};
use x11rb::protocol::xfixes::{self, ConnectionExt as _, SelectionEventMask};
use x11rb::protocol::xproto::{AtomEnum, ConnectionExt as _, Window};
use x11rb::protocol::Event;

fn mono() -> f64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut ts) };
    ts.tv_sec as f64 + ts.tv_nsec as f64 / 1e9
}
fn esc(s: &str) -> String {
    s.replace('\\', "\\\\").replace('"', "\\\"")
}

fn files(dirs: &[String]) {
    let (tx, rx) = std::sync::mpsc::channel();
    // The closure runs on notify's own thread; the clock is read there, as soon as inotify hands the event over.
    let mut w = notify::recommended_watcher(move |res: notify::Result<notify::Event>| {
        let t = mono();
        let _ = tx.send((t, res));
    })
    .expect("watcher");
    for d in dirs {
        w.watch(std::path::Path::new(d), RecursiveMode::Recursive).expect("watch");
    }
    let mut out = std::io::stdout().lock();
    writeln!(out, "{{\"t\":{:.6},\"ready\":true}}", mono()).ok();
    out.flush().ok();
    for (t, res) in rx {
        match res {
            Ok(ev) => {
                let paths: Vec<String> = ev.paths.iter().map(|p| format!("\"{}\"", esc(&p.display().to_string()))).collect();
                writeln!(out, "{{\"t\":{:.6},\"kind\":\"{}\",\"paths\":[{}]}}", t, esc(&format!("{:?}", ev.kind)), paths.join(",")).ok();
            }
            Err(e) => {
                writeln!(out, "{{\"t\":{:.6},\"error\":\"{}\"}}", t, esc(&e.to_string())).ok();
            }
        }
        out.flush().ok();
    }
}

fn atom(c: &impl Connection, n: &str) -> u32 {
    c.intern_atom(false, n.as_bytes()).unwrap().reply().unwrap().atom
}
fn card32(c: &impl Connection, w: Window, prop: u32, ty: u32) -> Option<u32> {
    let r = c.get_property(false, w, prop, ty, 0, 1).ok()?.reply().ok()?;
    r.value32().and_then(|mut i| i.next())
}
fn wm_pid(c: &impl Connection, w: Window, net_wm_pid: u32, leader: u32) -> (Option<u32>, &'static str) {
    if let Some(p) = card32(c, w, net_wm_pid, AtomEnum::CARDINAL.into()) {
        return (Some(p), "owner window");
    }
    if let Some(l) = card32(c, w, leader, AtomEnum::WINDOW.into()) {
        if let Some(p) = card32(c, l, net_wm_pid, AtomEnum::CARDINAL.into()) {
            return (Some(p), "client leader");
        }
    }
    (None, "none")
}
fn xres_pid(c: &impl Connection, w: Window) -> Option<u32> {
    let spec = ClientIdSpec { client: w, mask: ClientIdMask::LOCAL_CLIENT_PID };
    let r = res::query_client_ids(c, &[spec]).ok()?.reply().ok()?;
    r.ids.iter().find(|id| id.spec.mask.contains(ClientIdMask::LOCAL_CLIENT_PID)).and_then(|id| id.value.first().copied())
}
fn comm(pid: Option<u32>) -> String {
    pid.and_then(|p| std::fs::read_to_string(format!("/proc/{p}/comm")).ok()).map(|s| s.trim().to_string()).unwrap_or_default()
}

fn clip() {
    let (c, screen) = x11rb::connect(None).expect("X display");
    let root = c.setup().roots[screen].root;
    xfixes::query_version(&c, 5, 0).unwrap().reply().unwrap();
    res::query_version(&c, 1, 2).unwrap().reply().unwrap();
    let clipboard = atom(&c, "CLIPBOARD");
    let primary: u32 = AtomEnum::PRIMARY.into();
    let net_wm_pid = atom(&c, "_NET_WM_PID");
    let leader = atom(&c, "WM_CLIENT_LEADER");
    let mask = SelectionEventMask::SET_SELECTION_OWNER | SelectionEventMask::SELECTION_WINDOW_DESTROY | SelectionEventMask::SELECTION_CLIENT_CLOSE;
    for sel in [clipboard, primary] {
        c.xfixes_select_selection_input(root, sel, mask).unwrap();
    }
    c.flush().unwrap();
    let mut out = std::io::stdout().lock();
    writeln!(out, "{{\"t\":{:.6},\"ready\":true}}", mono()).ok();
    out.flush().ok();
    loop {
        let ev = c.wait_for_event().expect("event");
        let t = mono(); // CLOCK: the moment the change notification is read
        if let Event::XfixesSelectionNotify(e) = ev {
            let sel = if e.selection == clipboard { "CLIPBOARD" } else if e.selection == primary { "PRIMARY" } else { "other" };
            let (p1, how) = if e.owner != 0 { wm_pid(&c, e.owner, net_wm_pid, leader) } else { (None, "no owner") };
            let p2 = if e.owner != 0 { xres_pid(&c, e.owner) } else { None };
            writeln!(
                out,
                "{{\"t\":{:.6},\"selection\":\"{}\",\"subtype\":\"{:?}\",\"owner\":{},\"net_wm_pid\":{},\"net_wm_pid_from\":\"{}\",\"net_wm_comm\":\"{}\",\"xres_pid\":{},\"xres_comm\":\"{}\"}}",
                t, sel, e.subtype, e.owner,
                p1.map(|p| p.to_string()).unwrap_or("null".into()), how, esc(&comm(p1)),
                p2.map(|p| p.to_string()).unwrap_or("null".into()), esc(&comm(p2))
            )
            .ok();
            out.flush().ok();
        }
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(|s| s.as_str()) {
        Some("files") => files(&a[2..]),
        Some("clip") => clip(),
        _ => eprintln!("usage: fswatch files DIR... | fswatch clip"),
    }
}
