//! windows-hidden-desktop: a window whose pixels and received messages we control.
//!
//!   testwin --mode gdi|flip --title T --log F [--x X --y Y --w W --h H]
//!
//! gdi:  repaints with GDI every 50 ms: magenta left half, green right half, a white
//!       bar whose position follows the clock (so frames differ), the elapsed seconds.
//! flip: the same picture through a D3D11 flip-model swap chain (FLIP_DISCARD). Each
//!       second logs how many Present calls returned each HRESULT
//!       (0x087A0001 = DXGI_STATUS_OCCLUDED: "nobody can see this").
//!
//! Every key, char and mouse message is logged with the live key state, plus what the
//! window thinks of focus. Used for the PostMessage and SendInput tests.

use std::collections::BTreeMap;
use std::io::Write;
use std::sync::Mutex;
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::OnceLock;
use std::time::Instant;

use windows::Win32::Foundation::*;
use windows::Win32::Graphics::Direct3D::*;
use windows::Win32::Graphics::Direct3D11::*;
use windows::Win32::Graphics::Dxgi::Common::*;
use windows::Win32::Graphics::Dxgi::*;
use windows::Win32::Graphics::Gdi::*;
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::HiDpi::*;
use windows::Win32::UI::Input::KeyboardAndMouse::*;
use windows::Win32::UI::WindowsAndMessaging::*;
use windows::core::*;

static LOG: Mutex<Option<std::fs::File>> = Mutex::new(None);
static START: OnceLock<Instant> = OnceLock::new();
static PAINTS: AtomicU64 = AtomicU64::new(0);

fn arg(name: &str) -> Option<String> {
    let a: Vec<String> = std::env::args().collect();
    a.iter().position(|x| x == name).and_then(|i| a.get(i + 1).cloned())
}

fn log(s: String) {
    if let Some(f) = LOG.lock().unwrap().as_mut() {
        let _ = writeln!(f, "{s}");
        let _ = f.flush();
    }
}

fn secs() -> f64 {
    START.get().unwrap().elapsed().as_secs_f64()
}

fn hwval(h: HWND) -> isize {
    h.0 as isize
}

fn msg_name(m: u32) -> Option<&'static str> {
    Some(match m {
        WM_KEYDOWN => "WM_KEYDOWN",
        WM_KEYUP => "WM_KEYUP",
        WM_CHAR => "WM_CHAR",
        WM_SYSKEYDOWN => "WM_SYSKEYDOWN",
        WM_LBUTTONDOWN => "WM_LBUTTONDOWN",
        WM_LBUTTONUP => "WM_LBUTTONUP",
        WM_SETFOCUS => "WM_SETFOCUS",
        WM_KILLFOCUS => "WM_KILLFOCUS",
        WM_ACTIVATE => "WM_ACTIVATE",
        _ => return None,
    })
}

unsafe extern "system" fn wndproc(h: HWND, m: u32, w: WPARAM, l: LPARAM) -> LRESULT {
    unsafe {
        if let Some(n) = msg_name(m) {
            log(format!(
                "{{\"t\":{:.3},\"msg\":\"{n}\",\"w\":{},\"l\":{},\"ctrl_key\":{},\"ctrl_async\":{},\"focus\":{},\"active\":{},\"fg\":{}}}",
                secs(),
                w.0,
                l.0,
                (GetKeyState(0x11) as u16) >> 15,
                (GetAsyncKeyState(0x11) as u16) >> 15,
                hwval(GetFocus()),
                hwval(GetActiveWindow()),
                hwval(GetForegroundWindow())
            ));
        }
        match m {
            WM_PAINT => {
                let mut ps = PAINTSTRUCT::default();
                let dc = BeginPaint(h, &mut ps);
                let mut r = RECT::default();
                let _ = GetClientRect(h, &mut r);
                let (ww, hh) = (r.right, r.bottom);
                let a = CreateSolidBrush(COLORREF(0x00A000FF)); // magenta #ff00a0 (BGR)
                let b = CreateSolidBrush(COLORREF(0x0040C000)); // green #00c040
                let c = CreateSolidBrush(COLORREF(0x00FFFFFF));
                FillRect(dc, &RECT { left: 0, top: 0, right: ww / 2, bottom: hh }, a);
                FillRect(dc, &RECT { left: ww / 2, top: 0, right: ww, bottom: hh }, b);
                let t = secs();
                let x = ((t * 100.0) as i32) % ww.max(1);
                FillRect(dc, &RECT { left: x, top: hh / 2, right: x + 20, bottom: hh / 2 + 40 }, c);
                let s: Vec<u16> = format!("{t:.2}").encode_utf16().collect();
                let _ = TextOutW(dc, 10, 10, &s);
                let _ = DeleteObject(a.into());
                let _ = DeleteObject(b.into());
                let _ = DeleteObject(c.into());
                let _ = EndPaint(h, &ps);
                PAINTS.fetch_add(1, Ordering::Relaxed);
                LRESULT(0)
            }
            WM_TIMER => {
                let _ = InvalidateRect(Some(h), None, false);
                LRESULT(0)
            }
            WM_ERASEBKGND => LRESULT(1),
            WM_DESTROY => {
                PostQuitMessage(0);
                LRESULT(0)
            }
            _ => DefWindowProcW(h, m, w, l),
        }
    }
}

