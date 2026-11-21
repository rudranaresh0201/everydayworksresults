//! fswatch — the Windows instrument for files-and-clipboard-side-effects.
//!
//!   fswatch files DIR...   every raw file event under each DIR (recursive), one JSON line each
//!   fswatch clip           every clipboard change (AddClipboardFormatListener / WM_CLIPBOARDUPDATE)
//!
//! CLOCK: every line carries "q", the raw QueryPerformanceCounter value read as the event reached
//! this program; the "ready" line gives the frequency. The Python driver stamps its key presses and
//! clicks with the same counter, so "event q - action q" is the delay the brief asks for.
//!
//! Files: the `notify` crate's RecommendedWatcher, which on Windows is ReadDirectoryChangesW.
//! Clipboard: on each change, GetClipboardSequenceNumber, GetClipboardOwner -> its pid (spec point 4)
//! and image name, and the list of format NAMES (EnumClipboardFormats inside OpenClipboard).
//! The clipboard CONTENT is never read. It also says whether the history-suppression formats are
//! present (ExcludeClipboardContentFromMonitorProcessing, CanIncludeInClipboardHistory, CanUploadToCloudClipboard).
use notify::{RecursiveMode, Watcher};
use std::io::Write;
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::System::DataExchange::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::System::Performance::{QueryPerformanceCounter, QueryPerformanceFrequency};
use windows_sys::Win32::System::Threading::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

fn qpc() -> i64 {
    let mut v = 0i64;
    unsafe { QueryPerformanceCounter(&mut v) };
    v
}
fn qpf() -> i64 {
    let mut v = 0i64;
    unsafe { QueryPerformanceFrequency(&mut v) };
    v
}
fn esc(s: &str) -> String {
    let mut o = String::new();
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o
}
fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

fn files(dirs: &[String]) {
    let (tx, rx) = std::sync::mpsc::channel();
    let mut w = notify::recommended_watcher(move |res: notify::Result<notify::Event>| {
        let q = qpc();
        let _ = tx.send((q, res));
    })
    .expect("watcher");
    for d in dirs {
        w.watch(std::path::Path::new(d), RecursiveMode::Recursive).expect("watch");
    }
    let mut out = std::io::stdout().lock();
    writeln!(out, "{{\"q\":{},\"qpf\":{},\"ready\":true}}", qpc(), qpf()).ok();
    out.flush().ok();
    for (q, res) in rx {
        match res {
            Ok(ev) => {
                let paths: Vec<String> = ev.paths.iter().map(|p| format!("\"{}\"", esc(&p.display().to_string()))).collect();
                writeln!(out, "{{\"q\":{},\"kind\":\"{}\",\"paths\":[{}]}}", q, esc(&format!("{:?}", ev.kind)), paths.join(",")).ok();
            }
            Err(e) => {
                writeln!(out, "{{\"q\":{},\"error\":\"{}\"}}", q, esc(&e.to_string())).ok();
            }
        }
        out.flush().ok();
    }
}

fn image_of(pid: u32) -> String {
    unsafe {
        let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if h.is_null() {
            return String::from("?");
        }
        let mut buf = [0u16; 1024];
        let mut n = buf.len() as u32;
        let ok = QueryFullProcessImageNameW(h, PROCESS_NAME_WIN32, buf.as_mut_ptr(), &mut n);
        CloseHandle(h);
        if ok == 0 {
            return String::from("?");
        }
        String::from_utf16_lossy(&buf[..n as usize]).rsplit('\\').next().unwrap_or("").to_string()
    }
}

