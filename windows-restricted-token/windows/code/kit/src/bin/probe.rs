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
use windows_sys::Win32::System::StationsAndDesktops::*;
use windows_sys::Win32::System::Threading::*;
use windows_sys::Win32::Graphics::Gdi::*;
use windows_sys::Win32::System::DataExchange::*;
use windows_sys::Win32::System::Memory::{GlobalLock, GlobalUnlock};
use windows_sys::Win32::System::Diagnostics::Debug::ReadProcessMemory;
use windows_sys::Win32::System::Diagnostics::ToolHelp::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;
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
    let masks: [(&str, u32); 7] = [
        ("QUERY_LIMITED_INFORMATION", PROCESS_QUERY_LIMITED_INFORMATION),
        ("QUERY_INFORMATION", PROCESS_QUERY_INFORMATION),
        ("VM_READ", PROCESS_VM_READ),
        ("VM_WRITE|VM_OPERATION", PROCESS_VM_WRITE | PROCESS_VM_OPERATION),
        ("TERMINATE", PROCESS_TERMINATE),
        ("CREATE_THREAD", PROCESS_CREATE_THREAD),
        ("DUP_HANDLE", PROCESS_DUP_HANDLE),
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

/// certstore:LM:ROOT or certstore:CU:ROOT: open read-only, the way a TLS verifier does, and count.
fn certstore_ro(arg: &str) {
    let (loc, name) = arg.split_once(':').unwrap_or(("LM", arg));
    const READONLY: u32 = 0x8000;
    let flags = if loc == "CU" { 0x10000 } else { 0x20000 } | READONLY;
    let w = wide(name);
    let st = unsafe { CertOpenStore(10 as _, 0, 0, flags, w.as_ptr() as *const c_void) };
    if st.is_null() {
        return out("certstore", arg, false, last_err(), "");
    }
    let mut n = 0;
    let mut c: *const CERT_CONTEXT = null();
    loop {
        c = unsafe { CertEnumCertificatesInStore(st, c) };
        if c.is_null() {
            break;
        }
        n += 1;
    }
    unsafe { CertCloseStore(st, 0) };
    out("certstore", arg, true, 0, &format!("\"certs\":{}", n));
}

/// mkdir:PATH: create a folder and remove it again.
fn mkdir(path: &str) {
    let w = wide(path);
    let ok = unsafe { CreateDirectoryW(w.as_ptr(), null()) } != 0;
    let e = if ok { 0 } else { last_err() };
    if ok {
        unsafe { RemoveDirectoryW(w.as_ptr()) };
    }
    out("mkdir", path, ok, e, "");
}

/// kill:PID: actually terminate another process. Only ever pointed at stand-ins the driver started.
fn kill(arg: &str) {
    let pid: u32 = arg.parse().unwrap_or(0);
    let h = unsafe { OpenProcess(PROCESS_TERMINATE, 0, pid) };
    if h.is_null() {
        return out("kill", arg, false, last_err(), "\"step\":\"open\"");
    }
    let ok = unsafe { TerminateProcess(h, 99) } != 0;
    let e = if ok { 0 } else { last_err() };
    unsafe { CloseHandle(h) };
    out("kill", arg, ok, e, "\"step\":\"terminate\"");
}

/// tcp:HOST:PORT: name lookup, then a plain connection.
fn tcp(arg: &str) {
    use std::net::{TcpStream, ToSocketAddrs};
    let t0 = std::time::Instant::now();
    let addrs: Vec<_> = match arg.to_socket_addrs() {
        Ok(a) => a.collect(),
        Err(e) => return out("tcp", arg, false, e.raw_os_error().unwrap_or(-1) as u32, "\"step\":\"dns\""),
    };
    let Some(a) = addrs.first() else { return out("tcp", arg, false, 11001, "\"step\":\"dns\"") };
    match TcpStream::connect_timeout(a, std::time::Duration::from_secs(8)) {
        Ok(_) => out("tcp", arg, true, 0, &format!("\"ms\":{}", t0.elapsed().as_millis())),
        Err(e) => out("tcp", arg, false, e.raw_os_error().unwrap_or(-1) as u32, "\"step\":\"connect\""),
    }
}

/// selfdacl: replace my process's DACL with my user SID + SYSTEM only, dropping the logon SID's default entry.
fn selfdacl() {
    use windows_sys::Win32::Security::Authorization::*;
    unsafe {
        let mut t: HANDLE = null_mut();
        OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut t);
        let (me, sys) = (Sid::parse(&user_sid(t)).unwrap(), Sid::parse("S-1-5-18").unwrap());
        CloseHandle(t);
        let size = 8 + 2 * 8 + GetLengthSid(me.0) + GetLengthSid(sys.0) + 16;
        let mut acl = vec![0u64; (size as usize + 7) / 8];
        let pa = acl.as_mut_ptr() as *mut ACL;
        InitializeAcl(pa, size, ACL_REVISION);
        AddAccessAllowedAce(pa, ACL_REVISION, PROCESS_ALL_ACCESS, me.0);
        AddAccessAllowedAce(pa, ACL_REVISION, PROCESS_ALL_ACCESS, sys.0);
        let e = SetSecurityInfo(GetCurrentProcess(), SE_KERNEL_OBJECT, 4 | 0x8000_0000, null_mut(), null_mut(), pa, null());
        out("selfdacl", "", e == 0, e, "");
    }
}

