//! launch.exe â€” start a program with a restricted copy of my own token, inside a kill-on-close job.
//!
//! launch.exe [--disable A,B,..] [--restrict A,B,..] [--low] [--dacl-fix] [--no-job]
//!            [--wait MS] [--close-after MS] [--cwd DIR] -- <command line>
//!
//! SID names accepted: Users, Everyone, INTERACTIVE, AuthUsers, USER (my own SID), LOGON (my logon SID),
//! RESTRICTED, ALLGROUPS (every enabled group except the logon SID), or a literal S-1-... string.
//! Output: JSON lines on stdout. The child inherits stdout/stderr, so a probe child prints into the same stream.
use std::ffi::c_void;
use std::ptr::{null, null_mut};
use windows_sys::Win32::Foundation::*;
use windows_sys::Win32::Security::*;
use windows_sys::Win32::System::Console::*;
use windows_sys::Win32::System::JobObjects::*;
use windows_sys::Win32::System::Threading::*;
use wrt::*;

fn say(s: String) {
    println!("{}", s);
}

fn resolve(names: &str, tok: HANDLE) -> Vec<String> {
    let mut v = vec![];
    for n in names.split(',').map(str::trim).filter(|s| !s.is_empty()) {
        match n.to_ascii_lowercase().as_str() {
            "users" => v.push("S-1-5-32-545".to_string()),
            "everyone" => v.push("S-1-1-0".to_string()),
            "interactive" => v.push("S-1-5-4".to_string()),
            "authusers" => v.push("S-1-5-11".to_string()),
            "restricted" => v.push("S-1-5-12".to_string()),
            "user" => v.push(user_sid(tok)),
            "logon" => v.extend(logon_sid(tok)),
            "allgroups" => {
                if let Some(buf) = token_buf(tok, TokenGroups) {
                    let tg = buf.as_ptr() as *const TOKEN_GROUPS;
                    unsafe {
                        let arr = std::slice::from_raw_parts((*tg).Groups.as_ptr(), (*tg).GroupCount as usize);
                        for g in arr {
                            let a = g.Attributes;
                            if a & G_ENABLED != 0 && a & G_LOGON_ID != G_LOGON_ID && a & G_INTEGRITY == 0 {
                                v.push(sid_str(g.Sid));
                            }
                        }
                    }
                }
            }
            _ => v.push(n.to_string()),
        }
    }
    v.dedup();
    v
}

fn alive(pid: u32) -> bool {
    let h = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) };
    if h.is_null() {
        return false;
    }
    let mut code = 0u32;
    unsafe {
        GetExitCodeProcess(h, &mut code);
        CloseHandle(h);
    }
    code == STILL_ACTIVE as u32
}

fn job_pids(job: HANDLE) -> Vec<u32> {
    // JOBOBJECT_BASIC_PROCESS_ID_LIST: two u32 counts then ULONG_PTR ids
    let mut buf = vec![0usize; 2 + 256];
    let ok = unsafe {
        QueryInformationJobObject(
            job,
            JobObjectBasicProcessIdList,
            buf.as_mut_ptr() as *mut c_void,
            (buf.len() * std::mem::size_of::<usize>()) as u32,
            null_mut(),
        )
    } != 0;
    if !ok {
        return vec![];
    }
    let p = buf.as_ptr() as *const u32;
    let n = unsafe { *p.add(1) } as usize;
    buf[1..1 + n].iter().map(|&x| x as u32).collect()
}

