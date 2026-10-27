//! capture — photograph ONE X11 window, two ways, and time it.
//!
//!   capture shot   --win ID --method composite|screen --out F.png
//!   capture bench  --win ID --method M --n 50 [--out F.png]   (first line = cold)
//!   capture stream --win ID --method M --fps 2 --secs 30 --outdir D
//!   capture hold   --win ID --secs S --out F.png
//!
//! Methods:
//!   composite  the spec's way (replay-engine.md, "Linux — the Xvfb display, with
//!              Composite redirection"): XCompositeRedirectWindow on the window's
//!              top-level (Openbox's frame), XCompositeNameWindowPixmap, then
//!              XGetImage on that PIXMAP, cropped to the client window.
//!   screen     the forbidden way: plain XGetImage on the ROOT window, over the
//!              client window's rectangle on screen. No Composite involved.
//!
//! `hold` names the pixmap, sleeps S seconds (the driver minimises the window or
//! moves it to another desktop meanwhile), then reads the pixmap it still holds.
//!
//! Every capture prints one JSON line on stdout. `ms` is the capture time on the
//! monotonic clock (std::time::Instant = CLOCK_MONOTONIC on Linux): from "start
//! capture" to "pixels in memory", PNG encoding and saving NOT included.
//! `t_ms` is the time since the program started (for the stream log).

use std::time::{Duration, Instant};

use x11rb::connection::Connection;
use x11rb::protocol::composite::{self, ConnectionExt as _};
use x11rb::protocol::xproto::{ConnectionExt as _, ImageFormat, Window};
use x11rb::rust_connection::RustConnection;

struct Args {
    mode: String,
    win: Window,
    method: String,
    out: Option<String>,
    outdir: Option<String>,
    n: usize,
    fps: f64,
    secs: f64,
}

fn parse_args() -> Args {
    let mut it = std::env::args().skip(1);
    let mode = it.next().expect("mode: shot|bench|stream|hold");
    let mut a = Args { mode, win: 0, method: "composite".into(), out: None, outdir: None, n: 50, fps: 2.0, secs: 30.0 };
    while let Some(k) = it.next() {
        let mut v = || it.next().expect("missing value");
        match k.as_str() {
            "--win" => {
                let s = v();
                a.win = if let Some(h) = s.strip_prefix("0x") { u32::from_str_radix(h, 16).unwrap() } else { s.parse().unwrap() }
            }
            "--method" => a.method = v(),
            "--out" => a.out = Some(v()),
            "--outdir" => a.outdir = Some(v()),
            "--n" => a.n = v().parse().unwrap(),
            "--fps" => a.fps = v().parse().unwrap(),
            "--secs" => a.secs = v().parse().unwrap(),
            other => panic!("unknown argument {other}"),
        }
    }
    assert!(a.win != 0, "--win ID is required");
    a
}

/// One captured picture: RGB bytes, width, height.
struct Pic {
    rgb: Vec<u8>,
    w: u16,
    h: u16,
}

struct Capturer {
    conn: RustConnection,
    root: Window,
    win: Window,
    top: Window,
    redirected: bool,
}

impl Capturer {
    fn new(win: Window) -> Self {
        let (conn, screen) = x11rb::connect(None).expect("connect to X (DISPLAY)");
        let root = conn.setup().roots[screen].root;
        let top = toplevel(&conn, root, win);
        Capturer { conn, root, win, top, redirected: false }
    }

    /// Composite: the first call also does QueryVersion + RedirectWindow; that
    /// one-time cost is part of the COLD capture, as the brief asks.
    fn composite(&mut self) -> Result<Pic, String> {
        let c = &self.conn;
        if !self.redirected {
            c.composite_query_version(0, 4).map_err(e)?.reply().map_err(e)?;
            c.composite_redirect_window(self.top, composite::Redirect::AUTOMATIC).map_err(e)?.check().map_err(e)?;
            self.redirected = true;
        }
        let pixmap = c.generate_id().map_err(e)?;
        // Fails with BadMatch when the window is not viewable (minimised / other desktop).
        c.composite_name_window_pixmap(self.top, pixmap).map_err(e)?.check().map_err(|x| format!("NameWindowPixmap: {x:?}"))?;
        let r = self.read_pixmap(pixmap);
        c.free_pixmap(pixmap).ok();
        r
    }

    /// Read the client window's area out of a named pixmap of its top-level.
    fn read_pixmap(&self, pixmap: u32) -> Result<Pic, String> {
        let c = &self.conn;
        let g = c.get_geometry(self.win).map_err(e)?.reply().map_err(|x| format!("GetGeometry: {x:?}"))?;
        let t = c.translate_coordinates(self.win, self.top, 0, 0).map_err(e)?.reply().map_err(e)?;
        let img = c
            .get_image(ImageFormat::Z_PIXMAP, pixmap, t.dst_x, t.dst_y, g.width, g.height, !0)
            .map_err(e)?
            .reply()
            .map_err(|x| format!("GetImage(pixmap): {x:?}"))?;
        to_rgb(img.depth, &img.data, g.width, g.height)
    }

    /// Plain XGetImage on the root window over the client window's screen rectangle.
    fn screen(&mut self) -> Result<Pic, String> {
        let c = &self.conn;
        let g = c.get_geometry(self.win).map_err(e)?.reply().map_err(e)?;
        let t = c.translate_coordinates(self.win, self.root, 0, 0).map_err(e)?.reply().map_err(e)?;
        let img = c
            .get_image(ImageFormat::Z_PIXMAP, self.root, t.dst_x, t.dst_y, g.width, g.height, !0)
            .map_err(e)?
            .reply()
            .map_err(|x| format!("GetImage(root): {x:?}"))?;
        to_rgb(img.depth, &img.data, g.width, g.height)
    }

