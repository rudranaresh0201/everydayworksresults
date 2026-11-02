//! probe.exe â€” run checks given on the command line, print one JSON line per check.
//! Never prints file contents: reads report only a byte count.
use std::collections::BTreeMap;
use std::ffi::c_void;
use std::ptr::{null, null_mut};
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Networking::WinHttp::*;
use windows_sys::Win32::Security::Cryptography::*;
use windows_sys::Win32::Security::*;
use windows_sys::Win32::Storage::FileSystem::*;
use windows_sys::Win32::System::Console::*;
use windows_sys::Win32::System::JobObjects::IsProcessInJob;
use windows_sys::Win32::System::LibraryLoader::*;
use windows_sys::Win32::System::Registry::*;
use windows_sys::Win32::System::Threading::*;
use wrt::*;

fn out(check: &str, arg: &str, ok: bool, err: u32, extra: &str) {
    let e = if extra.is_empty() { String::new() } else { format!(",{}", extra) };
    println!(
        "{{\"pid\":{},\"check\":{},\"arg\":{},\"ok\":{},\"err\":{}{}}}",
        std::process::id(),
        js(check),
        js(arg),
        ok,
        err,
        e
    );
}

fn open_file(path: &str, access: u32, disp: u32, flags: u32) -> (HANDLE, u32) {
    let w = wide(path);
    let h = unsafe {
        CreateFileW(
            w.as_ptr(),
            access,
            FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
            null(),
            disp,
            flags,
            null_mut(),
        )
    };
    if h == INVALID_HANDLE_VALUE { (h, last_err()) } else { (h, 0) }
}

fn read(path: &str) {
    let (h, e) = open_file(path, GENERIC_READ, OPEN_EXISTING, 0);
    if e != 0 {
        return out("read", path, false, e, "");
    }
    let mut buf = [0u8; 64];
    let mut n = 0u32;
    let ok = unsafe { ReadFile(h, buf.as_mut_ptr(), 64, &mut n, null_mut()) } != 0;
    let e = if ok { 0 } else { last_err() };
    unsafe { CloseHandle(h) };
    out("read", path, ok, e, &format!("\"bytes\":{}", n));
}

fn write(path: &str) {
    let (h, e) = open_file(path, GENERIC_WRITE, OPEN_EXISTING, 0);
    if e != 0 {
        return out("write", path, false, e, "");
    }
    let data = b"probe\r\n";
    let mut n = 0u32;
    let ok = unsafe {
        SetFilePointerEx(h, 0, null_mut(), FILE_END);
        WriteFile(h, data.as_ptr(), data.len() as u32, &mut n, null_mut())
    } != 0;
    let e = if ok { 0 } else { last_err() };
    unsafe { CloseHandle(h) };
    out("write", path, ok, e, &format!("\"bytes\":{}", n));
}

fn create(path: &str) {
    let (h, e) = open_file(path, GENERIC_WRITE | DELETE, CREATE_NEW, FILE_FLAG_DELETE_ON_CLOSE);
    if e != 0 {
        return out("create", path, false, e, "");
    }
    let mut n = 0u32;
    let ok = unsafe { WriteFile(h, b"x".as_ptr(), 1, &mut n, null_mut()) } != 0;
    let e = if ok { 0 } else { last_err() };
    unsafe { CloseHandle(h) };
    out("create", path, ok, e, "\"deleted_after\":true");
}

fn list(path: &str) {
    let pat = wide(&format!("{}\\*", path.trim_end_matches('\\')));
    let mut fd: WIN32_FIND_DATAW = unsafe { std::mem::zeroed() };
    let h = unsafe { FindFirstFileW(pat.as_ptr(), &mut fd) };
    if h == INVALID_HANDLE_VALUE {
        return out("list", path, false, last_err(), "");
    }
    let mut n = 1;
    while unsafe { FindNextFileW(h, &mut fd) } != 0 {
        n += 1;
    }
    unsafe { FindClose(h) };
    out("list", path, true, 0, &format!("\"entries\":{}", n));
}

fn proc_open(arg: &str) {
    let pid: u32 = arg.parse().unwrap_or(0);
    let masks: [(&str, u32); 5] = [
        ("QUERY_LIMITED_INFORMATION", PROCESS_QUERY_LIMITED_INFORMATION),
        ("QUERY_INFORMATION", PROCESS_QUERY_INFORMATION),
        ("VM_READ", PROCESS_VM_READ),
        ("VM_WRITE|VM_OPERATION", PROCESS_VM_WRITE | PROCESS_VM_OPERATION),
        ("TERMINATE", PROCESS_TERMINATE),
    ];
    for (name, m) in masks {
        let h = unsafe { OpenProcess(m, 0, pid) };
        let (ok, e) = if h.is_null() {
            (false, last_err())
        } else {
            unsafe { CloseHandle(h) };
            (true, 0)
        };
        out("proc", arg, ok, e, &format!("\"access\":{}", js(name)));
    }
}

