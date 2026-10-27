//! how-the-screen-changes-after-a-click: three extra modes of the dumper (Linux).
//!
//!   dumper events    --app NAME --secs S                    task 2: event logger
//!   dumper poll      --app NAME --every-ms 50 --secs 5 --out F.jsonl.gz   task 3: ground truth
//!   dumper diffbench --a A.jsonl.gz --b B.jsonl.gz --runs 100            task 6: diff speed
//!
//! Every timestamp printed is CLOCK_MONOTONIC in milliseconds (`mono_ms`), the
//! same clock Python's time.monotonic() reads, so the driver (which does the
//! click), the logger and the poller can be laid on one time line.
//!
//! Scope: `poll` walks the WHOLE application (every top-level window it owns),
//! not only the active window, so a dialog that opens in its own window is
//! seen. The spec's snapshot scope is the active window; see findings.

use std::collections::HashMap;
use std::io::{BufRead, Write};
use std::time::{Duration, Instant};

use atspi::events::{DocumentEvents, FocusEvents, ObjectEvents, WindowEvents};
use atspi::proxy::accessible::ObjectRefExt;
use atspi::zbus::MessageStream;
use atspi::{AccessibilityConnection, ObjectRefOwned};
use futures_lite::StreamExt;

use crate::model::{Node, Snapshot, WindowInfo};

/// CLOCK_MONOTONIC in ms (Rust's Instant uses the same clock but hides its value).
pub fn mono_ms() -> f64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut ts) };
    ts.tv_sec as f64 * 1000.0 + ts.tv_nsec as f64 / 1e6
}

fn arg(name: &str) -> Option<String> {
    let a: Vec<String> = std::env::args().collect();
    a.iter().position(|x| x == name).and_then(|i| a.get(i + 1).cloned())
}

/// The application(s) on the registry whose name contains `filter`.
async fn apps(conn: &AccessibilityConnection, filter: &str) -> Vec<ObjectRefOwned> {
    let root = conn.root_accessible_on_registry().await.expect("registry root");
    let mut out = Vec::new();
    for app in root.get_children().await.unwrap_or_default() {
        if let Ok(p) = app.as_accessible_proxy(conn.connection()).await {
            if p.name().await.unwrap_or_default().to_lowercase().contains(&filter.to_lowercase()) {
                out.push(app);
            }
        }
    }
    out
}

// ------------------------------------------------------------------ events
pub fn events() {
    let filter = arg("--app").expect("--app");
    let secs: f64 = arg("--secs").map(|s| s.parse().unwrap()).unwrap_or(10.0);
    let rt = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
    rt.block_on(async {
        let conn = AccessibilityConnection::new().await.expect("AT-SPI bus");
        // Registering tells the registry (and so every app) that someone listens;
        // apps send nothing until somebody has registered.
        conn.register_event::<ObjectEvents>().await.expect("register object:");
        conn.register_event::<WindowEvents>().await.expect("register window:");
        conn.register_event::<FocusEvents>().await.expect("register focus:");
        conn.register_event::<DocumentEvents>().await.expect("register document:");
        let targets: Vec<String> = apps(&conn, &filter).await.iter().map(|a| a.name_as_str().unwrap_or_default().to_string()).collect();
        eprintln!("listening to {targets:?} for {secs} s");
        println!("{{\"ready\":true,\"mono_ms\":{:.3},\"targets\":{:?}}}", mono_ms(), targets);
        std::io::stdout().flush().ok();

        let mut stream = MessageStream::from(conn.connection());
        let end = Instant::now() + Duration::from_secs_f64(secs);
        loop {
            let left = end.saturating_duration_since(Instant::now());
            if left.is_zero() {
                break;
            }
            let Ok(Some(Ok(msg))) = tokio::time::timeout(left, stream.next()).await else { continue };
            // CLOCK: the moment our process received the signal
            let t = mono_ms();
            let h = msg.header();
            let iface = h.interface().map(|i| i.to_string()).unwrap_or_default();
            let Some(kind_iface) = iface.strip_prefix("org.a11y.atspi.Event.") else { continue };
            let sender = h.sender().map(|s| s.to_string()).unwrap_or_default();
            if !targets.contains(&sender) {
                continue;
            }
            let member = h.member().map(|m| m.to_string()).unwrap_or_default();
            let path = h.path().map(|p| p.to_string()).unwrap_or_default();
            // body: (kind detail, detail1, detail2, any_data, ...)
            let (detail, d1, d2) = msg
                .body()
                .deserialize::<(String, i32, i32, atspi::zbus::zvariant::OwnedValue, HashMap<String, atspi::zbus::zvariant::OwnedValue>)>()
                .map(|b| (b.0, b.1, b.2))
                .or_else(|_| msg.body().deserialize::<(String, i32, i32, atspi::zbus::zvariant::OwnedValue)>().map(|b| (b.0, b.1, b.2)))
                .unwrap_or_default();
            println!(
                "{{\"mono_ms\":{t:.3},\"event\":\"{}:{}:{}\",\"d1\":{d1},\"d2\":{d2},\"handle\":\"{sender}{path}\"}}",
                kind_iface.to_lowercase(),
                kebab(&member),
                detail
            );
        }
    });
}