fn image(pid: u32) -> String {
    let h = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) };
    if h.is_null() {
        return "?".into();
    }
    let mut img = [0u16; 1024];
    let mut n = 1024u32;
    unsafe {
        QueryFullProcessImageNameW(h, 0, img.as_mut_ptr(), &mut n);
        CloseHandle(h);
    }
    let s = String::from_utf16_lossy(&img[..n as usize]);
    s.rsplit('\\').next().unwrap_or("").to_string()
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (mut disable, mut restrict, mut low, mut dacl_fix, mut use_job) = (String::new(), String::new(), false, false, true);
    let (mut wait_ms, mut close_after, mut cwd): (Option<u32>, Option<u32>, Option<String>) = (None, None, None);
    let mut warmup: Option<String> = None;
    let mut uilimit = false;
    let mut desktop: Option<String> = None;
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--disable" => {
                i += 1;
                disable = args[i].clone()
            }
            "--restrict" => {
                i += 1;
                restrict = args[i].clone()
            }
            "--low" => low = true,
            "--dacl-fix" => dacl_fix = true,
            "--uilimit" => uilimit = true,
            "--no-job" => use_job = false,
            "--wait" => {
                i += 1;
                wait_ms = args[i].parse().ok()
            }
            "--close-after" => {
                i += 1;
                close_after = args[i].parse().ok()
            }
            "--warmup" => {
                i += 1;
                warmup = Some(args[i].clone())
            }
            "--desktop" => {
                i += 1;
                desktop = Some(args[i].clone())
            }
            "--cwd" => {
                i += 1;
                cwd = Some(args[i].clone())
            }
            "--" => {
                i += 1;
                break;
            }
            _ => break,
        }
        i += 1;
    }
    // the rest is the child command line, re-quoted
    let cmdline: String = args[i..]
        .iter()
        .map(|a| if a.contains(' ') && !a.starts_with('"') { format!("\"{}\"", a) } else { a.clone() })
        .collect::<Vec<_>>()
        .join(" ");

    let mut tok: HANDLE = null_mut();
    if unsafe {
        OpenProcessToken(
            GetCurrentProcess(),
            TOKEN_DUPLICATE | TOKEN_QUERY | TOKEN_ASSIGN_PRIMARY | TOKEN_ADJUST_DEFAULT,
            &mut tok,
        )
    } == 0
    {
        return say(format!("{{\"launch\":\"error\",\"step\":\"OpenProcessToken\",\"err\":{}}}", last_err()));
    }

    let dis_s = resolve(&disable, tok);
    let res_s = resolve(&restrict, tok);
    let dis: Vec<Sid> = dis_s.iter().filter_map(|s| Sid::parse(s)).collect();
    let res: Vec<Sid> = res_s.iter().filter_map(|s| Sid::parse(s)).collect();
    let dis_sa: Vec<SID_AND_ATTRIBUTES> = dis.iter().map(|s| SID_AND_ATTRIBUTES { Sid: s.0, Attributes: 0 }).collect();
    let res_sa: Vec<SID_AND_ATTRIBUTES> = res.iter().map(|s| SID_AND_ATTRIBUTES { Sid: s.0, Attributes: 0 }).collect();

    let mut rt: HANDLE = null_mut();
    let ok = unsafe {
        CreateRestrictedToken(
            tok,
            0,
            dis_sa.len() as u32,
            if dis_sa.is_empty() { null() } else { dis_sa.as_ptr() },
            0,
            null(),
            res_sa.len() as u32,
            if res_sa.is_empty() { null() } else { res_sa.as_ptr() },
            &mut rt,
        )
    } != 0;
    if !ok {
        return say(format!("{{\"launch\":\"error\",\"step\":\"CreateRestrictedToken\",\"err\":{}}}", last_err()));
    }

    if low {
        let lowsid = Sid::parse("S-1-16-4096").unwrap();
        let tml = TOKEN_MANDATORY_LABEL { Label: SID_AND_ATTRIBUTES { Sid: lowsid.0, Attributes: G_INTEGRITY } };
        let len = std::mem::size_of::<TOKEN_MANDATORY_LABEL>() as u32 + unsafe { GetLengthSid(lowsid.0) };
        if unsafe { SetTokenInformation(rt, TokenIntegrityLevel, &tml as *const _ as *const c_void, len) } == 0 {
            return say(format!("{{\"launch\":\"error\",\"step\":\"SetTokenInformation(IL)\",\"err\":{}}}", last_err()));
        }
    }

    if dacl_fix {
        // Default DACL for objects the child creates: full access to my logon SID, SYSTEM, my user SID, and each restricting SID.
        // Without it, a child whose user SID is deny-only cannot open the objects it creates itself.
        let mut sids: Vec<Sid> = vec![];
        if let Some(l) = logon_sid(tok) {
            sids.extend(Sid::parse(&l));
        }
        sids.extend(Sid::parse("S-1-5-18"));
        sids.extend(Sid::parse(&user_sid(tok)));
        // the child must pass the restricting check on its own objects too
        for r in &res_s {
            sids.extend(Sid::parse(r));
        }
        let size: u32 = 8 + sids.iter().map(|s| 8 + unsafe { GetLengthSid(s.0) }).sum::<u32>() + 64;
        let mut acl = vec![0u64; (size as usize + 7) / 8];
        let pacl = acl.as_mut_ptr() as *mut ACL;
        unsafe {
            InitializeAcl(pacl, size, ACL_REVISION);
            for s in &sids {
                AddAccessAllowedAce(pacl, ACL_REVISION, GENERIC_ALL, s.0);
            }
        }
        let td = TOKEN_DEFAULT_DACL { DefaultDacl: pacl };
        if unsafe { SetTokenInformation(rt, TokenDefaultDacl, &td as *const _ as *const c_void, std::mem::size_of::<TOKEN_DEFAULT_DACL>() as u32) } == 0 {
            return say(format!("{{\"launch\":\"error\",\"step\":\"SetTokenInformation(DefaultDacl)\",\"err\":{}}}", last_err()));
        }
    }

    let mut job: HANDLE = null_mut();
    if use_job {
        job = unsafe { CreateJobObjectW(null(), null()) };
        let mut li: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = unsafe { std::mem::zeroed() };
        li.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        unsafe {
            SetInformationJobObject(
                job,
                JobObjectExtendedLimitInformation,
                &li as *const _ as *const c_void,
                std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
            )
        };
    }

    if use_job && uilimit {
        // Chromium's UI limits: no clipboard, no handles to windows of others, no desktop or settings changes.
        let ui = JOBOBJECT_BASIC_UI_RESTRICTIONS {
            UIRestrictionsClass: JOB_OBJECT_UILIMIT_HANDLES
                | JOB_OBJECT_UILIMIT_READCLIPBOARD
                | JOB_OBJECT_UILIMIT_WRITECLIPBOARD
                | JOB_OBJECT_UILIMIT_GLOBALATOMS
                | JOB_OBJECT_UILIMIT_DESKTOP
                | JOB_OBJECT_UILIMIT_DISPLAYSETTINGS
                | JOB_OBJECT_UILIMIT_EXITWINDOWS
                | JOB_OBJECT_UILIMIT_SYSTEMPARAMETERS,
        };
        unsafe {
            SetInformationJobObject(
                job,
                JobObjectBasicUIRestrictions,
                &ui as *const _ as *const c_void,
                std::mem::size_of::<JOBOBJECT_BASIC_UI_RESTRICTIONS>() as u32,
            )
        };
    }

    let mut injob = 0;
    unsafe { IsProcessInJob(GetCurrentProcess(), null_mut(), &mut injob) };
    say(format!(
        "{{\"launch\":\"token\",\"disabled\":[{}],\"restricting\":[{}],\"low\":{},\"dacl_fix\":{},\"job\":{},\"launcher_already_in_job\":{},\"cmd\":{},\"token\":{}}}",
        dis_s.iter().map(|s| js(s)).collect::<Vec<_>>().join(","),
        res_s.iter().map(|s| js(s)).collect::<Vec<_>>().join(","),
        low,
        dacl_fix,
        use_job,
        injob != 0,
        js(&cmdline),
        describe_token(rt)
    ));

    let mut si: STARTUPINFOW = unsafe { std::mem::zeroed() };
    si.cb = std::mem::size_of::<STARTUPINFOW>() as u32;
    unsafe {
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput = GetStdHandle(STD_OUTPUT_HANDLE);
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
    }
    let deskw = desktop.as_ref().map(|d| wide(d));
    if let Some(d) = &deskw {
        si.lpDesktop = d.as_ptr() as *mut u16;
    }
    let mut pi: PROCESS_INFORMATION = unsafe { std::mem::zeroed() };
    let mut cl = wide(&cmdline);
    let cwdw = cwd.as_ref().map(|c| wide(c));
    let t0 = std::time::Instant::now();
    let ok = unsafe {
        CreateProcessAsUserW(
            rt,
            null(),
            cl.as_mut_ptr(),
            null(),
            null(),
            1,
            CREATE_SUSPENDED,
            null(),
            cwdw.as_ref().map_or(null(), |c| c.as_ptr()),
            &si,
            &mut pi,
        )
    } != 0;
    if !ok {
        return say(format!("{{\"launch\":\"error\",\"step\":\"CreateProcessAsUserW\",\"err\":{}}}", last_err()));
    }
    let mut assign_err = 0;
    if use_job && unsafe { AssignProcessToJobObject(job, pi.hProcess) } == 0 {
        assign_err = last_err();
    }
    if let Some(w) = &warmup {
        // Chromium-style warm-up: the first thread impersonates a fuller token while DLLs load.
        // The child must call RevertToSelf (probe: "revert") to drop it.
        let mut base: HANDLE = tok;
        if w == "rsa" {
            // "restricted, same access": restricting SIDs = my user SID + every group, so the token is
            // restricted (as the primary token is) but grants what the unrestricted token grants
            let mut all: Vec<Sid> = vec![];
            all.extend(Sid::parse(&user_sid(tok)));
            if let Some(buf) = token_buf(tok, TokenGroups) {
                let tg = buf.as_ptr() as *const TOKEN_GROUPS;
                unsafe {
                    for g in std::slice::from_raw_parts((*tg).Groups.as_ptr(), (*tg).GroupCount as usize) {
                        if g.Attributes & G_INTEGRITY == 0 {
                            all.extend(Sid::parse(&sid_str(g.Sid)));
                        }
                    }
                }
            }
            let sa: Vec<SID_AND_ATTRIBUTES> = all.iter().map(|s| SID_AND_ATTRIBUTES { Sid: s.0, Attributes: 0 }).collect();
            let mut t2: HANDLE = null_mut();
            if unsafe { CreateRestrictedToken(tok, 0, 0, null(), 0, null(), sa.len() as u32, sa.as_ptr(), &mut t2) } == 0 {
                say(format!("{{\"launch\":\"error\",\"step\":\"warmup CreateRestrictedToken\",\"err\":{}}}", last_err()));
            } else {
                base = t2;
            }
        }
        let mut imp: HANDLE = null_mut();
        let mut e = 0;
        if unsafe { DuplicateTokenEx(base, TOKEN_ALL_ACCESS, null(), SecurityImpersonation, TokenImpersonation, &mut imp) } == 0 {
            e = last_err();
        } else {
            if low {
                let lowsid = Sid::parse("S-1-16-4096").unwrap();
                let tml = TOKEN_MANDATORY_LABEL { Label: SID_AND_ATTRIBUTES { Sid: lowsid.0, Attributes: G_INTEGRITY } };
                let len = std::mem::size_of::<TOKEN_MANDATORY_LABEL>() as u32 + unsafe { GetLengthSid(lowsid.0) };
                unsafe { SetTokenInformation(imp, TokenIntegrityLevel, &tml as *const _ as *const c_void, len) };
            }
            if unsafe { SetThreadToken(&pi.hThread, imp) } == 0 {
                e = last_err();
            }
        }
        say(format!("{{\"launch\":\"warmup\",\"kind\":{},\"err\":{}}}", js(w), e));
    }
    unsafe { ResumeThread(pi.hThread) };
    say(format!("{{\"launch\":\"started\",\"pid\":{},\"assign_err\":{}}}", pi.dwProcessId, assign_err));

    if let Some(ms) = wait_ms {
        let r = unsafe { WaitForSingleObject(pi.hProcess, ms) };
        let mut code = 0u32;
        unsafe { GetExitCodeProcess(pi.hProcess, &mut code) };
        let exited = r == WAIT_OBJECT_0;
        say(format!(
            "{{\"launch\":\"waited\",\"pid\":{},\"exited\":{},\"exit_code\":\"0x{:08X}\",\"ms\":{}}}",
            pi.dwProcessId,
            exited,
            code,
            t0.elapsed().as_millis()
        ));
    }
    if let Some(ms) = close_after {
        std::thread::sleep(std::time::Duration::from_millis(ms as u64));
        let before: Vec<u32> = if use_job { job_pids(job) } else { vec![pi.dwProcessId] };
        let desc: Vec<String> = before.iter().map(|p| format!("{{\"pid\":{},\"image\":{}}}", p, js(&image(*p)))).collect();
        say(format!("{{\"launch\":\"job-before-close\",\"processes\":[{}]}}", desc.join(",")));
        if use_job {
            unsafe { CloseHandle(job) };
            job = null_mut();
        }
        std::thread::sleep(std::time::Duration::from_millis(1000));
        let after: Vec<String> = before.iter().map(|p| format!("{{\"pid\":{},\"alive\":{}}}", p, alive(*p))).collect();
        say(format!("{{\"launch\":\"job-after-close\",\"processes\":[{}]}}", after.join(",")));
    }
    if !job.is_null() {
        unsafe { CloseHandle(job) };
    }
}