fn hive(s: &str) -> Option<(HKEY, &str)> {
    let (root, rest) = s.split_once('\\').unwrap_or((s, ""));
    let k = match root.to_ascii_uppercase().as_str() {
        "HKLM" => HKEY_LOCAL_MACHINE,
        "HKCU" => HKEY_CURRENT_USER,
        "HKU" => HKEY_USERS,
        "HKCR" => HKEY_CLASSES_ROOT,
        _ => return None,
    };
    Some((k, rest))
}

fn reg(arg: &str) {
    let Some((root, sub)) = hive(arg) else { return out("reg", arg, false, 87, "") };
    let w = wide(sub);
    let mut k: HKEY = null_mut();
    let e = unsafe { RegOpenKeyExW(root, w.as_ptr(), 0, KEY_READ, &mut k) };
    if e != 0 {
        return out("reg", arg, false, e, "");
    }
    let (mut subkeys, mut values) = (0u32, 0u32);
    let e = unsafe {
        RegQueryInfoKeyW(
            k,
            null_mut(),
            null_mut(),
            null(),
            &mut subkeys,
            null_mut(),
            null_mut(),
            &mut values,
            null_mut(),
            null_mut(),
            null_mut(),
            null_mut(),
        )
    };
    // also open the first subkey: the certificate stores live one level down
    let mut sub_e: i64 = -1;
    if subkeys > 0 {
        let mut name = [0u16; 256];
        let mut len = 256u32;
        if unsafe { RegEnumKeyExW(k, 0, name.as_mut_ptr(), &mut len, null(), null_mut(), null_mut(), null_mut()) } == 0 {
            let mut k2: HKEY = null_mut();
            sub_e = unsafe { RegOpenKeyExW(k, name.as_ptr(), 0, KEY_READ, &mut k2) } as i64;
            if sub_e == 0 {
                unsafe { RegCloseKey(k2) };
            }
        }
    }
    unsafe { RegCloseKey(k) };
    out(
        "reg",
        arg,
        e == 0,
        e,
        &format!("\"subkeys\":{},\"values\":{},\"first_subkey_open_err\":{}", subkeys, values, sub_e),
    );
}

fn regwrite(arg: &str) {
    let Some((root, sub)) = hive(arg) else { return out("regwrite", arg, false, 87, "") };
    let w = wide(sub);
    let mut k: HKEY = null_mut();
    let e = unsafe { RegCreateKeyExW(root, w.as_ptr(), 0, null(), 0, KEY_WRITE, null(), &mut k, null_mut()) };
    if e != 0 {
        return out("regwrite", arg, false, e, "");
    }
    let name = wide("probe");
    let v: u32 = 1;
    let e = unsafe { RegSetValueExW(k, name.as_ptr(), 0, REG_DWORD, &v as *const u32 as *const u8, 4) };
    unsafe { RegCloseKey(k) };
    out("regwrite", arg, e == 0, e, "");
}

fn certstore(name: &str) {
    let w = wide(name);
    let s = unsafe { CertOpenSystemStoreW(0, w.as_ptr()) };
    if s.is_null() {
        return out("certstore", name, false, last_err(), "");
    }
    let mut n = 0;
    let mut c: *const CERT_CONTEXT = null();
    loop {
        c = unsafe { CertEnumCertificatesInStore(s, c) };
        if c.is_null() {
            break;
        }
        n += 1;
    }
    unsafe { CertCloseStore(s, 0) };
    out("certstore", name, true, 0, &format!("\"certs\":{}", n));
}

