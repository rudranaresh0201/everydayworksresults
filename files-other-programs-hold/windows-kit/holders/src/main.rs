//! holders — the Windows holder probe for files-other-programs-hold (Task 2).
//!
//!   holders.exe probe <path> [--no-share]       one JSON line: holders, share check, markers, file facts
//!   holders.exe loop  <path> <every_ms> <secs>  the probe (without the share check) every N ms
//!   holders.exe cost  <path> <n>                n Restart Manager lookups, timing only
//!   holders.exe idle                            does nothing until stdin closes (to raise the process count)
//!
//! Holders: Restart Manager (RmStartSession, RmRegisterResources, RmGetList), as the spec says.
//! Each holder: pid, strAppName, ApplicationType (1 MainWindow, 2 OtherWindow, 3 Service, 4 Explorer,
//! 5 Console, 1000 Critical, 0 Unknown), service short name, image file name (base name only).
//! "counts" = the spec's filter: ApplicationType is RmMainWindow or RmOtherWindow.
//! Share check: CreateFileW(GENERIC_READ|GENERIC_WRITE, share all, OPEN_EXISTING), error code if it fails.
//! It opens the file for writing but writes nothing, and closes it at once.
//! Markers: every name in the folder starting with "~$" or ".~lock.", and which of the three expected
//! forms exist (~$name, ~$ + name without its first two characters, .~lock.name#).
//! File facts: size, last-write time (FILETIME, 100 ns), file index (the NTFS "inode"), attributes
//! including the cloud placeholder bits.
//! Every part is timed in microseconds.
use std::os::windows::ffi::OsStrExt;
use std::path::Path;
use std::time::Instant;
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Storage::FileSystem::*;
use windows_sys::Win32::System::RestartManager::*;
use windows_sys::Win32::System::Threading::*;

