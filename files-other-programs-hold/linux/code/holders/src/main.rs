//! holders — the brief's holder probe, Linux part. Standard library only.
//!
//!   holders PATH                  one lookup, one JSON line
//!   holders PATH --every MS --for S
//!                                 a lookup every MS milliseconds for S seconds, one JSON line each
//!
//! Each lookup prints:
//!   holders   every process with an open file descriptor whose link target is PATH (resolved), with
//!             pid, comm, the fd number and its open flags from /proc/<pid>/fdinfo
//!   markers   files beside PATH that are owner/lock markers: LibreOffice `.~lock.<name>#`,
//!             Office `~$<name>` and `~$` replacing the first two characters
//!   stat      size, mtime (seconds + nanoseconds), inode, so a save can be detected
//!   procs     how many /proc/<pid> directories were scanned; denied = how many fd dirs could not be read
//!   ms        CLOCK: std::time::Instant around each part (holder scan, marker scan), the whole lookup
use std::fs;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

fn esc(s: &str) -> String {
    s.replace('\\', "\\\\").replace('"', "\\\"")
}
fn flags(pid: &str, fd: &str) -> String {
    fs::read_to_string(format!("/proc/{pid}/fdinfo/{fd}"))
        .ok()
        .and_then(|s| s.lines().find(|l| l.starts_with("flags:")).map(|l| l[6..].trim().to_string()))
        .unwrap_or_default()
}

fn lookup(target: &Path) -> String {
    let t_all = Instant::now();
    let want: PathBuf = fs::canonicalize(target).unwrap_or_else(|_| target.to_path_buf());

    // ---- part 1: holders. CLOCK START
    let t1 = Instant::now();
    let (mut procs, mut denied) = (0u32, 0u32);
    let mut found = Vec::new();
    if let Ok(rd) = fs::read_dir("/proc") {
        for e in rd.flatten() {
            let name = e.file_name();
            let pid = name.to_string_lossy();
            if !pid.bytes().all(|b| b.is_ascii_digit()) || pid == std::process::id().to_string() {
                continue; // not a process, or this probe itself (it can inherit its caller's open files)
            }
            procs += 1;
            let fds = match fs::read_dir(format!("/proc/{pid}/fd")) {
                Ok(x) => x,
                Err(_) => {
                    denied += 1;
                    continue;
                }
            };
            for f in fds.flatten() {
                if let Ok(link) = fs::read_link(f.path()) {
                    if link == want {
                        let fd = f.file_name().to_string_lossy().to_string();
                        let comm = fs::read_to_string(format!("/proc/{pid}/comm")).unwrap_or_default().trim().to_string();
                        found.push(format!(
                            "{{\"pid\":{},\"comm\":\"{}\",\"fd\":{},\"flags\":\"{}\"}}",
                            pid, esc(&comm), fd, flags(&pid, &fd)
                        ));
                    }
                }
            }
        }
    }
    let ms_holders = t1.elapsed().as_secs_f64() * 1000.0; // CLOCK STOP

    // ---- part 2: markers beside the file. CLOCK START
    let t2 = Instant::now();
    let dir = want.parent().unwrap_or(Path::new("/"));
    let fname = want.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default();
    let mut cands = vec![format!(".~lock.{fname}#"), format!("~${fname}")];
    if fname.chars().count() > 2 {
        cands.push(format!("~${}", fname.chars().skip(2).collect::<String>()));
    }
    let markers: Vec<String> = cands.iter().filter(|c| dir.join(c).exists()).map(|c| format!("\"{}\"", esc(c))).collect();
    let ms_markers = t2.elapsed().as_secs_f64() * 1000.0; // CLOCK STOP

    let stat = match fs::metadata(&want) {
        Ok(m) => format!("{{\"size\":{},\"mtime\":{},\"mtime_ns\":{},\"ino\":{}}}", m.len(), m.mtime(), m.mtime_nsec(), m.ino()),
        Err(_) => "null".into(),
    };
    format!(
        "{{\"path\":\"{}\",\"holders\":[{}],\"markers\":[{}],\"stat\":{},\"procs\":{},\"denied\":{},\"ms\":{{\"holders\":{:.3},\"markers\":{:.3},\"all\":{:.3}}}}}",
        esc(&want.display().to_string()), found.join(","), markers.join(","), stat, procs, denied,
        ms_holders, ms_markers, t_all.elapsed().as_secs_f64() * 1000.0
    )
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    if a.len() < 2 {
        eprintln!("usage: holders PATH [--every MS --for S]");
        return;
    }
    let p = Path::new(&a[1]);
    let every = a.iter().position(|x| x == "--every").and_then(|i| a.get(i + 1)).and_then(|s| s.parse::<u64>().ok());
    let dur = a.iter().position(|x| x == "--for").and_then(|i| a.get(i + 1)).and_then(|s| s.parse::<u64>().ok()).unwrap_or(0);
    match every {
        None => println!("{}", lookup(p)),
        Some(ms) => {
            let start = Instant::now();
            while start.elapsed() < Duration::from_secs(dur) {
                let t = start.elapsed().as_secs_f64();
                let l = lookup(p);
                println!("{{\"t\":{:.3},\"r\":{}}}", t, l);
                std::thread::sleep(Duration::from_millis(ms));
            }
        }
    }
}