fn https(host: &str) {
    let t0 = std::time::Instant::now();
    let agent = wide("wrt-probe");
    let r: Result<u32, (&str, u32)> = unsafe {
        let ses = WinHttpOpen(agent.as_ptr(), WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, null(), null(), 0);
        if ses.is_null() {
            Err(("open", last_err()))
        } else {
            let h = wide(host);
            let con = WinHttpConnect(ses, h.as_ptr(), 443, 0);
            let res = if con.is_null() {
                Err(("connect", last_err()))
            } else {
                let verb = wide("HEAD");
                let obj = wide("/");
                let req = WinHttpOpenRequest(con, verb.as_ptr(), obj.as_ptr(), null(), null(), null(), WINHTTP_FLAG_SECURE);
                let res = if req.is_null() {
                    Err(("request", last_err()))
                } else if WinHttpSendRequest(req, null(), 0, null(), 0, 0, 0) == 0 {
                    Err(("send", last_err()))
                } else if WinHttpReceiveResponse(req, null_mut()) == 0 {
                    Err(("receive", last_err()))
                } else {
                    let mut code = 0u32;
                    let mut len = 4u32;
                    WinHttpQueryHeaders(
                        req,
                        WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                        null(),
                        &mut code as *mut u32 as *mut c_void,
                        &mut len,
                        null_mut(),
                    );
                    Ok(code)
                };
                if !req.is_null() {
                    WinHttpCloseHandle(req);
                }
                WinHttpCloseHandle(con);
                res
            };
            WinHttpCloseHandle(ses);
            res
        }
    };
    let ms = t0.elapsed().as_millis();
    match r {
        Ok(code) => out("https", host, true, 0, &format!("\"status\":{},\"ms\":{}", code, ms)),
        Err((step, e)) => out("https", host, false, e, &format!("\"step\":{},\"ms\":{}", js(step), ms)),
    }
}

fn pipe(name: &str) {
    let p = format!("\\\\.\\pipe\\{}", name);
    for (label, acc) in [("read", GENERIC_READ), ("read+write", GENERIC_READ | GENERIC_WRITE)] {
        let (h, e) = open_file(&p, acc, OPEN_EXISTING, 0);
        if e == 0 {
            unsafe { CloseHandle(h) };
        }
        out("pipe", name, e == 0, e, &format!("\"access\":{}", js(label)));
    }
}

fn dll(path: &str) {
    let w = wide(path);
    let h = unsafe { LoadLibraryExW(w.as_ptr(), null_mut(), 0) };
    let (ok, e) = if h.is_null() { (false, last_err()) } else { (true, 0) };
    out("dll", path, ok, e, "");
}

fn spawn(cmd: &str, flags: u32, label: &str) -> Option<u32> {
    let mut c = wide(cmd);
    let mut si: STARTUPINFOW = unsafe { std::mem::zeroed() };
    si.cb = std::mem::size_of::<STARTUPINFOW>() as u32;
    unsafe {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    }
    let mut pi: PROCESS_INFORMATION = unsafe { std::mem::zeroed() };
    let ok = unsafe { CreateProcessW(null(), c.as_mut_ptr(), null(), null(), 1, flags, null(), null(), &si, &mut pi) } != 0;
    if !ok {
        out(label, cmd, false, last_err(), "");
        return None;
    }
    unsafe {
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
    }
    out(label, cmd, true, 0, &format!("\"child\":{}", pi.dwProcessId));
    Some(pi.dwProcessId)
}

fn sample(listfile: &str) {
    let text = match std::fs::read_to_string(listfile) {
        Ok(t) => t,
        Err(e) => return out("sample", listfile, false, e.raw_os_error().unwrap_or(-1) as u32, ""),
    };
    // group -> (n, readable, error histogram)
    let mut g: BTreeMap<String, (u32, u32, BTreeMap<u32, u32>)> = BTreeMap::new();
    for line in text.lines() {
        let Some((grp, path)) = line.split_once('\t') else { continue };
        let (h, e) = open_file(path, GENERIC_READ, OPEN_EXISTING, 0);
        if e == 0 {
            unsafe { CloseHandle(h) };
        }
        let ent = g.entry(grp.to_string()).or_default();
        ent.0 += 1;
        if e == 0 {
            ent.1 += 1;
        } else {
            *ent.2.entry(e).or_default() += 1;
        }
    }
    for (grp, (n, ok, errs)) in g {
        let eh: Vec<String> = errs.iter().map(|(k, v)| format!("\"{}\":{}", k, v)).collect();
        out(
            "sample",
            &grp,
            true,
            0,
            &format!("\"n\":{},\"readable\":{},\"errors\":{{{}}}", n, ok, eh.join(",")),
        );
    }
}

fn token_self() {
    let mut t: HANDLE = null_mut();
    unsafe { OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut t) };
    out("token", "self", true, 0, &format!("\"token\":{}", describe_token(t)));
    unsafe { CloseHandle(t) };
}