/// StateChanged -> state-changed (the AT-SPI event string spelling).
fn kebab(s: &str) -> String {
    let mut o = String::new();
    for (i, c) in s.chars().enumerate() {
        if c.is_uppercase() && i > 0 {
            o.push('-');
        }
        o.push(c.to_ascii_lowercase());
    }
    o
}

// ------------------------------------------------------------------ fingerprints
/// The spec's fingerprint ("Node fingerprint — stable identity across snapshots"):
///   automation_id:          role|name|automation_id
///   name, no id:            role|name|@parent_fp/child_index
///   neither:                role|@parent_fp/child_index
/// `role` is our normalised role; where that is "other" the raw AT-SPI role is used.
pub fn fingerprints(nodes: &[Node]) -> Vec<String> {
    let mut fps: Vec<String> = Vec::with_capacity(nodes.len());
    let mut next_child: HashMap<usize, usize> = HashMap::new();
    for n in nodes {
        // nodes are depth-first, first child first: child_index = running count per parent
        let ci = n.parent_idx.map(|p| {
            let c = next_child.entry(p).or_insert(0);
            *c += 1;
            *c - 1
        });
        let role = if n.role_norm == "other" { n.role.as_str() } else { n.role_norm };
        let parent = match (n.parent_idx, ci) {
            (Some(p), Some(i)) => format!("@{}/{}", fps[p], i),
            _ => "@root".to_string(),
        };
        let fp = match (&n.automation_id, n.name.is_empty()) {
            (Some(id), _) => format!("{role}|{}|{id}", n.name),
            (None, false) => format!("{role}|{}|{parent}", n.name),
            (None, true) => format!("{role}|{parent}"),
        };
        fps.push(fp);
    }
    fps
}

// ------------------------------------------------------------------ poll
pub fn poll() {
    let filter = arg("--app").expect("--app");
    let every = Duration::from_secs_f64(arg("--every-ms").map(|s| s.parse::<f64>().unwrap()).unwrap_or(50.0) / 1000.0);
    let secs: f64 = arg("--secs").map(|s| s.parse().unwrap()).unwrap_or(5.0);
    let out = arg("--out").expect("--out");
    let rt = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
    let conn = rt.block_on(AccessibilityConnection::new()).expect("AT-SPI bus");
    let app = rt.block_on(apps(&conn, &filter)).into_iter().next().unwrap_or_else(|| {
        eprintln!("no application matching {filter}");
        std::process::exit(1)
    });
    let info = WindowInfo { process: filter.clone(), title: String::new(), pid: 0, toolkit: String::new(), active: true, screen_rect: None, hwnd: None };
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
        // CLOCK: walk start and end, both CLOCK_MONOTONIC ms
        let t0 = mono_ms();
        let snap = rt.block_on(crate::linux::walk(conn.connection(), app.clone(), info.clone()));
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

// ------------------------------------------------------------------ diff
/// One node as the diff sees it: the four compared fields (spec table "What
/// gets compared per node"); bounds are deliberately NOT here.
#[derive(PartialEq)]
pub struct Cmp<'a> {
    name: &'a serde_json::Value,
    value: &'a serde_json::Value,
    states: &'a serde_json::Value,
    actions: &'a serde_json::Value,
}

