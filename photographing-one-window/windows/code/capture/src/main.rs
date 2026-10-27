//! photographing-one-window, Windows: one window, one picture.
//!
//!   capture shot   (--hwnd H | --title T) --method wgc|print|printfull|screen [--n N] [--out F.png] [--border on|off]
//!   capture stream (--hwnd H | --title T) --secs 30 --every-ms 500 --dir DIR [--border on|off]
//!   capture ladder (--title T) --secs 2 --every-ms 50 --dir DIR        (task 6: from the moment the window exists)
//!
//! Methods:
//!   wgc        the spec's way: Windows.Graphics.Capture. GraphicsCaptureItem for the HWND
//!              (IGraphicsCaptureItemInterop::CreateForWindow), a free-threaded frame pool,
//!              a session, the first frame copied to a CPU texture. One session per shot.
//!   print      PrintWindow(hwnd, 0)                       (the forbidden way)
//!   printfull  PrintWindow(hwnd, PW_RENDERFULLCONTENT)    (the forbidden way, its best flag)
//!   screen     BitBlt from the screen over the window's visible rectangle
//!              (DWMWA_EXTENDED_FRAME_BOUNDS): what is physically on screen there.
//!
//! Timing (Instant = QueryPerformanceCounter): "start capture" -> "pixels in memory",
//! PNG saving excluded. For wgc the D3D11 device is made once per process, before
//! the clock, and reported separately as device_ms (Linux reported the X
//! connection the same way); shot 0 of a process is "cold", the rest "warm".
//! One-shot timeout: 2,000 ms (the spec's CAPTURE_ONESHOT_TIMEOUT_MS).
//!
//! Output: one JSON line per capture on stdout.

use std::time::{Duration, Instant};

use windows::Graphics::Capture::{Direct3D11CaptureFramePool, GraphicsCaptureItem, GraphicsCaptureSession};
use windows::Graphics::DirectX::Direct3D11::IDirect3DDevice;
use windows::Graphics::DirectX::DirectXPixelFormat;
use windows::Win32::Foundation::{HMODULE, HWND, LPARAM, RECT};
use windows::Win32::Graphics::Direct3D::D3D_DRIVER_TYPE_HARDWARE;
use windows::Win32::Graphics::Direct3D11::*;
use windows::Win32::Graphics::Dwm::{DWMWA_CLOAKED, DWMWA_EXTENDED_FRAME_BOUNDS, DwmGetWindowAttribute};
use windows::Win32::Graphics::Dxgi::Common::DXGI_FORMAT_B8G8R8A8_UNORM;
use windows::Win32::Graphics::Dxgi::IDXGIDevice;
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::Storage::Xps::{PRINT_WINDOW_FLAGS, PrintWindow};
use windows::Win32::System::Com::{COINIT_MULTITHREADED, CoInitializeEx};
use windows::Win32::System::WinRT::Direct3D11::{CreateDirect3D11DeviceFromDXGIDevice, IDirect3DDxgiInterfaceAccess};
use windows::Win32::System::WinRT::Graphics::Capture::IGraphicsCaptureItemInterop;
use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};
use windows::Win32::UI::WindowsAndMessaging::{EnumWindows, GetWindowRect, GetWindowTextW, IsIconic, IsWindowVisible};
use windows::core::{BOOL, Interface, factory};

const ONESHOT_TIMEOUT: Duration = Duration::from_millis(2000);

struct Pic {
    w: u32,
    h: u32,
    rgb: Vec<u8>,
}

fn arg(name: &str) -> Option<String> {
    let a: Vec<String> = std::env::args().collect();
    a.iter().position(|x| x == name).and_then(|i| a.get(i + 1).cloned())
}

fn json_str(s: &str) -> String {
    let mut o = String::from("\"");
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o.push('"');
    o
}

// ------------------------------------------------------------------ windows

unsafe extern "system" fn collect(hwnd: HWND, lparam: LPARAM) -> BOOL {
    unsafe {
        let list = &mut *(lparam.0 as *mut Vec<HWND>);
        if IsWindowVisible(hwnd).as_bool() {
            list.push(hwnd);
        }
    }
    BOOL(1)
}