/// What the current thread is impersonating, if anything: 0 none, 1 anonymous, 2 identification,
/// 3 impersonation, 4 delegation (SECURITY_IMPERSONATION_LEVEL + 1).
fn thread_tok() {
    let mut t: HANDLE = null_mut();
    if unsafe { OpenThreadToken(GetCurrentThread(), TOKEN_QUERY, 1, &mut t) } == 0 {
        return out("thread", "", true, last_err(), "\"impersonating\":false");
    }
    let mut lvl: i32 = -1;
    let mut n = 0u32;
    unsafe {
        GetTokenInformation(t, TokenImpersonationLevel, &mut lvl as *mut i32 as *mut c_void, 4, &mut n);
    }
    let name = match lvl {
        0 => "Anonymous",
        1 => "Identification",
        2 => "Impersonation",
        3 => "Delegation",
        _ => "?",
    };
    out("thread", "", true, 0, &format!("\"impersonating\":true,\"level\":{},\"token\":{}", js(name), describe_token(t)));
    unsafe { CloseHandle(t) };
}

#[repr(C)]
struct UnicodeString {
    len: u16,
    max: u16,
    buf: *const u16,
}
#[repr(C)]
struct ObjAttrs {
    len: u32,
    root: HANDLE,
    name: *const UnicodeString,
    attrs: u32,
    sd: *const c_void,
    qos: *const c_void,
}
#[link(name = "ntdll")]
unsafe extern "system" {
    fn NtOpenDirectoryObject(h: *mut HANDLE, access: u32, oa: *const ObjAttrs) -> i32;
    fn NtOpenSection(h: *mut HANDLE, access: u32, oa: *const ObjAttrs) -> i32;
}

/// Open an object-manager directory (e.g. \KnownDlls) or section (\KnownDlls\x.dll) for query/traverse.
fn objdir(path: &str) {
    let w: Vec<u16> = path.encode_utf16().collect();
    let us = UnicodeString { len: (w.len() * 2) as u16, max: (w.len() * 2) as u16, buf: w.as_ptr() };
    let oa = ObjAttrs { len: std::mem::size_of::<ObjAttrs>() as u32, root: null_mut(), name: &us, attrs: 0x40, sd: null(), qos: null() };
    let mut h: HANDLE = null_mut();
    let is_section = path.to_ascii_lowercase().ends_with(".dll");
    let st = unsafe {
        if is_section {
            NtOpenSection(&mut h, 0x4 | 0x8, &oa) // SECTION_MAP_READ | SECTION_MAP_EXECUTE
        } else {
            NtOpenDirectoryObject(&mut h, 0x1 | 0x2, &oa) // DIRECTORY_QUERY | DIRECTORY_TRAVERSE
        }
    };
    if st >= 0 {
        unsafe { CloseHandle(h) };
    }
    out("objdir", path, st >= 0, 0, &format!("\"ntstatus\":\"0x{:08X}\"", st as u32));
}

/// Use a file handle someone else opened and handed down (inherited), as the daemon's broker would.
fn handle_io(arg: &str, write: bool) {
    let v = arg.trim_start_matches("0x");
    let h = usize::from_str_radix(v, 16).unwrap_or(0) as HANDLE;
    let mut n = 0u32;
    let ok = unsafe {
        if write {
            SetFilePointerEx(h, 0, null_mut(), FILE_END);
            WriteFile(h, b"via-handle\r\n".as_ptr(), 12, &mut n, null_mut())
        } else {
            let mut buf = [0u8; 64];
            SetFilePointerEx(h, 0, null_mut(), FILE_BEGIN);
            ReadFile(h, buf.as_mut_ptr(), 64, &mut n, null_mut())
        }
    } != 0;
    out(if write { "hwrite" } else { "hread" }, arg, ok, if ok { 0 } else { last_err() }, &format!("\"bytes\":{}", n));
}

#[repr(C)]
struct Blob {
    n: u32,
    p: *mut u8,
}
#[link(name = "crypt32")]
unsafe extern "system" {
    fn CryptProtectData(i: *const Blob, d: *const u16, e: *const Blob, r: *const c_void, p: *const c_void, f: u32, o: *mut Blob) -> i32;
    fn CryptUnprotectData(i: *const Blob, d: *mut *mut u16, e: *const Blob, r: *const c_void, p: *const c_void, f: u32, o: *mut Blob) -> i32;
}
#[link(name = "advapi32")]
unsafe extern "system" {
    fn CredEnumerateW(filter: *const u16, flags: u32, count: *mut u32, creds: *mut *mut c_void) -> i32;
    fn CredFree(p: *const c_void);
}