fn run_flip(h: HWND, w: u32, hh: u32) -> Result<()> {
    unsafe {
        let mut d3d = None;
        let mut ctx = None;
        D3D11CreateDevice(None, D3D_DRIVER_TYPE_HARDWARE, HMODULE::default(), D3D11_CREATE_DEVICE_BGRA_SUPPORT, None, D3D11_SDK_VERSION, Some(&mut d3d), None, Some(&mut ctx))?;
        let d3d: ID3D11Device = d3d.unwrap();
        let ctx1: ID3D11DeviceContext1 = ctx.unwrap().cast()?;
        let dxgi: IDXGIDevice = d3d.cast()?;
        let factory: IDXGIFactory2 = dxgi.GetAdapter()?.GetParent()?;
        let desc = DXGI_SWAP_CHAIN_DESC1 {
            Width: w,
            Height: hh,
            Format: DXGI_FORMAT_B8G8R8A8_UNORM,
            SampleDesc: DXGI_SAMPLE_DESC { Count: 1, Quality: 0 },
            BufferUsage: DXGI_USAGE_RENDER_TARGET_OUTPUT,
            BufferCount: 2,
            SwapEffect: DXGI_SWAP_EFFECT_FLIP_DISCARD,
            ..Default::default()
        };
        let sc = factory.CreateSwapChainForHwnd(&d3d, h, &desc, None, None)?;
        log("{\"flip\":\"swapchain created\"}".into());
        let tex: ID3D11Texture2D = sc.GetBuffer(0)?;
        let mut rtv = None;
        d3d.CreateRenderTargetView(&tex, None, Some(&mut rtv))?;
        let rtv = rtv.unwrap();
        let mut counts: BTreeMap<String, u64> = BTreeMap::new();
        let mut last = Instant::now();
        let mut msg = MSG::default();
        loop {
            while PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE).as_bool() {
                if msg.message == WM_QUIT {
                    return Ok(());
                }
                let _ = TranslateMessage(&msg);
                DispatchMessageW(&msg);
            }
            let (wi, hi) = (w as i32, hh as i32);
            let x = ((secs() * 100.0) as i32) % wi.max(1);
            ctx1.ClearView(&rtv, &[1.0, 0.0, 0.627, 1.0], Some(&[RECT { left: 0, top: 0, right: wi / 2, bottom: hi }]));
            ctx1.ClearView(&rtv, &[0.0, 0.753, 0.251, 1.0], Some(&[RECT { left: wi / 2, top: 0, right: wi, bottom: hi }]));
            ctx1.ClearView(&rtv, &[1.0, 1.0, 1.0, 1.0], Some(&[RECT { left: x, top: hi / 2, right: x + 20, bottom: hi / 2 + 40 }]));
            let hr = sc.Present(1, DXGI_PRESENT(0));
            *counts.entry(format!("0x{:08X}", hr.0 as u32)).or_default() += 1;
            std::thread::sleep(std::time::Duration::from_millis(15));
            if last.elapsed().as_secs_f64() >= 1.0 {
                last = Instant::now();
                let parts: Vec<String> = counts.iter().map(|(k, v)| format!("\"{k}\":{v}")).collect();
                log(format!("{{\"t\":{:.3},\"present\":{{{}}}}}", secs(), parts.join(",")));
            }
        }
    }
}

fn main() -> Result<()> {
    unsafe {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
        START.set(Instant::now()).unwrap();
        let mode = arg("--mode").unwrap_or("gdi".into());
        let title = arg("--title").unwrap_or("WHD-TEST".into());
        *LOG.lock().unwrap() = Some(std::fs::File::create(arg("--log").expect("--log")).unwrap());
        let (x, y, w, hh): (i32, i32, i32, i32) = (
            arg("--x").map_or(100, |s| s.parse().unwrap()),
            arg("--y").map_or(100, |s| s.parse().unwrap()),
            arg("--w").map_or(640, |s| s.parse().unwrap()),
            arg("--h").map_or(400, |s| s.parse().unwrap()),
        );
        let inst: HINSTANCE = GetModuleHandleW(None)?.into();
        let cn = w!("WhdTestWin");
        let wc = WNDCLASSW {
            style: CS_HREDRAW | CS_VREDRAW,
            lpfnWndProc: Some(wndproc),
            hInstance: inst,
            lpszClassName: cn,
            hCursor: LoadCursorW(None, IDC_ARROW)?,
            ..Default::default()
        };
        RegisterClassW(&wc);
        let t: Vec<u16> = title.encode_utf16().chain(Some(0)).collect();
        // flip-model chains have no redirection bitmap, the way modern renderers run.
        let exstyle = if mode == "flip" { WS_EX_NOREDIRECTIONBITMAP } else { WINDOW_EX_STYLE(0) };
        let h = CreateWindowExW(exstyle, cn, PCWSTR(t.as_ptr()), WS_OVERLAPPEDWINDOW | WS_VISIBLE, x, y, w, hh, None, None, Some(inst), None)?;
        let _ = ShowWindow(h, SW_SHOW);
        log(format!("{{\"start\":true,\"mode\":\"{mode}\",\"hwnd\":{}}}", hwval(h)));
        if mode == "flip" {
            let mut r = RECT::default();
            GetClientRect(h, &mut r)?;
            if let Err(e) = run_flip(h, r.right as u32, r.bottom as u32) {
                log(format!("{{\"flip_error\":\"{e}\"}}"));
            }
            return Ok(());
        }
        SetTimer(Some(h), 1, 50, None);
        let mut msg = MSG::default();
        let mut last = Instant::now();
        while GetMessageW(&mut msg, None, 0, 0).as_bool() {
            let _ = TranslateMessage(&msg);
            DispatchMessageW(&msg);
            if last.elapsed().as_secs_f64() >= 1.0 {
                last = Instant::now();
                log(format!("{{\"t\":{:.3},\"paints\":{}}}", secs(), PAINTS.load(Ordering::Relaxed)));
            }
        }
        Ok(())
    }
}
