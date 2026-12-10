//! hook — the Windows logger for watching-the-mouse-and-keyboard.
//!
//! WH_MOUSE_LL + WH_KEYBOARD_LL installed on one thread that runs a GetMessage loop (spec point 7).
//! The callback copies the event, hands it to a writer thread over a channel and returns.
//! Keys are logged by CATEGORY only (letter, digit, ...). The real key is never written anywhere.
//!
//!   hook.exe [--delay-ms D] [--slow-count N] [--watchdog off|poll|probe] [--watchdog-ms 2000]
//!            [--revive] [--poll-ms 200] [--no-moves]
//!
//! --delay-ms D     the first N left-button presses after an F9 press sleep D ms inside the callback
//! --watchdog       poll:  hook is "lost" if GetCursorPos moved during the interval but no mouse event came
//!                  probe: every interval inject a zero move tagged in dwExtraInfo; lost if it is not seen in 500 ms
//! --revive         when the watchdog says lost, unhook and re-install on the hook thread
//! --poll-ms        GetCursorPos poller; prints a "poll" line when the position or the window's pid changes
//!
//! Clock: every line has "q", the raw QueryPerformanceCounter value read the moment the callback ran
//! (or the poll happened). The "ready" line gives the frequency. Python drivers read the same counter.
//! Stop: type q + Enter on stdin, or close stdin. On exit it prints the UnhookWindowsHookEx result for
//! both hooks (a hook Windows removed may fail to unhook: that would be a signal) and callback stats.
use std::io::{BufRead, Write};
use std::sync::atomic::{AtomicBool, AtomicI64, AtomicU32, AtomicU64, AtomicUsize, Ordering::*};
use std::sync::mpsc::{channel, Sender};
use std::sync::OnceLock;
use std::time::Duration;
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::System::Performance::{QueryPerformanceCounter, QueryPerformanceFrequency};
use windows_sys::Win32::System::Threading::GetCurrentThreadId;
use windows_sys::Win32::UI::Input::KeyboardAndMouse::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

const PROBE_TAG: usize = 0x5744_0000; // dwExtraInfo of watchdog probes: PROBE_TAG | seq
const WM_REVIVE: u32 = WM_APP + 1;

enum Line {
    Ev { q: i64, kind: &'static str, cat: &'static str, inj: bool, x: i32, y: i32, extra: usize },
    Text(String),
}

static TX: OnceLock<Sender<Line>> = OnceLock::new();
static DUR: OnceLock<Sender<u32>> = OnceLock::new();
static HOOK_M: AtomicUsize = AtomicUsize::new(0);
static HOOK_K: AtomicUsize = AtomicUsize::new(0);
static DELAY_MS: AtomicU32 = AtomicU32::new(0);
static SLOW_LEFT: AtomicU32 = AtomicU32::new(0);
static SLOW_COUNT: AtomicU32 = AtomicU32::new(1);
static ARMED: AtomicBool = AtomicBool::new(false);
static ARM_VK: AtomicU32 = AtomicU32::new(0x78); // F9; --arm-vk N changes it (F9 is a media key on some laptops)
static LAST_MOUSE_Q: AtomicI64 = AtomicI64::new(0);
static LAST_ANY_Q: AtomicI64 = AtomicI64::new(0);
static PROBE_SEEN: AtomicU64 = AtomicU64::new(0);
static NO_MOVES: AtomicBool = AtomicBool::new(false);

fn qpc() -> i64 {
    let mut v = 0i64;
    unsafe { QueryPerformanceCounter(&mut v) };
    v
}
fn freq() -> i64 {
    let mut v = 0i64;
    unsafe { QueryPerformanceFrequency(&mut v) };
    v
}
fn say(s: String) {
    if let Some(tx) = TX.get() {
        let _ = tx.send(Line::Text(s));
    }
}

fn key_cat(vk: u32) -> &'static str {
    match vk {
        0x41..=0x5A => "letter",
        0x30..=0x39 | 0x60..=0x69 => "digit",
        0x20 => "space",
        0x08 => "backspace",
        0x0D => "enter",
        0x09 => "tab",
        0x10..=0x12 | 0xA0..=0xA5 | 0x5B | 0x5C | 0x14 => "modifier",
        0x70..=0x87 => "function",
        0x25..=0x28 => "arrow",
        _ => "other",
    }
}