fn title_of(h: HWND) -> String {
    let mut buf = [0u16; 512];
    let n = unsafe { GetWindowTextW(h, &mut buf) };
    String::from_utf16_lossy(&buf[..n.max(0) as usize])
}

fn find_title(t: &str) -> Option<HWND> {
    let mut all: Vec<HWND> = Vec::new();
    unsafe { EnumWindows(Some(collect), LPARAM(&mut all as *mut _ as isize)).ok()? };
    all.into_iter().find(|&h| title_of(h).contains(t))
}

fn target() -> HWND {
    if let Some(h) = arg("--hwnd") {
        return HWND(h.parse::<isize>().expect("--hwnd") as *mut core::ffi::c_void);
    }
    let t = arg("--title").expect("--hwnd or --title");
    find_title(&t).unwrap_or_else(|| {
        eprintln!("no visible window titled {t:?}");
        std::process::exit(1)
    })
}

fn visible_rect(h: HWND) -> RECT {
    let mut r = RECT::default();
    unsafe {
        if DwmGetWindowAttribute(h, DWMWA_EXTENDED_FRAME_BOUNDS, &mut r as *mut _ as *mut _, std::mem::size_of::<RECT>() as u32).is_err() {
            let _ = GetWindowRect(h, &mut r);
        }
    }
    r
}

fn window_state(h: HWND) -> String {
    let mut cloaked: u32 = 0;
    unsafe {
        let _ = DwmGetWindowAttribute(h, DWMWA_CLOAKED, &mut cloaked as *mut _ as *mut _, 4);
        format!("{{\"minimised\":{},\"cloaked\":{cloaked}}}", IsIconic(h).as_bool())
    }
}

// ------------------------------------------------------------------ GDI methods

fn bgra_to_rgb(data: &[u8], w: u32, h: u32, stride: usize) -> Vec<u8> {
    let mut rgb = Vec::with_capacity((w * h * 3) as usize);
    for y in 0..h as usize {
        let row = &data[y * stride..y * stride + w as usize * 4];
        for px in row.chunks_exact(4) {
            rgb.extend_from_slice(&[px[2], px[1], px[0]]);
        }
    }
    rgb
}

/// PrintWindow (flags 0 or PW_RENDERFULLCONTENT=2) or BitBlt from the screen.
fn gdi(h: HWND, method: &str) -> Result<Pic, String> {
    unsafe {
        let r = if method == "screen" { visible_rect(h) } else {
            let mut r = RECT::default();
            GetWindowRect(h, &mut r).map_err(|e| e.to_string())?;
            r
        };
        let (w, hh) = ((r.right - r.left).max(1), (r.bottom - r.top).max(1));
        let screen = GetDC(None);
        let mem = CreateCompatibleDC(Some(screen));
        let bmp = CreateCompatibleBitmap(screen, w, hh);
        let old = SelectObject(mem, bmp.into());
        let ok = match method {
            "screen" => BitBlt(mem, 0, 0, w, hh, Some(screen), r.left, r.top, SRCCOPY).is_ok(),
            "print" => PrintWindow(h, mem, PRINT_WINDOW_FLAGS(0)).as_bool(),
            _ => PrintWindow(h, mem, PRINT_WINDOW_FLAGS(2)).as_bool(),
        };
        let mut bi = BITMAPINFO::default();
        bi.bmiHeader.biSize = std::mem::size_of::<BITMAPINFOHEADER>() as u32;
        bi.bmiHeader.biWidth = w;
        bi.bmiHeader.biHeight = -hh; // top-down
        bi.bmiHeader.biPlanes = 1;
        bi.bmiHeader.biBitCount = 32;
        bi.bmiHeader.biCompression = BI_RGB.0;
        let mut buf = vec![0u8; (w * hh * 4) as usize];
        let lines = GetDIBits(mem, bmp, 0, hh as u32, Some(buf.as_mut_ptr() as *mut _), &mut bi, DIB_RGB_COLORS);
        SelectObject(mem, old);
        let _ = DeleteObject(bmp.into());
        let _ = DeleteDC(mem);
        ReleaseDC(None, screen);
        if !ok {
            return Err(format!("{method} returned FALSE"));
        }
        if lines == 0 {
            return Err("GetDIBits failed".into());
        }
        Ok(Pic { w: w as u32, h: hh as u32, rgb: bgra_to_rgb(&buf, w as u32, hh as u32, w as usize * 4) })
    }
}

