//! Shared helpers: wide strings, SIDs, token dumps, JSON output.
use std::ffi::c_void;
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Security::Authorization::*;
use windows_sys::Win32::Security::*;

pub fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(std::iter::once(0)).collect()
}

pub fn from_wide(p: *const u16) -> String {
    if p.is_null() {
        return String::new();
    }
    unsafe {
        let mut n = 0;
        while *p.add(n) != 0 {
            n += 1;
        }
        String::from_utf16_lossy(std::slice::from_raw_parts(p, n))
    }
}

pub fn last_err() -> u32 {
    unsafe { GetLastError() }
}

/// Minimal JSON string escaping.
pub fn js(s: &str) -> String {
    let mut o = String::with_capacity(s.len() + 2);
    o.push('"');
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            '\n' => o.push_str("\\n"),
            '\r' => o.push_str("\\r"),
            '\t' => o.push_str("\\t"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

/// An owned SID parsed from "S-1-..." text. LocalFree'd on drop.
pub struct Sid(pub PSID);
impl Sid {
    pub fn parse(s: &str) -> Option<Sid> {
        let w = wide(s);
        let mut p: PSID = std::ptr::null_mut();
        let ok = unsafe { ConvertStringSidToSidW(w.as_ptr(), &mut p) };
        if ok == 0 { None } else { Some(Sid(p)) }
    }
}
impl Drop for Sid {
    fn drop(&mut self) {
        unsafe { LocalFree(self.0 as _) };
    }
}

pub fn sid_str(p: PSID) -> String {
    let mut out: *mut u16 = std::ptr::null_mut();
    unsafe {
        if ConvertSidToStringSidW(p, &mut out) == 0 {
            return "?".into();
        }
        let s = from_wide(out);
        LocalFree(out as _);
        s
    }
}

/// GetTokenInformation into a u64-backed (so, aligned) buffer.
pub fn token_buf(tok: HANDLE, class: TOKEN_INFORMATION_CLASS) -> Option<Vec<u64>> {
    let mut need = 0u32;
    unsafe { GetTokenInformation(tok, class, std::ptr::null_mut(), 0, &mut need) };
    if need == 0 {
        return None;
    }
    let mut buf = vec![0u64; (need as usize + 7) / 8];
    if unsafe { GetTokenInformation(tok, class, buf.as_mut_ptr() as *mut c_void, need, &mut need) } == 0 {
        return None;
    }
    Some(buf)
}

pub const G_ENABLED: u32 = 0x4;
pub const G_DENY_ONLY: u32 = 0x10;
pub const G_LOGON_ID: u32 = 0xC000_0000;
pub const G_INTEGRITY: u32 = 0x20;

pub fn sid_name(s: &str) -> &'static str {
    match s {
        "S-1-1-0" => "Everyone",
        "S-1-5-32-545" => "BUILTIN\\Users",
        "S-1-5-32-544" => "BUILTIN\\Administrators",
        "S-1-5-4" => "INTERACTIVE",
        "S-1-5-11" => "Authenticated Users",
        "S-1-5-15" => "This Organization",
        "S-1-2-0" => "LOCAL",
        "S-1-2-1" => "CONSOLE LOGON",
        "S-1-5-113" => "Local account",
        "S-1-5-114" => "Local account and member of Administrators",
        "S-1-5-64-10" => "NTLM Authentication",
        "S-1-5-12" => "RESTRICTED",
        _ => "",
    }
}

fn groups_json(tok: HANDLE, class: TOKEN_INFORMATION_CLASS) -> String {
    let Some(buf) = token_buf(tok, class) else { return "[]".into() };
    let tg = buf.as_ptr() as *const TOKEN_GROUPS;
    let mut v = vec![];
    unsafe {
        let n = (*tg).GroupCount as usize;
        let arr = std::slice::from_raw_parts((*tg).Groups.as_ptr(), n);
        for g in arr {
            let a = g.Attributes;
            let state = if a & G_INTEGRITY != 0 {
                "integrity"
            } else if a & G_DENY_ONLY != 0 {
                "deny-only"
            } else if a & G_ENABLED != 0 {
                "enabled"
            } else {
                "disabled"
            };
            let logon = if a & G_LOGON_ID == G_LOGON_ID { ",\"logon\":true" } else { "" };
            let s = sid_str(g.Sid);
            let nm = sid_name(&s);
            let nm = if nm.is_empty() { String::new() } else { format!(",\"name\":{}", js(nm)) };
            v.push(format!("{{\"sid\":{},\"state\":\"{}\"{}{}}}", js(&s), state, logon, nm));
        }
    }
    format!("[{}]", v.join(","))
}

pub fn integrity_of(tok: HANDLE) -> String {
    let Some(buf) = token_buf(tok, TokenIntegrityLevel) else { return "?".into() };
    let tml = buf.as_ptr() as *const TOKEN_MANDATORY_LABEL;
    let s = unsafe { sid_str((*tml).Label.Sid) };
    match s.as_str() {
        "S-1-16-0" => "Untrusted".into(),
        "S-1-16-4096" => "Low".into(),
        "S-1-16-8192" => "Medium".into(),
        "S-1-16-8448" => "MediumPlus".into(),
        "S-1-16-12288" => "High".into(),
        "S-1-16-16384" => "System".into(),
        _ => s,
    }
}

/// The token's user SID as text.
pub fn user_sid(tok: HANDLE) -> String {
    match token_buf(tok, TokenUser) {
        Some(b) => unsafe { sid_str((*(b.as_ptr() as *const TOKEN_USER)).User.Sid) },
        None => "?".into(),
    }
}

/// The logon SID (S-1-5-5-x-y) of a token, if it has one.
pub fn logon_sid(tok: HANDLE) -> Option<String> {
    let buf = token_buf(tok, TokenGroups)?;
    let tg = buf.as_ptr() as *const TOKEN_GROUPS;
    unsafe {
        let arr = std::slice::from_raw_parts((*tg).Groups.as_ptr(), (*tg).GroupCount as usize);
        arr.iter().find(|g| g.Attributes & G_LOGON_ID == G_LOGON_ID).map(|g| sid_str(g.Sid))
    }
}

/// A one-line JSON description of a token: user (and whether deny-only), integrity, groups, restricting SIDs.
pub fn describe_token(tok: HANDLE) -> String {
    let (user, ustate) = match token_buf(tok, TokenUser) {
        Some(b) => unsafe {
            let tu = b.as_ptr() as *const TOKEN_USER;
            (sid_str((*tu).User.Sid), (*tu).User.Attributes)
        },
        None => ("?".to_string(), 0),
    };
    let restricted = unsafe { IsTokenRestricted(tok) } != 0;
    format!(
        "{{\"user\":{},\"user_deny_only\":{},\"integrity\":{},\"restricted\":{},\"groups\":{},\"restricting_sids\":{}}}",
        js(&user),
        ustate & G_DENY_ONLY != 0,
        js(&integrity_of(tok)),
        restricted,
        groups_json(tok, TokenGroups),
        groups_json(tok, TokenRestrictedSids)
    )
}