fn format_name(f: u32) -> String {
    let std_names = [
        (1, "CF_TEXT"), (2, "CF_BITMAP"), (7, "CF_OEMTEXT"), (8, "CF_DIB"), (13, "CF_UNICODETEXT"), (14, "CF_ENHMETAFILE"),
        (15, "CF_HDROP"), (16, "CF_LOCALE"), (17, "CF_DIBV5"), (3, "CF_METAFILEPICT"), (5, "CF_DIF"), (9, "CF_PALETTE"),
    ];
    for (n, s) in std_names {
        if f == n {
            return s.into();
        }
    }
    let mut b = [0u16; 256];
    let n = unsafe { GetClipboardFormatNameW(f, b.as_mut_ptr(), b.len() as i32) };
    if n > 0 {
        String::from_utf16_lossy(&b[..n as usize])
    } else {
        format!("#{}", f)
    }
}

unsafe extern "system" fn wndproc(h: HWND, m: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    if m == WM_CLIPBOARDUPDATE {
        let q = qpc();
        let seq = GetClipboardSequenceNumber();
        let owner = GetClipboardOwner();
        let mut pid = 0u32;
        if !owner.is_null() {
            GetWindowThreadProcessId(owner, &mut pid);
        }
        let mut cls = [0u16; 128];
        let cn = if owner.is_null() { 0 } else { GetClassNameW(owner, cls.as_mut_ptr(), 128) };
        // format names: needs OpenClipboard; retry briefly if the writer still has it open
        let mut fmts = Vec::new();
        let mut opened = false;
        let mut open_tries = 0;
        for _ in 0..20 {
            open_tries += 1;
            if OpenClipboard(h) != 0 {
                opened = true;
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(5));
        }
        if opened {
            let mut f = 0u32;
            loop {
                f = EnumClipboardFormats(f);
                if f == 0 {
                    break;
                }
                fmts.push(format_name(f));
            }
            CloseClipboard();
        }
        let has = |n: &str| fmts.iter().any(|x| x == n);
        let flist: Vec<String> = fmts.iter().map(|x| format!("\"{}\"", esc(x))).collect();
        let q_done = qpc();
        println!(
            "{{\"q\":{},\"q_done\":{},\"clip\":true,\"seq\":{},\"owner_hwnd\":{},\"owner_class\":\"{}\",\"owner_pid\":{},\"owner_image\":\"{}\",\"opened\":{},\"open_tries\":{},\"formats\":[{}],\"exclude_monitor\":{},\"can_include_history\":{},\"can_upload_cloud\":{}}}",
            q, q_done, seq, owner as usize, esc(&String::from_utf16_lossy(&cls[..cn as usize])), pid,
            if pid != 0 { esc(&image_of(pid)) } else { String::new() }, opened, open_tries, flist.join(","),
            has("ExcludeClipboardContentFromMonitorProcessing"), has("CanIncludeInClipboardHistory"), has("CanUploadToCloudClipboard")
        );
        std::io::stdout().flush().ok();
        return 0;
    }
    DefWindowProcW(h, m, wp, lp)
}

fn clip() {
    unsafe {
        let hinst = GetModuleHandleW(std::ptr::null());
        let name = wide("fswatch-clip");
        let wc = WNDCLASSW {
            style: 0,
            lpfnWndProc: Some(wndproc),
            cbClsExtra: 0,
            cbWndExtra: 0,
            hInstance: hinst,
            hIcon: std::ptr::null_mut(),
            hCursor: std::ptr::null_mut(),
            hbrBackground: std::ptr::null_mut(),
            lpszMenuName: std::ptr::null(),
            lpszClassName: name.as_ptr(),
        };
        RegisterClassW(&wc);
        let h = CreateWindowExW(0, name.as_ptr(), name.as_ptr(), 0, 0, 0, 0, 0, HWND_MESSAGE, std::ptr::null_mut(), hinst, std::ptr::null());
        let ok = AddClipboardFormatListener(h) != 0;
        println!("{{\"q\":{},\"qpf\":{},\"ready\":true,\"listener\":{},\"seq\":{}}}", qpc(), qpf(), ok, GetClipboardSequenceNumber());
        std::io::stdout().flush().ok();
        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, std::ptr::null_mut(), 0, 0) > 0 {
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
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