// ------------------------------------------------------------------ WGC

struct Wgc {
    d3d: ID3D11Device,
    ctx: ID3D11DeviceContext,
    device: IDirect3DDevice,
    border: Option<bool>,
}

impl Wgc {
    fn new(border: Option<bool>) -> windows::core::Result<Self> {
        unsafe {
            let mut d3d = None;
            let mut ctx = None;
            D3D11CreateDevice(None, D3D_DRIVER_TYPE_HARDWARE, HMODULE::default(), D3D11_CREATE_DEVICE_BGRA_SUPPORT, None, D3D11_SDK_VERSION, Some(&mut d3d), None, Some(&mut ctx))?;
            let d3d = d3d.unwrap();
            let dxgi: IDXGIDevice = d3d.cast()?;
            let device: IDirect3DDevice = CreateDirect3D11DeviceFromDXGIDevice(&dxgi)?.cast()?;
            Ok(Wgc { d3d, ctx: ctx.unwrap(), device, border })
        }
    }

    fn item(h: HWND) -> windows::core::Result<GraphicsCaptureItem> {
        let interop = factory::<GraphicsCaptureItem, IGraphicsCaptureItemInterop>()?;
        unsafe { interop.CreateForWindow(h) }
    }

    fn session(&self, item: &GraphicsCaptureItem, buffers: i32) -> windows::core::Result<(Direct3D11CaptureFramePool, GraphicsCaptureSession)> {
        let pool = Direct3D11CaptureFramePool::CreateFreeThreaded(&self.device, DirectXPixelFormat::B8G8R8A8UIntNormalized, buffers, item.Size()?)?;
        let session = pool.CreateCaptureSession(item)?;
        let _ = session.SetIsCursorCaptureEnabled(false);
        if let Some(b) = self.border {
            session.SetIsBorderRequired(b)?;
        }
        session.StartCapture()?;
        Ok((pool, session))
    }

