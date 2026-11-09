//! xrec — the brief's logger for Linux X11, on the raw XRecord API (x11rb, feature "record").
//!
//!   xrec [--delay-ms D] [--motion]
//!
//! Two X connections, as XRecord requires: `ctl` creates the context and reads the keyboard map,
//! `data` runs XRecordEnableContext, whose replies are read on this (main) thread: that loop IS the
//! callback. A second thread is the spec's watchdog, waking every 2 s.
//!
//! Output, one JSON line each, never the identity of a key (safety rule): only its CATEGORY
//! (letter, digit, space, modifier, function, other).
//!   {"ev":..}        an input event: kind, category or button, server time (ms), root x/y,
//!                    t = CLOCK_MONOTONIC when the reply reached this program
//!   {"slow":D}       the artificial delay was applied (first left click after an F9 press)
//!   {"watchdog":..}  every 2 s: events so far, seconds since the last reply, callback timing so far
//!   {"closed":..}    the XRecord data stream ended, and why
//!
//! CLOCK: the callback's own duration (Q7) is std::time::Instant around the handling of one reply,
//! EXCLUDING the artificial sleep. Times printed as `t` are CLOCK_MONOTONIC (same clock as Python's
//! time.monotonic(), so the driver's injection times can be compared).
use std::io::Write;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use x11rb::connection::Connection;
use x11rb::protocol::record::{self, ConnectionExt as _};
use x11rb::protocol::xproto::ConnectionExt as _;