    fn capture(&mut self, method: &str) -> Result<Pic, String> {
        match method {
            "composite" => self.composite(),
            "screen" => self.screen(),
            m => panic!("--method {m}: use composite or screen"),
        }
    }
}

fn e<T: std::fmt::Debug>(x: T) -> String {
    format!("{x:?}")
}

/// Walk up until the parent is the root: that is the top-level (Openbox's frame).
fn toplevel(c: &RustConnection, root: Window, mut w: Window) -> Window {
    loop {
        let t = c.query_tree(w).unwrap().reply().unwrap();
        if t.parent == root || t.parent == 0 {
            return w;
        }
        w = t.parent;
    }
}

/// ZPixmap at depth 24 or 32 is 4 bytes per pixel, little-endian B,G,R,X/A.
fn to_rgb(depth: u8, data: &[u8], w: u16, h: u16) -> Result<Pic, String> {
    let n = w as usize * h as usize;
    if !(depth == 24 || depth == 32) || data.len() != n * 4 {
        return Err(format!("unexpected image: depth {depth}, {} bytes for {w}x{h}", data.len()));
    }
    let mut rgb = Vec::with_capacity(n * 3);
    for px in data.chunks_exact(4) {
        rgb.extend_from_slice(&[px[2], px[1], px[0]]);
    }
    Ok(Pic { rgb, w, h })
}

fn save_png(path: &str, p: &Pic) {
    let f = std::io::BufWriter::new(std::fs::File::create(path).expect("create png"));
    let mut enc = png::Encoder::new(f, p.w as u32, p.h as u32);
    enc.set_color(png::ColorType::Rgb);
    enc.set_depth(png::BitDepth::Eight);
    enc.write_header().unwrap().write_image_data(&p.rgb).unwrap();
}

fn line(i: usize, method: &str, t0: Instant, ms: f64, r: &Result<Pic, String>, file: Option<&str>) {
    let (ok, w, h, err) = match r {
        Ok(p) => (true, p.w, p.h, String::new()),
        Err(x) => (false, 0, 0, x.clone()),
    };
    println!(
        "{{\"i\":{i},\"method\":\"{method}\",\"ok\":{ok},\"ms\":{ms:.3},\"t_ms\":{:.1},\"w\":{w},\"h\":{h},\"file\":{},\"err\":{:?}}}",
        t0.elapsed().as_secs_f64() * 1000.0,
        file.map(|f| format!("{f:?}")).unwrap_or("null".into()),
        err
    );
}

fn main() {
    let a = parse_args();
    let t0 = Instant::now();
    // CLOCK START/STOP: connecting to the X server, reported once, never in `ms`.
    let mut cap = Capturer::new(a.win);
    eprintln!("connect + find top-level: {:.2} ms (win 0x{:x}, top-level 0x{:x})", t0.elapsed().as_secs_f64() * 1000.0, cap.win, cap.top);

    let timed = |cap: &mut Capturer| {
        // CLOCK START: capture
        let t = Instant::now();
        let r = cap.capture(&a.method);
        let ms = t.elapsed().as_secs_f64() * 1000.0;
        // CLOCK STOP: capture (pixels in memory)
        (r, ms)
    };

    match a.mode.as_str() {
        "shot" => {
            let (r, ms) = timed(&mut cap);
            let out = a.out.as_deref();
            if let (Ok(p), Some(f)) = (&r, out) {
                save_png(f, p);
            }
            line(0, &a.method, t0, ms, &r, out);
        }
        "bench" => {
            for i in 0..a.n {
                let (r, ms) = timed(&mut cap);
                let out = if i == 0 { a.out.as_deref() } else { None };
                if let (Ok(p), Some(f)) = (&r, out) {
                    save_png(f, p);
                }
                line(i, &a.method, t0, ms, &r, out);
            }
        }
        "stream" => {
            // Sustained capture at a fixed rate. X11 has no "nothing changed"
            // signal, so every tick is a full read; changes are judged later by dHash.
            let dir = a.outdir.clone().expect("--outdir");
            std::fs::create_dir_all(&dir).unwrap();
            let period = Duration::from_secs_f64(1.0 / a.fps);
            let n = (a.secs * a.fps).round() as usize;
            let start = Instant::now();
            for i in 0..n {
                let due = start + period * i as u32;
                if let Some(d) = due.checked_duration_since(Instant::now()) {
                    std::thread::sleep(d);
                }
                let (r, ms) = timed(&mut cap);
                let f = format!("{dir}/frame-{i:03}.png");
                if let Ok(p) = &r {
                    save_png(&f, p);
                }
                line(i, &a.method, t0, ms, &r, r.as_ref().ok().map(|_| f.as_str()));
            }
        }
        "hold" => {
            // Name the pixmap while the window is visible, keep it, read it later.
            let (first, ms) = timed(&mut cap);
            line(0, &a.method, t0, ms, &first, None);
            let pixmap = cap.conn.generate_id().unwrap();
            cap.conn.composite_name_window_pixmap(cap.top, pixmap).unwrap().check().expect("name pixmap");
            eprintln!("holding pixmap for {} s", a.secs);
            std::thread::sleep(Duration::from_secs_f64(a.secs));
            let t = Instant::now();
            let r = cap.read_pixmap(pixmap);
            let ms = t.elapsed().as_secs_f64() * 1000.0;
            if let (Ok(p), Some(f)) = (&r, a.out.as_deref()) {
                save_png(f, p);
            }
            line(1, "composite-held-pixmap", t0, ms, &r, a.out.as_deref());
            // and a fresh capture now, for comparison
            let (r2, ms2) = timed(&mut cap);
            line(2, &a.method, t0, ms2, &r2, None);
        }
        m => panic!("unknown mode {m}"),
    }
}