    /// Copy a frame's texture into memory (the frame may be smaller than the pool's buffer).
    fn read(&self, frame: &windows::Graphics::Capture::Direct3D11CaptureFrame) -> windows::core::Result<Pic> {
        unsafe {
            let size = frame.ContentSize()?;
            let access: IDirect3DDxgiInterfaceAccess = frame.Surface()?.cast()?;
            let tex: ID3D11Texture2D = access.GetInterface()?;
            let mut desc = D3D11_TEXTURE2D_DESC::default();
            tex.GetDesc(&mut desc);
            desc.Usage = D3D11_USAGE_STAGING;
            desc.BindFlags = 0;
            desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ.0 as u32;
            desc.MiscFlags = 0;
            desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
            let mut staging = None;
            self.d3d.CreateTexture2D(&desc, None, Some(&mut staging))?;
            let staging = staging.unwrap();
            self.ctx.CopyResource(&staging, &tex);
            let mut map = D3D11_MAPPED_SUBRESOURCE::default();
            self.ctx.Map(&staging, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
            let (w, h) = ((size.Width as u32).min(desc.Width), (size.Height as u32).min(desc.Height));
            let data = std::slice::from_raw_parts(map.pData as *const u8, map.RowPitch as usize * h as usize);
            let rgb = bgra_to_rgb(data, w, h, map.RowPitch as usize);
            self.ctx.Unmap(&staging, 0);
            Ok(Pic { w, h, rgb })
        }
    }

    /// One-shot: item, pool, session, first frame, copy. Everything inside the clock.
    fn shot(&self, h: HWND) -> Result<Pic, String> {
        let item = Wgc::item(h).map_err(|e| format!("CreateForWindow: {e}"))?;
        let (pool, session) = self.session(&item, 1).map_err(|e| format!("session: {e}"))?;
        let t = Instant::now();
        let r = loop {
            if let Ok(frame) = pool.TryGetNextFrame() {
                break self.read(&frame).map_err(|e| format!("read: {e}"));
            }
            if t.elapsed() > ONESHOT_TIMEOUT {
                break Err("timeout: no frame within 2000 ms".into());
            }
            std::thread::sleep(Duration::from_micros(250));
        };
        let _ = session.Close();
        let _ = pool.Close();
        r
    }
}

// ------------------------------------------------------------------ output

fn save_png(path: &str, p: &Pic) {
    let f = std::fs::File::create(path).expect("create png");
    let mut enc = png::Encoder::new(std::io::BufWriter::new(f), p.w, p.h);
    enc.set_color(png::ColorType::Rgb);
    enc.set_depth(png::BitDepth::Eight);
    enc.write_header().unwrap().write_image_data(&p.rgb).unwrap();
}

fn line(i: usize, method: &str, kind: &str, ms: f64, t_ms: f64, r: &Result<Pic, String>, file: Option<&str>, extra: &str) {
    let (ok, w, h, err) = match r {
        Ok(p) => (true, p.w, p.h, String::new()),
        Err(e) => (false, 0, 0, e.clone()),
    };
    println!(
        "{{\"i\":{i},\"method\":\"{method}\",\"kind\":\"{kind}\",\"ok\":{ok},\"ms\":{ms:.3},\"t_ms\":{t_ms:.1},\"w\":{w},\"h\":{h},\"file\":{},\"err\":{}{extra}}}",
        file.map(json_str).unwrap_or("null".into()),
        json_str(&err)
    );
}

fn border() -> Option<bool> {
    arg("--border").map(|b| b == "on")
}

fn main() {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        CoInitializeEx(None, COINIT_MULTITHREADED).ok().expect("CoInitializeEx");
    }
    let cmd = std::env::args().nth(1).unwrap_or_default();
    match cmd.as_str() {
        "shot" => shot(),
        "stream" => stream(),
        "ladder" => ladder(),
        _ => {
            eprintln!("usage: capture shot|stream|ladder ...");
            std::process::exit(2)
        }
    }
}

fn shot() {
    let h = target();
    let method = arg("--method").unwrap_or("wgc".into());
    let n: usize = arg("--n").map(|s| s.parse().unwrap()).unwrap_or(1);
    let out = arg("--out");
    let start = Instant::now();
    let wgc = if method == "wgc" {
        // CLOCK START/STOP: device creation, reported separately (once per process)
        let t = Instant::now();
        let w = Wgc::new(border()).expect("D3D11 device");
        eprintln!("{{\"device_ms\":{:.3}}}", t.elapsed().as_secs_f64() * 1000.0);
        Some(w)
    } else {
        None
    };
    for i in 0..n {
        // CLOCK START: capture
        let t = Instant::now();
        let r = match &wgc {
            Some(w) => w.shot(h),
            None => gdi(h, &method),
        };
        let ms = t.elapsed().as_secs_f64() * 1000.0;
        // CLOCK STOP: capture (pixels in memory)
        let file = out.as_ref().filter(|_| i == 0).cloned();
        if let (Some(f), Ok(p)) = (&file, &r) {
            save_png(f, p);
        }
        line(i, &method, if i == 0 { "cold" } else { "warm" }, ms, start.elapsed().as_secs_f64() * 1000.0, &r, file.as_deref(), &format!(",\"window\":{}", window_state(h)));
    }
}

