//! Accessibility tree dumper, copied from accessibility-tree-first-look (commit e1d22f6);
//! the only change for finding-the-same-button-again is the per-node `handle` (Q6).
//! how-the-screen-changes-after-a-click adds three modes in observe.rs (events, poll, diffbench).
//!
//!   dumper [--app NAME] [--title TEXT] [--wait SECS] [--snapshots N] [--label L] [--out DIR]
//!          [--mode plain|cache|cachetree] [--view control|raw]      (the last two: Windows only)
//!
//! Waits (default 3 s) so you can click the window to read, finds the
//! frontmost window (or, with --app, the window of the application whose name
//! contains NAME; with --title, whose title contains TEXT), and walks its whole accessibility tree depth-first, one
//! property per call. With --snapshots N it walks the same window N times in
//! this process; snapshot 0 is the warm-up and is marked as such.
//!
//! Output:
//!   stdout            one summary line per snapshot
//!   DIR/L.jsonl       one record per snapshot: timings, sizes, error counts
//!   DIR/L.json        the last snapshot's tree, in the spec's flat format
//!
//! Every clock start and stop is marked CLOCK.

mod model;
#[cfg(target_os = "linux")]
mod linux;
#[cfg(target_os = "linux")]
mod observe;
#[cfg(windows)]
mod diffcore;
#[cfg(windows)]
mod observe_win;
#[cfg(windows)]
mod windows;

use std::io::Write;
use std::path::PathBuf;
use std::time::{Duration, Instant};

use model::{Snapshot, SnapshotRecord};

struct Args {
    app: Option<String>,
    title: Option<String>,
    wait: u64,
    snapshots: usize,
    label: String,
    out: Option<PathBuf>,
    mode: String,
    view: String,
    grid_limit: Option<i64>,
}

fn parse_args() -> Args {
    let mut args = Args { app: None, title: None, wait: 3, snapshots: 1, label: "snapshot".into(), out: None, mode: "plain".into(), view: "control".into(), grid_limit: None };
    let mut it = std::env::args().skip(1);
    while let Some(flag) = it.next() {
        let mut value = || it.next().unwrap_or_else(|| panic!("{flag} needs a value"));
        match flag.as_str() {
            "--app" => args.app = Some(value()),
            "--title" => args.title = Some(value()),
            "--wait" => args.wait = value().parse().expect("--wait SECS"),
            "--snapshots" => args.snapshots = value().parse().expect("--snapshots N"),
            "--label" => args.label = value(),
            "--out" => args.out = Some(PathBuf::from(value())),
            "--mode" => args.mode = value(),
            "--view" => args.view = value(),
            "--grid-limit" => args.grid_limit = Some(value().parse().expect("--grid-limit N")),
            other => panic!("unknown argument {other}"),
        }
    }
    args
}

fn main() {
    // how-the-screen-changes-after-a-click modes (observe.rs)
    #[cfg(target_os = "linux")]
    match std::env::args().nth(1).as_deref() {
        Some("events") => return observe::events(),
        Some("poll") => return observe::poll(),
        Some("diffbench") => return observe::diffbench(),
        _ => {}
    }
    // The same three modes on Windows (observe_win.rs, UI Automation).
    #[cfg(windows)]
    match std::env::args().nth(1).as_deref() {
        Some("events") => return observe_win::events(),
        Some("poll") => return observe_win::poll(),
        Some("diffbench") => return diffcore::diffbench(),
        Some("gridprobe") => return observe_win::gridprobe(),
        _ => {}
    }
    let args = parse_args();
    eprintln!("waiting {} s: click the window to read", args.wait);
    std::thread::sleep(Duration::from_secs(args.wait));

    let mut walker = platform_walker(&args);
    let window = walker.window_info();
    eprintln!("reading {:?} (process {}, pid {})", window.title, window.process, window.pid);

    let mut jsonl = args.out.as_ref().map(|dir| {
        std::fs::create_dir_all(dir).expect("create --out dir");
        std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir.join(format!("{}.jsonl", args.label)))
            .expect("open jsonl")
    });

    let mut last: Option<Snapshot> = None;
    for n in 0..args.snapshots {
        // Same window on every snapshot, or the numbers mean nothing.
        let now = walker.window_info();
        if now.pid != window.pid || now.title != window.title {
            eprintln!("window changed: was {:?} pid {}, now {:?} pid {}; stopping", window.title, window.pid, now.title, now.pid);
            std::process::exit(2);
        }

        let mut snap = walker.snapshot(); // walk time is measured inside, see linux.rs
        snap.snapshot_id = format!("{}-{n:02}", args.label);

        // CLOCK START: serialisation (spec point 8 says 5-15 ms)
        let t = Instant::now();
        let bytes = serde_json::to_vec(&snap).expect("serialise");
        let json_ms = t.elapsed().as_secs_f64() * 1000.0;
        // CLOCK STOP: serialisation

        let gzip_bytes = gzip_len(&bytes);
        let record = SnapshotRecord::new(&args.label, n, &snap, json_ms, bytes.len(), gzip_bytes, &format!("{}/{}", args.mode, args.view));
        println!(
            "{} #{n}{}: {} nodes, depth {}, walk {:.1} ms, json {:.1} ms, {} B -> gzip {} B ({:.0}%), {} failed calls",
            args.label,
            if n == 0 && args.snapshots > 1 { " (warm-up)" } else { "" },
            record.node_count,
            record.max_depth,
            record.walk_ms,
            json_ms,
            bytes.len(),
            gzip_bytes,
            100.0 * gzip_bytes as f64 / bytes.len() as f64,
            record.failed_calls,
        );
        if let Some(f) = jsonl.as_mut() {
            writeln!(f, "{}", serde_json::to_string(&record).unwrap()).expect("write jsonl");
        }
        last = Some(snap);
    }

    if let (Some(dir), Some(snap)) = (args.out.as_ref(), last) {
        // CLOCK START: file write (reported separately, never part of the walk)
        let t = Instant::now();
        std::fs::write(dir.join(format!("{}.json", args.label)), serde_json::to_vec_pretty(&snap).unwrap()).expect("write json");
        eprintln!("tree written in {:.1} ms", t.elapsed().as_secs_f64() * 1000.0);
        // CLOCK STOP: file write
    }
}

fn gzip_len(bytes: &[u8]) -> usize {
    let mut enc = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::default());
    enc.write_all(bytes).unwrap();
    enc.finish().unwrap().len()
}

/// What each OS module provides.
pub trait Walker {
    fn window_info(&mut self) -> model::WindowInfo;
    fn snapshot(&mut self) -> Snapshot;
}

#[cfg(target_os = "linux")]
fn platform_walker(args: &Args) -> Box<dyn Walker> {
    assert!(args.mode == "plain" && args.view == "control", "--mode/--view are Windows-only; AT-SPI has one view and no cache request here");
    Box::new(linux::LinuxWalker::new(args.app.as_deref(), args.title.as_deref()))
}

#[cfg(windows)]
fn platform_walker(args: &Args) -> Box<dyn Walker> {
    if let Some(n) = args.grid_limit {
        windows::MAX_GRID_CELLS.store(n, std::sync::atomic::Ordering::Relaxed);
    }
    let mode = match args.mode.as_str() {
        "plain" => windows::Mode::Plain,
        "cache" => windows::Mode::Cache,
        "cachetree" => windows::Mode::CacheTree,
        m => panic!("--mode {m}: use plain, cache or cachetree"),
    };
    Box::new(windows::WindowsWalker::new(args.app.as_deref(), args.title.as_deref(), mode, args.view == "raw"))
}