unsafe extern "system" fn mouse_proc(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    let t0 = qpc();
    if code == HC_ACTION as i32 {
        let m = &*(lp as *const MSLLHOOKSTRUCT);
        let kind = match wp as u32 {
            WM_MOUSEMOVE => "move",
            WM_LBUTTONDOWN => "ldown",
            WM_LBUTTONUP => "lup",
            WM_RBUTTONDOWN => "rdown",
            WM_RBUTTONUP => "rup",
            WM_MOUSEWHEEL | WM_MOUSEHWHEEL => "wheel",
            _ => "button",
        };
        LAST_MOUSE_Q.store(t0, Relaxed);
        LAST_ANY_Q.store(t0, Relaxed);
        if m.dwExtraInfo & 0xFFFF_0000 == PROBE_TAG {
            PROBE_SEEN.store((m.dwExtraInfo & 0xFFFF) as u64, Relaxed);
        }
        let inj = m.flags & LLMHF_INJECTED != 0;
        if !(kind == "move" && NO_MOVES.load(Relaxed) && m.dwExtraInfo == 0) {
            if let Some(tx) = TX.get() {
                let _ = tx.send(Line::Ev { q: t0, kind, cat: "", inj, x: m.pt.x, y: m.pt.y, extra: m.dwExtraInfo });
            }
        }
        if let Some(d) = DUR.get() {
            let _ = d.send((qpc() - t0) as u32);
        }
        // The deliberate slow callback, after the hand-off so the event itself is logged on time.
        if kind == "ldown" && ARMED.load(Relaxed) {
            let left = SLOW_LEFT.fetch_sub(1, Relaxed);
            if left <= 1 {
                ARMED.store(false, Relaxed);
            }
            let d = DELAY_MS.load(Relaxed);
            say(format!("{{\"ev\":\"slow_begin\",\"q\":{},\"ms\":{}}}", qpc(), d));
            std::thread::sleep(Duration::from_millis(d as u64));
            say(format!("{{\"ev\":\"slow_end\",\"q\":{}}}", qpc()));
        }
    }
    CallNextHookEx(HOOK_M.load(Relaxed) as HHOOK, code, wp, lp)
}

unsafe extern "system" fn key_proc(code: i32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    let t0 = qpc();
    if code == HC_ACTION as i32 {
        let k = &*(lp as *const KBDLLHOOKSTRUCT);
        let down = matches!(wp as u32, WM_KEYDOWN | WM_SYSKEYDOWN);
        LAST_ANY_Q.store(t0, Relaxed);
        if down && k.vkCode == ARM_VK.load(Relaxed) && DELAY_MS.load(Relaxed) > 0 {
            // F9 arms the slow click
            SLOW_LEFT.store(SLOW_COUNT.load(Relaxed), Relaxed);
            ARMED.store(true, Relaxed);
        }
        let inj = k.flags & LLKHF_INJECTED != 0;
        if let Some(tx) = TX.get() {
            let _ = tx.send(Line::Ev { q: t0, kind: if down { "kdown" } else { "kup" }, cat: key_cat(k.vkCode), inj, x: 0, y: 0, extra: k.dwExtraInfo });
        }
        if let Some(d) = DUR.get() {
            let _ = d.send((qpc() - t0) as u32);
        }
    }
    CallNextHookEx(HOOK_K.load(Relaxed) as HHOOK, code, wp, lp)
}

unsafe fn install() -> (usize, usize, u32) {
    let hmod = GetModuleHandleW(std::ptr::null());
    let m = SetWindowsHookExW(WH_MOUSE_LL, Some(mouse_proc), hmod, 0) as usize;
    let e1 = if m == 0 { GetLastError() } else { 0 };
    let k = SetWindowsHookExW(WH_KEYBOARD_LL, Some(key_proc), hmod, 0) as usize;
    let e2 = if k == 0 { GetLastError() } else { 0 };
    HOOK_M.store(m, Relaxed);
    HOOK_K.store(k, Relaxed);
    (m, k, e1.max(e2))
}
unsafe fn uninstall() -> String {
    let m = HOOK_M.swap(0, Relaxed);
    let k = HOOK_K.swap(0, Relaxed);
    let rm = UnhookWindowsHookEx(m as HHOOK);
    let em = if rm == 0 { GetLastError() } else { 0 };
    let rk = UnhookWindowsHookEx(k as HHOOK);
    let ek = if rk == 0 { GetLastError() } else { 0 };
    format!("\"mouse_ok\":{},\"mouse_err\":{},\"key_ok\":{},\"key_err\":{}", rm != 0, em, rk != 0, ek)
}