/// Sustained capture, as the spec's observed-run viewport does: one session for
/// the whole time. Every --every-ms the newest frame (if any arrived since the
/// last tick) is taken: "fresh"; if none arrived: "unchanged" (WGC's way of
/// saying nothing changed). Every fresh frame is saved for dHash.
fn stream() {
    let h = target();
    let secs: f64 = arg("--secs").map(|s| s.parse().unwrap()).unwrap_or(30.0);
    let every = Duration::from_secs_f64(arg("--every-ms").map(|s| s.parse::<f64>().unwrap()).unwrap_or(500.0) / 1000.0);
    let dir = arg("--dir").expect("--dir");
    std::fs::create_dir_all(&dir).unwrap();
    let wgc = Wgc::new(border()).expect("D3D11 device");
    let item = match Wgc::item(h) {
        Ok(i) => i,
        Err(e) => {
            line(0, "wgc", "stream", 0.0, 0.0, &Err(format!("CreateForWindow: {e}")), None, "");
            return;
        }
    };
    let (pool, session) = match wgc.session(&item, 2) {
        Ok(x) => x,
        Err(e) => {
            line(0, "wgc", "stream", 0.0, 0.0, &Err(format!("session: {e}")), None, "");
            return;
        }
    };
    println!("{{\"ready\":true}}");
    let start = Instant::now();
    let ticks = (secs / every.as_secs_f64()).round() as usize;
    for i in 0..ticks {
        let due = start + every * (i as u32 + 1);
        if let Some(d) = due.checked_duration_since(Instant::now()) {
            std::thread::sleep(d);
        }
        // CLOCK START: drain the pool, keep the newest frame
        let t = Instant::now();
        let mut newest = None;
        let mut n = 0;
        while let Ok(f) = pool.TryGetNextFrame() {
            n += 1;
            newest = Some(f);
        }
        let t_ms = start.elapsed().as_secs_f64() * 1000.0;
        match newest {
            Some(f) => {
                let rel = f.SystemRelativeTime().map(|t| t.Duration as f64 / 10_000.0).unwrap_or(-1.0);
                let r = wgc.read(&f).map_err(|e| e.to_string());
                let ms = t.elapsed().as_secs_f64() * 1000.0;
                // CLOCK STOP
                let file = format!("{dir}/frame-{i:03}.png");
                if let Ok(p) = &r {
                    save_png(&file, p);
                }
                line(i, "wgc", "fresh", ms, t_ms, &r, Some(&file), &format!(",\"frames\":{n},\"frame_rel_ms\":{rel:.1},\"window\":{}", window_state(h)));
            }
            None => line(i, "wgc", "unchanged", t.elapsed().as_secs_f64() * 1000.0, t_ms, &Err(String::new()), None, &format!(",\"frames\":0,\"window\":{}", window_state(h))),
        }
    }
    let _ = session.Close();
    let _ = pool.Close();
}

/// Task 6 launch ladder: wait for a visible window whose title contains --title,
/// then one-shot capture every --every-ms for --secs, saving each frame.
fn ladder() {
    let t = arg("--title").expect("--title");
    let secs: f64 = arg("--secs").map(|s| s.parse().unwrap()).unwrap_or(2.0);
    let every = Duration::from_secs_f64(arg("--every-ms").map(|s| s.parse::<f64>().unwrap()).unwrap_or(50.0) / 1000.0);
    let dir = arg("--dir").expect("--dir");
    std::fs::create_dir_all(&dir).unwrap();
    let wgc = Wgc::new(border()).expect("D3D11 device");
    println!("{{\"ready\":true}}");
    let w0 = Instant::now();
    let h = loop {
        if let Some(h) = find_title(&t) {
            break h;
        }
        if w0.elapsed() > Duration::from_secs(30) {
            eprintln!("window never appeared");
            std::process::exit(1)
        }
        std::thread::sleep(Duration::from_millis(5));
    };
    let start = Instant::now();
    let mut i = 0;
    while start.elapsed().as_secs_f64() < secs {
        let due = start + every * i as u32;
        if let Some(d) = due.checked_duration_since(Instant::now()) {
            std::thread::sleep(d);
        }
        let tc = Instant::now();
        let t_ms = start.elapsed().as_secs_f64() * 1000.0;
        let r = wgc.shot(h);
        let ms = tc.elapsed().as_secs_f64() * 1000.0;
        let file = format!("{dir}/frame-{i:03}.png");
        if let Ok(p) = &r {
            save_png(&file, p);
        }
        line(i, "wgc", "ladder", ms, t_ms, &r, Some(&file), "");
        i += 1;
    }
}