fn mono() -> f64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut ts) };
    ts.tv_sec as f64 + ts.tv_nsec as f64 / 1e9
}
fn category(ks: u32) -> &'static str {
    match ks {
        0x61..=0x7a | 0x41..=0x5a => "letter",
        0x30..=0x39 => "digit",
        0x20 => "space",
        0xffe1..=0xffee | 0xfe03 => "modifier",
        0xffbe..=0xffe0 => "function",
        _ => "other",
    }
}
const F9: u32 = 0xffc6;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let delay = a.iter().position(|x| x == "--delay-ms").and_then(|i| a.get(i + 1)).and_then(|s| s.parse::<u64>().ok()).unwrap_or(0);
    let motion = a.iter().any(|x| x == "--motion");

    let (ctl, _) = x11rb::connect(None).expect("X display");
    let (data, _) = x11rb::connect(None).expect("second X connection");
    let ver = ctl.record_query_version(1, 13).unwrap().reply();
    // keyboard map: keycode -> first keysym, for categories only
    let setup = ctl.setup();
    let (minkc, maxkc) = (setup.min_keycode, setup.max_keycode);
    let km = ctl.get_keyboard_mapping(minkc, maxkc - minkc + 1).unwrap().reply().unwrap();
    let per = km.keysyms_per_keycode as usize;
    let keysym = |kc: u8| -> u32 { km.keysyms.get((kc - minkc) as usize * per).copied().unwrap_or(0) };

    let rc = ctl.generate_id().unwrap();
    let range = record::Range {
        device_events: record::Range8 { first: 2, last: if motion { 6 } else { 5 } }, // KeyPress..ButtonRelease (+MotionNotify)
        ..Default::default()
    };
    ctl.record_create_context(rc, 0, &[record::CS::ALL_CLIENTS.into()], &[range]).unwrap().check().unwrap();
    ctl.get_input_focus().unwrap().reply().unwrap(); // a round trip: the context exists before the data connection uses it

    let out = Arc::new(Mutex::new(std::io::stdout()));
    let say = |o: &Arc<Mutex<std::io::Stdout>>, s: String| {
        let mut g = o.lock().unwrap();
        writeln!(g, "{s}").ok();
        g.flush().ok();
    };
    say(&out, format!("{{\"ready\":true,\"t\":{:.6},\"record_version\":\"{}\",\"delay_ms\":{}}}", mono(),
        match &ver { Ok(v) => format!("{}.{}", v.major_version, v.minor_version), Err(e) => format!("error {e}") }, delay));

    // shared with the watchdog
    let events = Arc::new(AtomicU64::new(0));
    let last_reply = Arc::new(AtomicU64::new(mono().to_bits()));
    let cb_ns: Arc<Mutex<Vec<u64>>> = Arc::new(Mutex::new(Vec::new()));
    {
        let (events, last_reply, cb_ns, out) = (events.clone(), last_reply.clone(), cb_ns.clone(), out.clone());
        std::thread::spawn(move || loop {
            std::thread::sleep(Duration::from_secs(2)); // the spec's 2-second watchdog
            let mut v = cb_ns.lock().unwrap().clone();
            v.sort_unstable();
            let (med, max) = if v.is_empty() { (0, 0) } else { (v[v.len() / 2], *v.last().unwrap()) };
            let age = mono() - f64::from_bits(last_reply.load(Ordering::Relaxed));
            let mut g = out.lock().unwrap();
            writeln!(g, "{{\"watchdog\":true,\"t\":{:.6},\"events\":{},\"since_last_reply_s\":{:.3},\"cb_n\":{},\"cb_median_us\":{:.2},\"cb_max_us\":{:.2}}}",
                mono(), events.load(Ordering::Relaxed), age, v.len(), med as f64 / 1000.0, max as f64 / 1000.0).ok();
            g.flush().ok();
        });
    }

    let mut armed = false;
    let cookie = match data.record_enable_context(rc) {
        Ok(c) => c,
        Err(e) => {
            say(&out, format!("{{\"closed\":\"enable failed: {}\"}}", e));
            return;
        }
    };
    for reply in cookie {
        let reply = match reply {
            Ok(r) => r,
            Err(e) => {
                say(&out, format!("{{\"closed\":\"{}\",\"t\":{:.6}}}", format!("{e:?}").replace('"', "'"), mono()));
                break;
            }
        };
        let t = mono();
        last_reply.store(t.to_bits(), Ordering::Relaxed);
        let t_cb = Instant::now(); // CLOCK START: callback body
        if reply.category != 0 {
            // 4 = StartOfData, 5 = EndOfData, ...
            say(&out, format!("{{\"category\":{},\"t\":{:.6}}}", reply.category, t));
            continue;
        }
        let mut slow = 0u64;
        for e in reply.data.chunks_exact(32) {
            let kind = e[0] & 0x7f;
            let detail = e[1];
            let time = u32::from_le_bytes([e[4], e[5], e[6], e[7]]);
            let (x, y) = (i16::from_le_bytes([e[20], e[21]]), i16::from_le_bytes([e[22], e[23]]));
            events.fetch_add(1, Ordering::Relaxed);
            let line = match kind {
                2 | 3 => {
                    let ks = keysym(detail);
                    if kind == 2 && ks == F9 { armed = true; }
                    format!("{{\"ev\":\"{}\",\"cat\":\"{}\",\"server_ms\":{},\"t\":{:.6}}}", if kind == 2 { "key_press" } else { "key_release" }, category(ks), time, t)
                }
                4 | 5 => {
                    if kind == 4 && detail == 1 && armed && delay > 0 { armed = false; slow = delay; }
                    format!("{{\"ev\":\"{}\",\"button\":{},\"server_ms\":{},\"x\":{},\"y\":{},\"t\":{:.6}}}", if kind == 4 { "button_press" } else { "button_release" }, detail, time, x, y, t)
                }
                6 => format!("{{\"ev\":\"motion\",\"server_ms\":{},\"x\":{},\"y\":{},\"t\":{:.6}}}", time, x, y, t),
                _ => continue,
            };
            say(&out, line);
        }
        let body = t_cb.elapsed().as_nanos() as u64; // CLOCK STOP (the sleep below is not counted)
        cb_ns.lock().unwrap().push(body);
        if slow > 0 {
            say(&out, format!("{{\"slow\":{},\"t\":{:.6}}}", slow, mono()));
            std::thread::sleep(Duration::from_millis(slow)); // the artificial slow callback
            say(&out, format!("{{\"slow_done\":{},\"t\":{:.6}}}", slow, mono()));
        }
    }
    say(&out, format!("{{\"closed\":\"stream ended\",\"t\":{:.6}}}", mono()));
}