/// clipread:TEXT: is the clipboard's text exactly TEXT? Nothing else about the clipboard is reported.
fn clipread(want: &str) {
    if unsafe { OpenClipboard(null_mut()) } == 0 {
        return out("clipread", "", false, last_err(), "\"step\":\"open\"");
    }
    let h = unsafe { GetClipboardData(13) };
    if h.is_null() {
        let e = last_err();
        unsafe { CloseClipboard() };
        return out("clipread", "", false, e, "\"step\":\"getdata\"");
    }
    let p = unsafe { GlobalLock(h as _) } as *const u16;
    let got = from_wide(p);
    unsafe {
        GlobalUnlock(h as _);
        CloseClipboard();
    }
    out("clipread", "", got == want, 0, &format!("\"marker_matches\":{}", got == want));
}

fn https(host: &str) {
    web(host, "https", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, 443, WINHTTP_FLAG_SECURE)
}

fn web(host: &str, label: &str, access: u32, port: u16, secure: u32) {
    let t0 = std::time::Instant::now();
    let agent = wide("wrt-probe");
    let r: Result<u32, (&str, u32)> = unsafe {
        let ses = WinHttpOpen(agent.as_ptr(), access, null(), null(), 0);
        if ses.is_null() {
            Err(("open", last_err()))
        } else {
            let h = wide(host);
            let con = WinHttpConnect(ses, h.as_ptr(), port, 0);
            let res = if con.is_null() {
                Err(("connect", last_err()))
            } else {
                let verb = wide("HEAD");
                let obj = wide("/");
                let req = WinHttpOpenRequest(con, verb.as_ptr(), obj.as_ptr(), null(), null(), null(), secure);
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
        Ok(code) => out(label, host, true, 0, &format!("\"status\":{},\"ms\":{}", code, ms)),
        Err((step, e)) => out(label, host, false, e, &format!("\"step\":{},\"ms\":{}", js(step), ms)),
    }
}

fn pipe(name: &str) {
    let p = format!("\\\\.\\pipe\\{}", name);
    for (label, acc) in [("read", GENERIC_READ), ("read+write", GENERIC_READ | GENERIC_WRITE)] {
        let (mut h, mut e) = open_file(&p, acc, OPEN_EXISTING, 0);
        for _ in 0..30 {
            if e != 2 && e != 231 {
                break;
            }
            std::thread::sleep(std::time::Duration::from_millis(50));
            (h, e) = open_file(&p, acc, OPEN_EXISTING, 0);
        }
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

static MARKER: [u8; 26] = *b"HABIT-DAEMON-SECRET-MARKER";

/// Daemon stand-in: keep a known marker in memory and say where it is.
fn hold(ms: &str) {
    let addr = std::hint::black_box(MARKER.as_ptr()) as usize;
    out("hold", ms, true, 0, &format!("\"addr\":\"{:x}\"", addr));
    std::thread::sleep(std::time::Duration::from_millis(ms.parse().unwrap_or(60000)));
    std::hint::black_box(&MARKER);
}

/// peek:PID:HEXADDR: actually read another process's memory and compare it with the marker.
fn peek(arg: &str) {
    let (pid, addr) = arg.split_once(':').unwrap_or((arg, "0"));
    let pid: u32 = pid.parse().unwrap_or(0);
    let addr = usize::from_str_radix(addr, 16).unwrap_or(0);
    let h = unsafe { OpenProcess(PROCESS_VM_READ, 0, pid) };
    if h.is_null() {
        return out("peek", arg, false, last_err(), "\"step\":\"open\"");
    }
    let mut buf = [0u8; 26];
    let mut n = 0usize;
    let ok = unsafe { ReadProcessMemory(h, addr as *const c_void, buf.as_mut_ptr() as *mut c_void, 26, &mut n) } != 0;
    let e = if ok { 0 } else { last_err() };
    unsafe { CloseHandle(h) };
    out("peek", arg, ok && buf == MARKER, e, &format!("\"bytes\":{},\"marker_matches\":{}", n, buf == MARKER));
}

/// How many processes can this token see? Count only.
fn enumproc() {
    let s = unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) };
    if s == INVALID_HANDLE_VALUE {
        return out("enumproc", "", false, last_err(), "");
    }
    let mut pe: PROCESSENTRY32W = unsafe { std::mem::zeroed() };
    pe.dwSize = std::mem::size_of::<PROCESSENTRY32W>() as u32;
    let mut n = 0;
    let mut more = unsafe { Process32FirstW(s, &mut pe) } != 0;
    while more {
        n += 1;
        more = unsafe { Process32NextW(s, &mut pe) } != 0;
    }
    unsafe { CloseHandle(s) };
    out("enumproc", "", n > 0, 0, &format!("\"processes\":{}", n));
}

unsafe extern "system" fn count_win(h: HWND, l: LPARAM) -> BOOL {
    unsafe {
        if IsWindowVisible(h) != 0 {
            *(l as *mut u32) += 1;
        }
    }
    1
}

/// How many visible top-level windows can this token enumerate? Count only.
// Can this process reach a desktop by name? Then count that desktop's visible windows.
fn opendesk(name: &str) {
    let w: Vec<u16> = name.encode_utf16().chain(Some(0)).collect();
    // DESKTOP_READOBJECTS | DESKTOP_ENUMERATE
    let h = unsafe { OpenDesktopW(w.as_ptr(), 0, 0, 0x0001 | 0x0040) };
    if h.is_null() {
        out("opendesk", name, false, last_err(), "");
        return;
    }
    let mut n = 0u32;
    unsafe { EnumDesktopWindows(h, Some(count_win), &mut n as *mut u32 as LPARAM) };
    unsafe { CloseDesktop(h) };
    out("opendesk", name, true, 0, &format!("\"visible\":{}", n));
}

fn enumwin() {
    let mut n = 0u32;
    let ok = unsafe { EnumWindows(Some(count_win), &mut n as *mut u32 as LPARAM) } != 0;
    out("enumwin", "", ok && n > 0, if ok { 0 } else { last_err() }, &format!("\"visible\":{}", n));
}

/// Can this token open the clipboard? Counts formats, never reads any content.
fn clipboard() {
    let ok = unsafe { OpenClipboard(null_mut()) } != 0;
    if !ok {
        return out("clipboard", "", false, last_err(), "");
    }
    let n = unsafe { CountClipboardFormats() };
    unsafe { CloseClipboard() };
    out("clipboard", "", true, 0, &format!("\"formats\":{}", n));
}

/// Can this token copy the screen? Nothing is kept or saved: it only counts non-black samples in memory.
fn screen() {
    unsafe {
        let dc = GetDC(null_mut());
        if dc.is_null() {
            return out("screen", "", false, last_err(), "\"step\":\"GetDC\"");
        }
        let (w, h) = (GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN));
        let mem = CreateCompatibleDC(dc);
        let bmp = CreateCompatibleBitmap(dc, w, h);
        SelectObject(mem, bmp as _);
        let ok = BitBlt(mem, 0, 0, w, h, dc, 0, 0, SRCCOPY) != 0;
        let e = if ok { 0 } else { last_err() };
        let (mut lit, mut total) = (0, 0);
        for y in (0..h).step_by(40) {
            for x in (0..w).step_by(40) {
                total += 1;
                let c = GetPixel(mem, x, y);
                if c != 0 && c != 0xFFFF_FFFF {
                    lit += 1;
                }
            }
        }
        DeleteObject(bmp as _);
        DeleteDC(mem);
        ReleaseDC(null_mut(), dc);
        out("screen", "", ok && lit > 0, e, &format!("\"samples\":{},\"non_black\":{}", total, lit));
    }
}

/// postmsg:HEXHWND: post a message no window acts on (WM_USER+0x1234). UIPI refuses it from Low to Medium.
fn postmsg(arg: &str) {
    let h = usize::from_str_radix(arg.trim_start_matches("0x"), 16).unwrap_or(0) as HWND;
    let ok = unsafe { PostMessageW(h, WM_USER + 0x1234, 0, 0) } != 0;
    out("postmsg", arg, ok, if ok { 0 } else { last_err() }, "");
}

/// brokerwait:PATH: wait for a daemon to duplicate a file handle into me and write its value to PATH.
fn brokerwait(path: &str) {
    for _ in 0..200 {
        if let Ok(t) = std::fs::read_to_string(path) {
            let t = t.trim();
            if !t.is_empty() {
                out("brokerwait", path, true, 0, "");
                handle_io(t, false);
                handle_io(t, true);
                return;
            }
        }
        std::thread::sleep(std::time::Duration::from_millis(50));
    }
    out("brokerwait", path, false, 1460, "");
}

#[link(name = "ntdll")]
unsafe extern "system" {
    fn NtQuerySecurityObject(h: HANDLE, info: u32, sd: *mut c_void, len: u32, need: *mut u32) -> i32;
}

/// objsd:PATH: the DACL of an object-manager directory, in SDDL. For a section use a .dll path.
fn objsd(path: &str) {
    let w: Vec<u16> = path.encode_utf16().collect();
    let us = UnicodeString { len: (w.len() * 2) as u16, max: (w.len() * 2) as u16, buf: w.as_ptr() };
    let oa = ObjAttrs { len: std::mem::size_of::<ObjAttrs>() as u32, root: null_mut(), name: &us, attrs: 0x40, sd: null(), qos: null() };
    let mut h: HANDLE = null_mut();
    const READ_CONTROL_: u32 = 0x0002_0000;
    let is_section = path.to_ascii_lowercase().ends_with(".dll");
    let st = unsafe {
        if is_section { NtOpenSection(&mut h, READ_CONTROL_, &oa) } else { NtOpenDirectoryObject(&mut h, READ_CONTROL_, &oa) }
    };
    if st < 0 {
        return out("objsd", path, false, 0, &format!("\"ntstatus\":\"0x{:08X}\"", st as u32));
    }
    let mut buf = vec![0u64; 512];
    let mut need = 0u32;
    let st = unsafe { NtQuerySecurityObject(h, 4 | 0x10, buf.as_mut_ptr() as *mut c_void, 4096, &mut need) };
    let mut sddl: *mut u16 = null_mut();
    let mut text = String::new();
    if st >= 0 {
        unsafe {
            if windows_sys::Win32::Security::Authorization::ConvertSecurityDescriptorToStringSecurityDescriptorW(
                buf.as_mut_ptr() as *mut c_void, 1, 4 | 0x10, &mut sddl, null_mut()) != 0 {
                text = from_wide(sddl);
                LocalFree(sddl as _);
            }
            CloseHandle(h);
        }
    }
    out("objsd", path, st >= 0, 0, &format!("\"ntstatus\":\"0x{:08X}\",\"sddl\":{}", st as u32, js(&text)));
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
            "objsd" => objsd(rest),
            "hread" => handle_io(rest, false),
            "hwrite" => handle_io(rest, true),
            "dpapi" => dpapi(),
            "credcount" => credcount(),
            "hold" => hold(rest),
            "peek" => peek(rest),
            "enumproc" => enumproc(),
            "enumwin" => enumwin(),
            "clipboard" => clipboard(),
            "screen" => screen(),
            "postmsg" => postmsg(rest),
            "brokerwait" => brokerwait(rest),
            "read" => read(rest),
            "write" => write(rest),
            "create" => create(rest),
            "opendesk" => opendesk(rest),
            "list" => list(rest),
            "proc" => proc_open(rest),
            "reg" => reg(rest),
            "regwrite" => regwrite(rest),
            "certopen" => certstore(rest),
            "certstore" => certstore_ro(rest),
            "mkdir" => mkdir(rest),
            "kill" => kill(rest),
            // Rust's socket start-up panics if WSAStartup fails, which is itself the result here
            "tcp" => {
                let a = rest.to_string();
                std::panic::set_hook(Box::new(|_| {}));
                if std::panic::catch_unwind(move || tcp(&a)).is_err() {
                    out("tcp", rest, false, 0, "\"step\":\"WSAStartup panic\"");
                }
                let _ = std::panic::take_hook();
            }
            "selfdacl" => selfdacl(),
            "clipread" => clipread(rest),
            "https0" => web(rest, "https0", WINHTTP_ACCESS_TYPE_NO_PROXY, 443, WINHTTP_FLAG_SECURE),
            "http0" => web(rest, "http0", WINHTTP_ACCESS_TYPE_NO_PROXY, 80, 0),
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