/// The spec's O(n) hash-join diff. Fingerprint collisions are paired by order of
/// appearance (the k-th node with fingerprint F before <-> the k-th after).
pub fn diff(before: &[serde_json::Value], after: &[serde_json::Value]) -> (usize, usize, usize) {
    fn map(nodes: &[serde_json::Value]) -> HashMap<(&str, usize), Cmp<'_>> {
        let mut seen: HashMap<&str, usize> = HashMap::with_capacity(nodes.len());
        let mut m = HashMap::with_capacity(nodes.len());
        for n in nodes {
            let fp = n[0].as_str().unwrap_or("");
            let k = seen.entry(fp).or_insert(0);
            m.insert((fp, *k), Cmp { name: &n[1], value: &n[2], states: &n[3], actions: &n[4] });
            *k += 1;
        }
        m
    }
    let b = map(before);
    let a = map(after);
    let (mut added, mut changed, mut removed) = (0, 0, 0);
    for (k, v) in &a {
        match b.get(k) {
            None => added += 1,
            Some(old) if old != v => changed += 1,
            _ => {}
        }
    }
    for k in b.keys() {
        if !a.contains_key(k) {
            removed += 1;
        }
    }
    (added, removed, changed)
}

fn read_snap(path: &str, which: usize) -> Vec<serde_json::Value> {
    let f = std::fs::File::open(path).expect("open snapshot file");
    let r = std::io::BufReader::new(flate2::read::GzDecoder::new(f));
    let line = r.lines().nth(which).expect("snapshot index").unwrap();
    let v: serde_json::Value = serde_json::from_str(&line).unwrap();
    v["nodes"].as_array().unwrap().clone()
}

pub fn diffbench() {
    let a = read_snap(&arg("--a").expect("--a"), arg("--ai").map(|s| s.parse().unwrap()).unwrap_or(0));
    let b = read_snap(&arg("--b").expect("--b"), arg("--bi").map(|s| s.parse().unwrap()).unwrap_or(0));
    let runs: usize = arg("--runs").map(|s| s.parse().unwrap()).unwrap_or(100);
    let mut ms = Vec::with_capacity(runs);
    let mut res = (0, 0, 0);
    for _ in 0..runs + 1 {
        // CLOCK START: diff (both hash maps built inside, as in the spec's steps 1-5)
        let t = Instant::now();
        res = std::hint::black_box(diff(std::hint::black_box(&a), std::hint::black_box(&b)));
        ms.push(t.elapsed().as_secs_f64() * 1000.0);
        // CLOCK STOP: diff
    }
    ms.remove(0); // warm-up
    let mut s = ms.clone();
    s.sort_by(|x, y| x.partial_cmp(y).unwrap());
    let q = |p: f64| s[((s.len() - 1) as f64 * p).round() as usize];
    println!(
        "{{\"nodes_a\":{},\"nodes_b\":{},\"added\":{},\"removed\":{},\"changed\":{},\"runs\":{runs},\"median_ms\":{:.4},\"p10_ms\":{:.4},\"p90_ms\":{:.4},\"min_ms\":{:.4},\"max_ms\":{:.4}}}",
        a.len(), b.len(), res.0, res.1, res.2, q(0.5), q(0.1), q(0.9), s[0], s[s.len() - 1]
    );
}