fn arg(a: &[String], name: &str) -> Option<String> {
    a.iter().position(|x| x == name).and_then(|i| a.get(i + 1).cloned())
}

fn send_probe(seq: usize) {
    // A zero move (dx = dy = 0) produces no hook event on Windows 11 (measured), so the probe is a
    // 1-pixel move and the same move back, both tagged. (Changed on Windows, see NOTES.md.)
    for dx in [1, -1] {
        let inp = INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 { mi: MOUSEINPUT { dx, dy: 0, mouseData: 0, dwFlags: MOUSEEVENTF_MOVE, time: 0, dwExtraInfo: PROBE_TAG | (seq & 0xFFFF) } },
        };
        unsafe { SendInput(1, &inp, std::mem::size_of::<INPUT>() as i32) };
    }
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let delay: u32 = arg(&a, "--delay-ms").map(|s| s.parse().unwrap()).unwrap_or(0);
    let slow_count: u32 = arg(&a, "--slow-count").map(|s| s.parse().unwrap()).unwrap_or(1);
    let wd_mode = arg(&a, "--watchdog").unwrap_or_else(|| "off".into());
    let wd_ms: u64 = arg(&a, "--watchdog-ms").map(|s| s.parse().unwrap()).unwrap_or(2000);
    let poll_ms: u64 = arg(&a, "--poll-ms").map(|s| s.parse().unwrap()).unwrap_or(0);
    let revive = a.iter().any(|x| x == "--revive");
    NO_MOVES.store(a.iter().any(|x| x == "--no-moves"), Relaxed);
    if let Some(v) = arg(&a, "--arm-vk") {
        ARM_VK.store(if let Some(h) = v.strip_prefix("0x") { u32::from_str_radix(h, 16).unwrap() } else { v.parse().unwrap() }, Relaxed);
    }
    DELAY_MS.store(delay, Relaxed);
    SLOW_COUNT.store(slow_count, Relaxed);

    let (tx, rx) = channel::<Line>();
    let (dtx, drx) = channel::<u32>();
    TX.set(tx).ok();
    DUR.set(dtx).ok();

    // writer thread: the only place that formats and prints
    let writer = std::thread::spawn(move || {
        let mut out = std::io::BufWriter::new(std::io::stdout().lock());
        for l in rx {
            match l {
                Line::Ev { q, kind, cat, inj, x, y, extra } => {
                    if cat.is_empty() {
                        writeln!(out, "{{\"ev\":\"{kind}\",\"q\":{q},\"inj\":{inj},\"x\":{x},\"y\":{y},\"extra\":{extra}}}").ok();
                    } else {
                        writeln!(out, "{{\"ev\":\"{kind}\",\"q\":{q},\"inj\":{inj},\"cat\":\"{cat}\",\"extra\":{extra}}}").ok();
                    }
                }
                Line::Text(s) => {
                    writeln!(out, "{s}").ok();
                }
            }
            out.flush().ok();
        }
    });

    let hook_tid = std::sync::Arc::new(AtomicU32::new(0));

    // stdin: q or EOF stops the message loop
    {
        let tid = hook_tid.clone();
        std::thread::spawn(move || {
            let stdin = std::io::stdin();
            for line in stdin.lock().lines() {
                match line {
                    Ok(l) if l.trim() == "q" => break,
                    Ok(_) => continue,
                    Err(_) => break,
                }
            }
            unsafe { PostThreadMessageW(tid.load(Relaxed), WM_QUIT, 0, 0) };
        });
    }

    // GetCursorPos poller (Task 5: does polling see what the hook misses?)
    if poll_ms > 0 {
        std::thread::spawn(move || {
            let mut last = (i32::MIN, i32::MIN, 0u32);
            loop {
                let mut p = POINT { x: 0, y: 0 };
                let ok = unsafe { GetCursorPos(&mut p) } != 0;
                let mut pid = 0u32;
                unsafe {
                    let w = WindowFromPoint(p);
                    GetWindowThreadProcessId(w, &mut pid);
                }
                let now = (p.x, p.y, pid);
                if now != last {
                    say(format!("{{\"ev\":\"poll\",\"q\":{},\"ok\":{},\"x\":{},\"y\":{},\"pid\":{}}}", qpc(), ok, p.x, p.y, pid));
                    last = now;
                }
                std::thread::sleep(Duration::from_millis(poll_ms));
            }
        });
    }

    // watchdog
    if wd_mode != "off" {
        let tid = hook_tid.clone();
        let f = freq();
        let wd_mode = wd_mode.clone();
        std::thread::spawn(move || {
            let mut seq: usize = 1;
            let mut prev = POINT { x: i32::MIN, y: i32::MIN };
            let mut prev_q = qpc();
            loop {
                std::thread::sleep(Duration::from_millis(wd_ms));
                let now = qpc();
                let lost = if wd_mode == "probe" {
                    seq = (seq % 0xFFFF) + 1;
                    let t_sent = qpc();
                    send_probe(seq);
                    let mut seen = false;
                    for _ in 0..50 {
                        if PROBE_SEEN.load(Relaxed) == seq as u64 {
                            seen = true;
                            break;
                        }
                        std::thread::sleep(Duration::from_millis(10));
                    }
                    say(format!("{{\"ev\":\"probe\",\"q\":{},\"seq\":{},\"seen\":{}}}", t_sent, seq, seen));
                    !seen
                } else {
                    let mut p = POINT { x: 0, y: 0 };
                    unsafe { GetCursorPos(&mut p) };
                    let moved = prev.x != i32::MIN && (p.x != prev.x || p.y != prev.y);
                    prev = p;
                    let quiet = LAST_MOUSE_Q.load(Relaxed) < prev_q;
                    prev_q = now;
                    moved && quiet
                };
                let age_ms = (now - LAST_ANY_Q.load(Relaxed)) as f64 * 1000.0 / f as f64;
                say(format!("{{\"ev\":\"watchdog\",\"q\":{},\"mode\":\"{}\",\"lost\":{},\"since_last_event_ms\":{:.1}}}", now, wd_mode, lost, age_ms));
                if lost && revive {
                    unsafe { PostThreadMessageW(tid.load(Relaxed), WM_REVIVE, 0, 0) };
                }
            }
        });
    }

    // the hook thread is this one
    unsafe {
        hook_tid.store(GetCurrentThreadId(), Relaxed);
        let mut msg: MSG = std::mem::zeroed();
        // make sure the thread has a message queue before anyone posts to it
        PeekMessageW(&mut msg, std::ptr::null_mut(), WM_USER, WM_USER, PM_NOREMOVE);
        let (m, k, e) = install();
        say(format!(
            "{{\"ev\":\"ready\",\"q\":{},\"qpf\":{},\"mouse_hook\":{},\"key_hook\":{},\"err\":{},\"delay_ms\":{},\"slow_count\":{},\"watchdog\":\"{}\",\"revive\":{}}}",
            qpc(), freq(), m != 0, k != 0, e, delay, slow_count, wd_mode, revive
        ));
        while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
            if msg.message == WM_REVIVE {
                let r = uninstall();
                let (m, k, e) = install();
                say(format!("{{\"ev\":\"reinstalled\",\"q\":{},{},\"mouse_hook\":{},\"key_hook\":{},\"err\":{}}}", qpc(), r, m != 0, k != 0, e));
                continue;
            }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        let r = uninstall();
        say(format!("{{\"ev\":\"unhook\",\"q\":{},{}}}", qpc(), r));
    }

    // callback durations (Q7), in QPC ticks -> microseconds
    let f = freq() as f64;
    let mut d: Vec<u32> = drx.try_iter().collect();
    d.sort_unstable();
    if !d.is_empty() {
        let us = |v: u32| v as f64 * 1e6 / f;
        let pick = |p: f64| d[((d.len() - 1) as f64 * p).round() as usize];
        say(format!(
            "{{\"ev\":\"cbstats\",\"n\":{},\"median_us\":{:.2},\"p99_us\":{:.2},\"max_us\":{:.2}}}",
            d.len(), us(pick(0.5)), us(pick(0.99)), us(*d.last().unwrap())
        ));
    }
    // dropping the senders lets the writer finish
    std::thread::sleep(Duration::from_millis(100));
    drop(writer);
    std::io::stdout().flush().ok();
}