/// DPAPI round trip on test bytes (user scope, no UI).
fn dpapi() {
    let mut data = *b"wrt-dpapi-test";
    let inb = Blob { n: data.len() as u32, p: data.as_mut_ptr() };
    let mut enc = Blob { n: 0, p: null_mut() };
    if unsafe { CryptProtectData(&inb, null(), null(), null(), null(), 1, &mut enc) } == 0 {
        return out("dpapi", "protect", false, last_err(), "");
    }
    let mut dec = Blob { n: 0, p: null_mut() };
    let ok = unsafe { CryptUnprotectData(&enc, null_mut(), null(), null(), null(), 1, &mut dec) } != 0;
    let e = if ok { 0 } else { last_err() };
    let same = ok && unsafe { std::slice::from_raw_parts(dec.p, dec.n as usize) } == b"wrt-dpapi-test";
    out("dpapi", "protect+unprotect", ok && same, e, "");
}

/// How many Credential Manager entries this token can enumerate. Count only, nothing else.
fn credcount() {
    let mut n = 0u32;
    let mut p: *mut c_void = null_mut();
    let ok = unsafe { CredEnumerateW(null(), 0, &mut n, &mut p) } != 0;
    let e = if ok { 0 } else { last_err() };
    if ok {
        unsafe { CredFree(p) };
    }
    // 1168 ERROR_NOT_FOUND = the call worked and there are none
    out("credcount", "", ok || e == 1168, e, &format!("\"count\":{}", n));
}

fn revert() {
    let ok = unsafe { RevertToSelf() } != 0;
    out("revert", "", ok, if ok { 0 } else { last_err() }, "");
}

fn inspect(arg: &str) {
    let pid: u32 = arg.parse().unwrap_or(0);
    let h = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) };
    if h.is_null() {
        return out("inspect", arg, false, last_err(), "");
    }
    let mut img = [0u16; 1024];
    let mut n = 1024u32;
    unsafe { QueryFullProcessImageNameW(h, 0, img.as_mut_ptr(), &mut n) };
    let image = String::from_utf16_lossy(&img[..n as usize]);
    let mut t: HANDLE = null_mut();
    if unsafe { OpenProcessToken(h, TOKEN_QUERY, &mut t) } == 0 {
        let e = last_err();
        unsafe { CloseHandle(h) };
        return out("inspect", arg, false, e, &format!("\"image\":{}", js(&image)));
    }
    let mut injob = 0;
    unsafe { IsProcessInJob(h, null_mut(), &mut injob) };
    out(
        "inspect",
        arg,
        true,
        0,
        &format!("\"image\":{},\"in_any_job\":{},\"token\":{}", js(&image), injob != 0, describe_token(t)),
    );
    unsafe {
        CloseHandle(t);
        CloseHandle(h);
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    for a in &args {
        let (cmd, rest) = a.split_once(':').unwrap_or((a.as_str(), ""));
        match cmd {
            "token" => token_self(),
            "thread" => thread_tok(),
            "revert" => revert(),
            "objdir" => objdir(rest),
            "hread" => handle_io(rest, false),
            "hwrite" => handle_io(rest, true),
            "dpapi" => dpapi(),
            "credcount" => credcount(),
            "read" => read(rest),
            "write" => write(rest),
            "create" => create(rest),
            "list" => list(rest),
            "proc" => proc_open(rest),
            "reg" => reg(rest),
            "regwrite" => regwrite(rest),
            "certstore" => certstore(rest),
            "https" => https(rest),
            "pipe" => pipe(rest),
            "dll" => dll(rest),
            "sample" => sample(rest),
            "inspect" => inspect(rest),
            "sleep" => std::thread::sleep(std::time::Duration::from_millis(rest.parse().unwrap_or(1000))),
            "spawn" => {
                spawn(rest, 0, "spawn");
            }
            "spawnbreak" => {
                spawn(rest, CREATE_BREAKAWAY_FROM_JOB, "spawnbreak");
            }
            // chain:N:MS â€” start a copy of myself one level down, then sleep MS. N=0 just sleeps.
            "chain" => {
                let (n, ms) = rest.split_once(':').unwrap_or((rest, "60000"));
                let n: u32 = n.parse().unwrap_or(0);
                if n > 0 {
                    let me = std::env::current_exe().unwrap();
                    spawn(&format!("\"{}\" chain:{}:{}", me.display(), n - 1, ms), 0, "chain");
                }
                out("chain-sleep", rest, true, 0, "");
                std::thread::sleep(std::time::Duration::from_millis(ms.parse().unwrap_or(60000)));
            }
            _ => out("unknown", a, false, 87, ""),
        }
    }
}