fn wide(s: &str) -> Vec<u16> {
    std::ffi::OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
}
fn from_wide(b: &[u16]) -> String {
    let n = b.iter().position(|&c| c == 0).unwrap_or(b.len());
    String::from_utf16_lossy(&b[..n])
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

struct Holder {
    pid: u32,
    app: String,
    service: String,
    kind: i32,
    image: String,
}

fn image_name(pid: u32) -> String {
    unsafe {
        let h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if h.is_null() {
            return format!("<no access: {}>", GetLastError());
        }
        let mut buf = [0u16; 1024];
        let mut n = buf.len() as u32;
        let ok = QueryFullProcessImageNameW(h, PROCESS_NAME_WIN32, buf.as_mut_ptr(), &mut n);
        CloseHandle(h);
        if ok == 0 {
            return "<unknown>".into();
        }
        let full = String::from_utf16_lossy(&buf[..n as usize]);
        full.rsplit('\\').next().unwrap_or("").to_string()
    }
}

/// Returns (holders, error code, microseconds)
fn rm_holders(path: &str, names: bool) -> (Vec<Holder>, u32, u128) {
    let t = Instant::now();
    let mut out = Vec::new();
    unsafe {
        let mut sess: u32 = 0;
        let mut key = [0u16; (CCH_RM_SESSION_KEY + 1) as usize];
        let e = RmStartSession(&mut sess, 0, key.as_mut_ptr());
        if e != 0 {
            return (out, e, t.elapsed().as_micros());
        }
        let w = wide(path);
        let files = [w.as_ptr()];
        let mut e = RmRegisterResources(sess, 1, files.as_ptr(), 0, std::ptr::null(), 0, std::ptr::null());
        if e == 0 {
            let mut need: u32 = 0;
            let mut have: u32 = 0;
            let mut reasons: u32 = 0;
            let mut buf: Vec<RM_PROCESS_INFO> = Vec::new();
            e = RmGetList(sess, &mut need, &mut have, std::ptr::null_mut(), &mut reasons);
            if e == ERROR_MORE_DATA {
                buf.resize_with(need as usize + 4, || std::mem::zeroed());
                have = buf.len() as u32;
                e = RmGetList(sess, &mut need, &mut have, buf.as_mut_ptr(), &mut reasons);
                if e == 0 {
                    for p in &buf[..have as usize] {
                        let pid = p.Process.dwProcessId;
                        out.push(Holder {
                            pid,
                            app: from_wide(&p.strAppName),
                            service: from_wide(&p.strServiceShortName),
                            kind: p.ApplicationType,
                            image: if names { image_name(pid) } else { String::new() },
                        });
                    }
                }
            }
        }
        RmEndSession(sess);
        (out, e, t.elapsed().as_micros())
    }
}

fn share_check(path: &str) -> (bool, u32, u128) {
    let t = Instant::now();
    let w = wide(path);
    unsafe {
        let h = CreateFileW(
            w.as_ptr(),
            GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            std::ptr::null(),
            OPEN_EXISTING,
            0,
            std::ptr::null_mut(),
        );
        if h == INVALID_HANDLE_VALUE {
            let e = GetLastError();
            (false, e, t.elapsed().as_micros())
        } else {
            CloseHandle(h);
            (true, 0, t.elapsed().as_micros())
        }
    }
}

fn file_facts(path: &str) -> String {
    let w = wide(path);
    unsafe {
        let attrs = GetFileAttributesW(w.as_ptr());
        // FILE_READ_ATTRIBUTES with full sharing: does not conflict with anyone, does not recall a placeholder
        let h = CreateFileW(w.as_ptr(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, std::ptr::null(), OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, std::ptr::null_mut());
        if h == INVALID_HANDLE_VALUE {
            return format!("\"exists\":false,\"attrs\":{},\"open_err\":{}", attrs, GetLastError());
        }
        let mut i: BY_HANDLE_FILE_INFORMATION = std::mem::zeroed();
        let ok = GetFileInformationByHandle(h, &mut i);
        CloseHandle(h);
        if ok == 0 {
            return format!("\"exists\":true,\"attrs\":{},\"info_err\":{}", attrs, GetLastError());
        }
        let size = ((i.nFileSizeHigh as u64) << 32) | i.nFileSizeLow as u64;
        let mtime = ((i.ftLastWriteTime.dwHighDateTime as u64) << 32) | i.ftLastWriteTime.dwLowDateTime as u64;
        let ctime = ((i.ftCreationTime.dwHighDateTime as u64) << 32) | i.ftCreationTime.dwLowDateTime as u64;
        let index = ((i.nFileIndexHigh as u64) << 32) | i.nFileIndexLow as u64;
        format!(
            "\"exists\":true,\"size\":{},\"mtime_ft\":{},\"ctime_ft\":{},\"file_index\":{},\"links\":{},\"attrs\":{},\"recall_on_open\":{},\"recall_on_data_access\":{},\"offline\":{},\"pinned\":{},\"unpinned\":{}",
            size, mtime, ctime, index, i.nNumberOfLinks, attrs,
            attrs & FILE_ATTRIBUTE_RECALL_ON_OPEN != 0,
            attrs & FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS != 0,
            attrs & FILE_ATTRIBUTE_OFFLINE != 0,
            attrs & FILE_ATTRIBUTE_PINNED != 0,
            attrs & FILE_ATTRIBUTE_UNPINNED != 0
        )
    }
}

fn markers(path: &str) -> (String, u128) {
    let t = Instant::now();
    let p = Path::new(path);
    let dir = p.parent().unwrap_or(Path::new("."));
    let name = p.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    let short: String = name.chars().skip(2).collect();
    let expected = [format!("~${}", name), format!("~${}", short), format!(".~lock.{}#", name)];
    let mut seen = Vec::new();
    if let Ok(rd) = std::fs::read_dir(dir) {
        for e in rd.flatten() {
            let n = e.file_name().to_string_lossy().to_string();
            if n.starts_with("~$") || n.starts_with(".~lock.") {
                seen.push(n);
            }
        }
    }
    seen.sort();
    let flags: Vec<String> = expected.iter().map(|x| format!("\"{}\":{}", esc(x), seen.contains(x))).collect();
    let all: Vec<String> = seen.iter().map(|x| format!("\"{}\"", esc(x))).collect();
    (format!("\"markers_expected\":{{{}}},\"markers_in_folder\":[{}]", flags.join(","), all.join(",")), t.elapsed().as_micros())
}

fn holders_json(h: &[Holder]) -> String {
    let v: Vec<String> = h
        .iter()
        .map(|x| {
            format!(
                "{{\"pid\":{},\"app\":\"{}\",\"service\":\"{}\",\"type\":{},\"image\":\"{}\",\"counts\":{}}}",
                x.pid, esc(&x.app), esc(&x.service), x.kind, esc(&x.image), x.kind == RmMainWindow || x.kind == RmOtherWindow
            )
        })
        .collect();
    format!("[{}]", v.join(","))
}

fn probe(path: &str, share: bool) -> String {
    let t = Instant::now();
    let (h, e, rm_us) = rm_holders(path, true);
    let (sh, sh_us) = if share {
        let (ok, err, us) = share_check(path);
        (format!("\"share_open_ok\":{},\"share_err\":{}", ok, err), us)
    } else {
        ("\"share_open_ok\":null".to_string(), 0)
    };
    let (mk, mk_us) = markers(path);
    let facts = file_facts(path);
    format!(
        "{{\"unix_ms\":{},\"path\":\"{}\",\"rm_err\":{},\"holders\":{},{},{},{},\"us\":{{\"rm\":{},\"share\":{},\"markers\":{},\"total\":{}}}}}",
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_millis(),
        esc(path), e, holders_json(&h), sh, mk, facts, rm_us, sh_us, mk_us, t.elapsed().as_micros()
    )
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    match a.get(1).map(|s| s.as_str()) {
        Some("probe") => println!("{}", probe(&a[2], !a.iter().any(|x| x == "--no-share"))),
        Some("loop") => {
            let every: u64 = a[3].parse().unwrap();
            let secs: u64 = a[4].parse().unwrap();
            let end = Instant::now() + std::time::Duration::from_secs(secs);
            while Instant::now() < end {
                let t = Instant::now();
                println!("{}", probe(&a[2], false));
                let spent = t.elapsed();
                if spent < std::time::Duration::from_millis(every) {
                    std::thread::sleep(std::time::Duration::from_millis(every) - spent);
                }
            }
        }
        Some("cost") => {
            let n: usize = a[3].parse().unwrap();
            let mut v: Vec<u128> = (0..n).map(|_| rm_holders(&a[2], false).2).collect();
            v.sort_unstable();
            let pick = |p: f64| v[((v.len() - 1) as f64 * p).round() as usize];
            println!(
                "{{\"n\":{},\"median_us\":{},\"p10_us\":{},\"p90_us\":{},\"max_us\":{}}}",
                n, pick(0.5), pick(0.1), pick(0.9), v[v.len() - 1]
            );
        }
        Some("idle") => {
            let mut s = String::new();
            let _ = std::io::stdin().read_line(&mut s);
        }
        _ => eprintln!("usage: holders.exe probe|loop|cost|idle ..."),
    }
}
