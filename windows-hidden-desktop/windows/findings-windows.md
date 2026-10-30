# Findings — windows-hidden-desktop, Windows round

**Who:** Rudra (run unattended by Claude Code, 2026-10-30)
**Code:** `code/` here. Runner `code/run_windows.py`, capture tool `code/hdcap/`, test window `code/testwin/`.
**Status:** findings written

**What this round is.** The brief's own questions, on Windows, on one laptop. `SwitchDesktop` was never called. The desktop stayed `Default` as the input desktop throughout, and the screen was never locked, so **nothing here says what happens on a locked screen, with the display off, over Remote Desktop, or on another GPU.** See "What was not tested".

---

## Machines

| Label | OS and exact version | Session type (Linux) | CPU | RAM | Screen resolution and scaling | Notes |
|---|---|---|---|---|---|---|
| A-win | Windows 11 Home 25H2, build 26200.9711 | — | Intel Core Ultra 5 125H, Intel Graphics | 7.5 GB | 1920×1080, 150% | **On battery** (84% at the start). Main account, normal user, not elevated. The user's Chrome and VS Code were open throughout |

**App versions:** Notepad 11.2607.14.0, Paint 11.2605.81.0, Calculator 11.2607.0.0, LibreOffice 26.8.1.1, Chrome 156.0.8078.47, VS Code 1.143.1. Details are in `data/machine.txt`.

**VS Code was a private copy** of the same version, with its mutex name changed in `product.json`. The installed copy could not start on any desktop during the run (F16).

**Nobody watched the screen.** "Nothing appeared" below means a watcher on the user's desktop logged nothing. Nobody listened either: sound was read from the output meter.

---

## Short answer

**Yes, a window on the hidden desktop can be photographed, and that is the main result.** `PrintWindow` with `PW_RENDERFULLCONTENT` returned correct, live pictures of all six apps that ran there, including Chrome and VS Code, in 22–66 ms. Windows Graphics Capture, the only path the spec allows, refuses every one of them at once. So the spec is right that its own path yields no frames, and wrong that nothing else can: "no choice of capture API resolves this" and "nothing can photograph a frame that was never drawn" do not hold, because the frames are drawn.

Other results that change the design:

1. **The capture probe as specified would record "does not render" for every app** (F2), which sends any app that needs pixels onto the user's screen for a reason that is not true.
2. **Chromium does not stop drawing on the hidden desktop.** It reports `visible` and runs at 60 frames a second, even fully covered by another window there. It stops only when minimised (F3).
3. **Every UIA action costs about 2 seconds there, against about 2 ms on the user's desktop.** One flag removes it: `IUIAutomation2.AutoSetFocus = false` took Notepad's `SetValue` from 2,005 ms to 1.4 ms, still 10 of 10 (F8).
4. **Posted keystrokes reach Chromium and Electron,** which the spec says see none (F10), and **modifier chords can be delivered** with `AttachThreadInput` and `SetKeyboardState`, which the spec says has no path (F11).
5. **Calculator, a packaged UWP app, cannot be placed there by any route tried** and opens on the user's screen (F6). Sound also reaches the user's speakers (F14).

The clipboard is shared, as the spec says (F12).

---

## The brief's questions

| Question | Answer | Where |
|---|---|---|
| Q1 Which apps launch there? | Notepad, Paint, LibreOffice Calc, Chrome, VS Code and Explorer do. Calculator opens on the user's desktop | F6 |
| Q2 Can UIA read and press? | Yes, from a thread attached to that desktop. Not from a thread that is not. Actions cost 2 s unless `AutoSetFocus` is off | F7, F8 |
| Q3 Can it be photographed? | **Yes, through `PrintWindow` with `PW_RENDERFULLCONTENT`, and through CDP in browsers. Not through Windows Graphics Capture,** which fails in under 120 ms rather than timing out | F1, F2, F5 |
| Q4 Does fake input reach it? | `SendInput` no: refused, error 5. `PostMessage` yes, for Notepad's edit control, LibreOffice, Chrome and VS Code. Paint no | F9, F10, F11 |
| Q5 Is the clipboard shared? | Yes, both ways, 50 of 50 | F12 |
| Q6 Does anything leak? | No window, taskbar button or focus change from the six apps. Calculator does all three. Sound does reach the output | F14 |

### The launch table

| App | Launcher exit | On hidden desktop, of n | On user's desktop, of n | Listed by `EnumDesktopWindows` |
|---|---|---|---|---|
| Notepad (packaged, Windows 11) | still running | 5/5 | 0/5 | yes, class `Notepad` |
| Calculator (`calc.exe`) | 0 | 0/5 | **5/5** | no |
| Paint (packaged) | still running | 5/5 | 0/5 | yes, `MSPaintApp` |
| LibreOffice Calc | still running | 5/5 | 0/5 | yes, `SALFRAME` |
| Chrome, fresh profile | still running | 5/5 | 0/5 | yes, `Chrome_WidgetWin_1` |
| VS Code, fresh profile | still running | 5/5 | 0/5 | yes, `Chrome_WidgetWin_1` |
| Explorer, `explorer.exe <folder>` | 1 | 3/3 | 0/3 | yes, `CabinetWClass` |
| Explorer, `/separate,` | 1 | 3/3 | 0/3 | yes, `CabinetWClass` |

### The capability table

Attached thread, except where the row says. "Correct" means looked at, or matched on known colours.

| App | UIA read (nodes) | UIA set | UIA press | `printfull` | `SendInput` | `PostMessage` keys |
|---|---|---|---|---|---|---|
| Our GDI window | — | — | — | correct, 11 of 11 pictures differ | no | 10/10 |
| Our flip-model window | — | — | — | correct, 11 of 11 differ | not tried | not tried |
| Notepad | 68 | 10/10 | File menu | correct | no (0/30 from hidden contexts, and controls) | 10/10 to `RichEditD2DPT`, 0/10 to the top window |
| Paint | 232 | no value field used | File menu | correct | not tried | not tried. Posted drag: no change |
| LibreOffice Calc | 198 | 10/10, a toolbar box, not a cell (F7) | File menu | correct | not tried | typed into cells, seen in 2 pictures |
| Chrome | 195 | 10/10 | button pressed once, page's own counter 0→1 | correct, 11 of 11 differ | not tried | 10/10 |
| VS Code | 245 | 0/10, `0x80131509` | File menu | correct once loaded (F4) | not tried | 10/10 |
| Explorer | 183 | no value field used | Sort menu, 17→209 nodes | correct | not tried | not tried |
| Calculator | not on the hidden desktop | | | | | |

---

## Findings

### F1 — Windows on the hidden desktop can be photographed · **Contradicts**

- **The spec says:** `replay-engine.md`, "Windows desktop placement": "The second Desktop isolates input beautifully and photographs nothing." And "with no composition for the desktop, there is no surface for any capture path to read", "why no choice of capture API resolves this", "Nothing can photograph a frame that was never drawn."
- **What we measured or saw:** `PrintWindow(hwnd, PW_RENDERFULLCONTENT)`, 3 of 3 per app, from an attached thread and from a process started there. 24 of 24 in each context, across 8 windows.

  | App | `printfull` | `PrintWindow(0)` | `BitBlt` from `GetWindowDC` | `WM_PRINT` | WGC |
  |---|---|---|---|---|---|
  | Our GDI window | **correct** | correct | correct | black | refused |
  | Our flip-model window | **correct** | black | call fails | black | refused |
  | Notepad | **correct** | black bars, text area real | same as (0) | black | refused |
  | Paint | **correct** | black | call fails | black | refused |
  | LibreOffice Calc | **correct** | mostly real | same as (0) | black | refused |
  | Chrome | **correct** | black | call fails | black | refused |
  | VS Code | **correct** once loaded | black | call fails | black | refused |
  | Explorer | **correct** | black bars | same as (0) | black | refused |

  - **It is live.** Our two windows and Chrome gave 11 distinct pictures of 11, one second apart, and the stopwatch in the picture was running (`data/pictures/chrome-printfull.png`).
  - **It sees changes.** Text set through UIA appears in Notepad's picture. Text posted into Calc appears in the picture (`data/pictures/post-libreoffice-down-up.png`).
  - **A flip-model swap chain is captured even though nobody can see it.** Our window's `Present` returned `DXGI_STATUS_OCCLUDED` (`0x087A0001`) on every call, and the picture still held its content.
  - **Cost:** 22–66 ms median per picture for the six apps ("Numbers"), against 93–136 ms for a one-shot WGC frame in the control on the user's desktop.
  - **Not captured:** a menu opened with UIA is a separate window. Notepad's picture after opening File shows the tab highlighted and no menu.
  - **From a thread that is not attached, none of this works:** `0x80070578`, invalid window handle, 0 of 24.
  - `BitBlt` from the hidden desktop's own screen DC returned false, 0 of 24. Desktop Duplication from there: `E_ACCESSDENIED`. `DwmRegisterThumbnail` succeeded and reported the right source size; we did not test whether a thumbnail draws.
- **How:** `run_windows.py capture`, `chrome`, `more_chrome`, plus looking at the pictures. Colours are known for our page and test window: 18.4% magenta on the page, 41% on the window.
- **What should change in the spec, if anything:** treat `PrintWindow` with `PW_RENDERFULLCONTENT` as the pixel path on this desktop. "Used nowhere in this system" (`replay-engine.md`, capture section) needs revisiting, and with it `needs_pixels` → interactive desktop. An app that needs both pixels and posted input could stay out of sight. Fact 2 may still be literally true: this round shows that pixels exist, not how.

### F2 — The capture probe as specified says "does not render" for everything · **Contradicts**

- **The spec says:** "The capture probe": it "captures one frame through Windows Graphics Capture, runs the degenerate test … and quits. It is bounded by `CAPTURE_PROBE_TIMEOUT_MS = 8000`; a timeout is recorded as 'does not render'".
- **What we measured or saw:** WGC on any hidden-desktop window, 5 launches per app, plus 16 of 16 refusals in each context in `capture`:
  - `IGraphicsCaptureItemInterop::CreateForWindow` **succeeds.**
  - `item.Size()` returns **0×0.**
  - `CreateFreeThreaded` with that size fails with `E_INVALIDARG`. Given the window's real size, it succeeds.
  - `CreateCaptureSession` then fails with `0x8007139F` ("not in the correct state").
  - So it fails in **60–115 ms and no frame is ever waited for.** The 8,000 ms bound is never reached, and a timeout is not how this shows up.
  - **Control:** the same code on the user's desktop gave a correct frame in 93–136 ms, `item_size` correct, for our two windows and Chrome.
- **How:** `run_windows.py probe`, `capture`, `chrome`. Stage-by-stage notes in the `notes` field of the raw lines.
- **What should change in the spec, if anything:** the probe would mark every app as not rendering on this build, so every app with a pixel step goes to the interactive desktop, against a false reason. Probe with `printfull`, then test freshness (F4). Treat WGC's refusal as the expected result here, not as a measurement of the app.

### F3 — Chromium keeps drawing on the hidden desktop, even covered · **Contradicts**

- **The spec says:** "Windows desktop placement", fact 3: "Applications actively stop drawing when they judge nobody is watching." It adds that this is documented for virtual desktops and overlap, not a `CreateDesktop` desktop, and that "a lone window on its own desktop is overlapped by nothing".
- **What we measured or saw:** a page counting `requestAnimationFrame`, measured over 2 s.

  | Chrome 156 | `visibilityState` | `hasFocus` | rAF/s | timer ticks/s | `printfull` pictures distinct |
  |---|---|---|---|---|---|
  | Hidden desktop, alone (n=2 each) | visible | true | 60 | 99 | 11 of 11 |
  | With `--disable-features=CalculateNativeWinOcclusion` etc. | visible | true | 60 | 99 | 11 of 11 |
  | `--disable-gpu` | visible | true | 60 | 100 | 11 of 11 |
  | `--disable-gpu-compositing` | visible | true | 60 | 100 | 11 of 11 |
  | **Fully covered by our 1920×1040 window, same hidden desktop** | visible | true | 60 | 99 | 6 of 6 |
  | **Minimised** | **hidden** | false | **0** | **1** | **1 of 6, 237×39, σ 0** |
  | Restored after that | visible | false | 60 | 99 | 6 of 6 |
  | Ordinary window with a tab strip | visible | true | 60 | 99 | 6 of 6 |
  | WebGL page, animated | | | 60 | | 6 of 6, colours correct |
  | **Control: on the user's desktop** | **hidden** | true, then false | **0** | **1.5** | 2 of 11 |

  - The control throttled itself. We did not look at what was covering it; the user's windows were open. So on this evidence **a Chrome window on the hidden desktop is more alive than one behind other windows on the real desktop.** Only one control run.
  - The spec's point that minimising hides a window is confirmed.
- **How:** `run_windows.py chrome`, `more_chrome`, with CDP `Runtime.evaluate`. Chrome started with `--app=` unless noted. Machine A-win.
- **What should change in the spec, if anything:** fact 3 does not apply on this desktop for Chrome 156. A run must keep windows there un-minimised. No flag is needed.

### F4 — The blank test passes wrong pictures, in two ways · **Spec silent**

- **The spec says:** "Artifact verification" gives the σ test; the probe uses it.
- **What we measured or saw:**
  - **`--disable-direct-composition` on Chrome:** `printfull` returned a **frozen white frame with black edges,** 1 distinct picture of 11, 2 runs of 2. The black edges lift σ to **32.5, "pass"**, and it shows nothing of the page. CDP and rAF were normal. See `data/pictures/chrome-no-dcomp-printfull.png`.
  - **VS Code while loading:** one `printfull` about every 900 ms from the window appearing, 3 fresh launches (`data/raw/vscode-timeline.jsonl`). The window appears at 2.7–2.9 s. **The test first passes at 4.3–4.9 s with an empty dark shell** (σ 22.6–23.9: `vscode-loading-1-printfull.png`, `vscode-loading-2-printfull.png`). The real content arrives at about 7.4–8.3 s (σ 24.7–24.9: `vscode-printfull.png`). So a probe that stops at the first pass records success on an empty window for 3 s, and the real picture comes close to the 8,000 ms bound.
  - **Paint's first frame** was "suspicious" (σ 1.44), 5 of 5, then σ 11.4 once settled.
- **How:** `run_windows.py probe`, `chrome`, and looking at them.
- **What should change in the spec, if anything:** σ cannot be the only check for this path. A probe could also require that two pictures taken apart show the app's own content, or compare against CDP in a browser. The same weakness was found in `photographing-one-window`.

### F5 — CDP capture works on the hidden desktop · **Confirms**

- **The spec says:** "Browser steps are not in it. CDP capture runs inside the browser process and works headless, occluded, and on any desktop."
- **What we measured or saw:** `Page.captureScreenshot` returned a correct picture 3 of 3, in every Chrome variant, 74–133 ms, 3 distinct of 3, including `--disable-direct-composition`, where `printfull` is wrong. VS Code too, with `--remote-debugging-port`: 87–96 ms, correct (`cdp-vscode.png`). On the throttled control window it also worked, and pictures still differed.
- **How:** `run_windows.py chrome`.
- **What should change in the spec, if anything:** nothing. Electron apps can be reached this way when started with the port.

### F6 — Six apps land there, and a packaged UWP app does not · **Confirms** the brief's worry, and **Spec silent**

- **The spec says:** "The capture probe" notes it is also "the check that the application comes up there at all." The brief asks whether UWP apps launch there.
- **What we measured or saw:** the launch table above.
  - **Notepad and Paint are packaged apps, and they land on the hidden desktop.** Being packaged is not the dividing line. Calculator is a UWP app with a frame host.
  - **Calculator cannot be placed there by anything tried,** 2 trials each:

    | Route | Result |
    |---|---|
    | `calc.exe` | On the user's desktop |
    | `explorer.exe shell:AppsFolder\…!App` | On the user's desktop |
    | `IApplicationActivationManager` from an attached thread | Returned S_OK and a process id, on the user's desktop |
    | `CalculatorApp.exe` directly from its package folder | Process started, no window, gone within 5 s |

  - **Explorer surprised us.** The launcher exits 1 and a window of a new `explorer.exe` opens on the hidden desktop. The user's shell, process 1976, was the same process at the end.
  - `UAC_InputIndicatorOverlayWnd`, owned by the user's `explorer.exe`, shows up on the new desktop by itself. A window list must ignore it.
- **How:** `run_windows.py launch`, `calc_routes`. Windows found with `EnumDesktopWindows`, polling every 20 ms.
- **What should change in the spec, if anything:** placement has to expect "launched here, appeared there". The launcher's exit code says nothing about it (0 for Calculator, 1 for Explorer that worked). We did not try the Settings app.

### F7 — UIA works from an attached thread, and only from there · **Confirms**

- **The spec says:** "Windows desktop placement", fact 1, and "An application running on it is fully present on the UI-tree plane — UIA enumerates it, invokes its buttons, reads its values exactly as on the visible desktop".
- **What we measured or saw:**
  - **Attached thread or a process started there:** whole-tree reads 14 of 14 per app. Notepad's tree has 68 nodes there and on the user's desktop. Times are in "Numbers".
  - **Unattached thread on the user's desktop:** `ElementFromHandle` fails at once, `0x80040201`, every app, every call.
  - **Set value:** Notepad and Chrome's field, 13 of 13 each with read-back. Text set in Notepad shows in its picture. VS Code's document offers `ValuePattern` but `SetValue` fails, `0x80131509`, 13 of 13.
  - **LibreOffice's 13 of 13 is not what it looks like.** Our tool took the first `Edit` in the tree, which is a toolbar box, not a cell. It read the token back, while the picture still shows "10 pt" (`uia-libreoffice-after-set.png`). So "set a value in a Calc cell through UIA" was not shown. A read-back alone would have called this a success.
  - **Press:** Notepad, Paint, LibreOffice, VS Code and Explorer menus opened, node counts rose (for example 54→111). Chrome's button pressed, and the page's own counter went 0→1.
  - COM must start after `SetThreadDesktop`: our tool runs COM in the multithreaded apartment, which makes no window for `SetThreadDesktop` to refuse.
- **How:** `run_windows.py uia`, with `code/uia_tool.py`. Tree walk through the raw view; children capped at 300 per node.
- **What should change in the spec, if anything:** nothing on reach. See F8 on speed.

### F8 — Every UIA action costs 2 s there, and `AutoSetFocus` removes it · **Contradicts**

- **The spec says:** "reads its values exactly as on the visible desktop" and describes UIA as working there without saying what it costs.
- **What we measured or saw:** median call time, n=10 per cell on the hidden desktop, n=5 on the user's.

  | Call | Hidden desktop, default | Hidden desktop, `AutoSetFocus = false` | User's desktop, default |
  |---|---|---|---|
  | Notepad `SetValue` | **2,005 ms** | **1.4 ms**, 10/10 read back | 1.9 ms |
  | LibreOffice `SetValue` | 2,016 ms | 6.8 ms, 10/10 | not run |
  | Chrome `SetValue` | 2,008 ms | 1.9 ms, 10/10 | failed, `0x80131509`, 5/5 |
  | Notepad File `Expand` | 2,010 ms | 2.7 ms, tree 54→110 | 3.4 ms |
  | LibreOffice File `Expand` | 2,058 ms | 31 ms, tree 192→232 | 51 ms |
  | VS Code File `Expand` | 2,012 ms | 4.5 ms, tree 231→326 | not run |

  - Reads pay nothing: the tree reads in "Numbers" match the user's desktop.
  - A routine of 50 UIA actions would spend 100 s here for nothing.
  - Chrome's `Invoke` on the button took 2,023 ms in its one good trial, and was not compared with the flag off: the button renames itself after the first press, so our later lookups found nothing.
  - **The cause is inferred:** UIA tries to focus the target first and waits for that to fail. We have the flag's effect, not the source.
  - Chrome on the user's desktop refused `SetValue` while throttled (F3). We did not chase why.
- **How:** `run_windows.py uiactl`, `press_time`, `autofocus`. `IUIAutomation2.AutoSetFocus` needs `CUIAutomation8`; the older class gives `E_NOINTERFACE`.
- **What should change in the spec, if anything:** S1 on the automation Desktop sets `AutoSetFocus = false`. Check whether any pattern needs focus when the flag is off: the ones here did not.

### F9 — `SendInput` from the hidden desktop is refused · **Confirms**

- **The spec says:** "Calling `SendInput` from a thread attached to the automation Desktop has two possible outcomes": refused, or misdirected to the user. It rules out the call either way, without an experiment.
- **What we measured or saw:** n=10 per context, a catcher window of ours verified as foreground before every send.

  | Called from | `SendInput` returned | Last error | Session hook saw | In catcher | In hidden window | In hidden Notepad |
  |---|---|---|---|---|---|---|
  | User's desktop (control) | 16 of 16 | 0 | 80 keys | **10/10** | 0 | 0 |
  | Attached thread | **0** | **5** | 0 | 0 | 0 | 0 |
  | Process started there | **0** | **5** | 0 | 0 | 0 | 0 |

  - A one-pixel mouse move: moved 3/3 from the control, 0/3 from each hidden context, error 5.
  - **On this build the outcome is refusal, not misdirection,** and the return value says so honestly.
- **How:** `run_windows.py sendinput`, `code/catcher.py` (a low-level hook counting injected keys; a real key press stops the stage, and there were 0).
- **What should change in the spec, if anything:** nothing: the spec's rule is the safe one, and one build is not proof for others, as it says.

### F10 — Posted keystrokes reach Chromium and Electron · **Contradicts**, and otherwise **Confirms**

- **The spec says:** "What posted messages cannot carry", item 2: "`GetAsyncKeyState`, `GetKeyState`, raw input … An application built this way sees no keys at all. Chromium, Electron and many modern UWP applications are in this class." And "`type` — one `WM_CHAR` per UTF-16 code unit … Posting both risks a double insertion".
- **What we measured or saw:** a random 8-letter token, n=10 per cell, read back through CDP or UIA.

  | App | Target window | `WM_CHAR` | `WM_KEYDOWN` + `WM_KEYUP` | Both together |
  |---|---|---|---|---|
  | Chrome, focused `<input>` | top-level | **10/10** | not run | 2/10 |
  | Chrome | `Chrome_RenderWidgetHostHWND` | **10/10** | **10/10** | 0–2/10, characters doubled (16 came out for 8) |
  | VS Code editor | top-level | **10/10** | not run | 2/10 |
  | VS Code | `Chrome_RenderWidgetHostHWND` | **10/10** | **10/10** | 0–2/10 |
  | Notepad | `RichEditD2DPT` | **10/10** | not run | not run |
  | Notepad | top-level | 0/10 | not run | not run |
  | LibreOffice Calc | `SALFRAME` | typed, seen in a picture | typed, Enter moved a cell, seen in a picture | not run |
  | Paint | `MSPaintView` and its bridge, a drag | no pixels changed, 1 run each | | |

  - The spec's advice to use `WM_CHAR` alone is confirmed: both together inserts twice.
  - **A posted click on Chrome's button registered 5 of 5** on `Chrome_RenderWidgetHostHWND`, and 0 of 5 on the top window. The app's focus was already set through CDP for the text tests.
  - **Paint is the `posted_input: silent` case the spec's capability record is for.**
  - **Our Calc read-back failed:** the text in a cell being edited is not in the UIA tree, so the first pass recorded 0/5 while the picture showed it arriving.
  - **`PostMessage` from an unattached thread worked just as well:** `WM_CHAR` gave the same results in every cell, 10 of 10 where the attached thread got 10 of 10, 0 of 10 on Notepad's top window. Compare `IsWindow`, false from that thread (F1). So a posted message does not need the attachment the spec describes.
  - We did not test the spec's own focus route, a posted click before typing, on a field without focus. Chrome's field had focus through `autofocus` and CDP.
- **How:** `run_windows.py post`, `key_variants`, `lo_paint`.
- **What should change in the spec, if anything:** remove Chromium and Electron from item 2's class for typing. Say that the target is often a child window, found through `EnumChildWindows`.

### F11 — Modifier chords can be delivered · **Contradicts**

- **The spec says:** "Modifier chords. An accelerator like `Ctrl`+`S` is resolved by the application's own `TranslateAccelerator`, which reads the live keyboard state … Where no menu equivalent exists, the step has no automation-Desktop path." And "`AttachThreadInput` (Win32, Windows 2000+) does not work across desktops".
- **What we measured or saw:**
  - **Posting `WM_KEYDOWN(VK_CONTROL)` changes nothing, as the spec says.** Our window read `GetKeyState(VK_CONTROL)` = 0 on the next key. In Notepad, a posted Ctrl+A did not select (1 of 1, the old text survived).
  - **`AttachThreadInput` works when the caller's thread is attached to the same hidden desktop,** which is not the across-desktops case the spec's sentence names, but does reach the target's queue as the spec says the engine cannot. It returned 1. `SetKeyboardState` then returned 1, and our window read `GetKeyState(VK_CONTROL)` = **1** on the posted key.
  - **A real chord worked:** Ctrl+A this way, then a posted `Q`, replaced Notepad's text **5 of 5.**
  - `GetAsyncKeyState` stayed 0, so an app that reads the asynchronous state would still see nothing.
- **How:** `run_windows.py post`. Key state is put back at once, and the thread detaches.
- **What should change in the spec, if anything:** `needs_user_session_input`'s chord clause may be narrower than it says. **Only Notepad and our window were tried,** and whether this has side effects on the user's own keyboard state was not measured, so test it more widely before relying on it.

### F12 — The clipboard and atom table are shared · **Confirms**

- **The spec says:** "The clipboard": "the second Desktop isolates input and windows, not the clipboard. In Win32 the clipboard and the atom table belong to the **window station**, and every desktop inside `WinSta0` shares one."
- **What we measured or saw:** user's desktop → hidden thread, → hidden process, hidden thread → user's desktop, hidden process → user's desktop, hidden thread → hidden process: **10 of 10 each.** A global atom added on the user's desktop was found from the hidden one, same number.
- **How:** `run_windows.py clip`, `code/input_tool.py`. The user's clipboard was saved in memory and restored (7 formats, not logged). Test tokens carried the formats that keep them out of clipboard history and cloud sync.
- **What should change in the spec, if anything:** nothing.

### F13 — A separate window station isolates the clipboard, and has no pixels · **Confirms** in part, **Spec silent** on the cost

- **The spec says:** "Genuine clipboard isolation on Windows requires a separate window station, which is only possible for an application the workflow launches itself." The copy ladder lists "a Windows app launched into our own window station".
- **What we measured or saw:**
  - **A named station is refused to a normal user:** `CreateWindowStationW("HabitWS")`, error 5. **Unnamed works** (a `Service-…` name is given).
  - **Clipboard isolated:** text set inside was not seen on the user's desktop, 1 trial.
  - Notepad, Chrome and LibreOffice all started there, and windows were listed from inside.
  - **Those windows are never visible:** `IsWindowVisible` false, and our window painted 0 times in its first 2 s (2 paints once captured).
  - **No usable pixels:** `printfull` and `PrintWindow(0)` both "succeed" with a flat black picture, σ 0, on all four. WGC: `CreateForWindow` itself fails, `0x80070057`.
  - **UIA reads work from inside:** Chrome 194 nodes, Calc 198. Calc `SetValue` read back, in **9.4 ms,** with `AutoSetFocus` on. Notepad exposed only 7 nodes there, its window frame.
- **How:** `code/winsta2.py`, `code/ws_probe.py`. One pass per app.
- **What should change in the spec, if anything:** an app on that rung has no screen at all, and Notepad's content was not reachable. Say that, and keep the rung for apps that are read structurally.

### F14 — Nothing visible leaks from six apps; Calculator does, and sound does · **Confirms** in part, **Spec silent** on sound

- **The spec says:** "It never renders to the user's screen and never interferes with their input".
- **What we measured or saw:** a watcher on the user's desktop logged every top-level window created and shown and every foreground change. Taskbar measured as its UIA node count. n=3 per app, 6 s from each launch.

  | App | Windows from new processes on the user's desktop | Foreground changes | Taskbar nodes |
  |---|---|---|---|
  | Notepad, Paint, LibreOffice, Chrome, VS Code, Explorer | **0** | **0** | 64 → 64 |
  | Calculator | **4,** including a shown `Windows.UI.Core.CoreWindow` | **1,** it took the foreground | 64 → **66** |

  - **Sound leaks.** A Chrome tone at gain 0.002 (near-silent, on purpose) on the hidden desktop opened an active audio session, and the default output's peak meter read 0.00065, 3 of 3.
  - **No capture border:** `PrintWindow` draws none, and WGC never started.
  - Not watched for: system toast notifications.
- **How:** `run_windows.py leakcheck`, `audio`, `code/leakwatch.py` (image, class and rectangle only, never a title). The user's own apps are excluded by process id, snapshotted at the start of each stage.
- **What should change in the spec, if anything:** decide whether a run's apps should be muted. Calculator-type apps need detecting before a run starts, as F6 says.

### F15 — A run can hand off to a copy on another desktop · **Spec silent**

- **The spec says:** the Linux side covers single-instance hand-off (`replay-engine.md`, "The Linux D-Bus re-grant"). We found nothing on it for Windows.
- **What we measured or saw:** a copy already running with the same profile on another desktop, then a launch on the hidden one. 3 trials each.

  | App | Copy on a second hidden desktop | Copy on the user's real desktop | Launcher exit |
  |---|---|---|---|
  | Notepad | New process on the hidden desktop | Same | still running |
  | Paint | New process on the hidden desktop | not run | still running |
  | **VS Code** | **New window on the other desktop,** none on hidden | not run | **0** |
  | **LibreOffice** | **New window on the other desktop,** none on hidden | not run | **0** |
  | Chrome | **No new window on either** | Same | **21** |

  So VS Code and LibreOffice would open on the user's screen if they share a profile with the user's copy, and the launcher reports success. On the real desktop that exact case was not tried, to keep from opening things there; the second desktop stands in. The brief's fresh-profile advice avoids all of it (F6, 0 of 5 leaks).
- **How:** `run_windows.py handoff`.
- **What should change in the spec, if anything:** treat "launcher exited 0 and no window appeared on this desktop" as a failed launch, the same conclusion as the Linux round's F5.

### F16 — A pending VS Code update blocks launch on any desktop · **Spec silent**

- **The spec says:** the probe's timeout means "does not render".
- **What we measured or saw:** the user's VS Code had downloaded an update, and its installer was waiting for the app to close. A new `Code.exe` waited about 30 s on `vscode-updating`, then exited 1, 4 of 4 on the hidden desktop whatever the flags. On the user's desktop, the control was still waiting at 30 s. No window on either. A private copy of the same version started in 2.8 s.
- **How:** `code/dbg_code.py`, logs in `data/raw/vscode-debug.jsonl`. We left the update alone.
- **What should change in the spec, if anything:** the probe would record this as a capability of the app and desktop. It should keep launch failures apart from pixel failures.

---

## Spec points 1–6, in the brief's numbering

| Point | Verdict |
|---|---|
| 1. Second desktop, input "scoped per-Desktop", never renders to the user's screen | **Confirmed** for six apps. Sound and UWP apps are exceptions (F6, F14) |
| 2. Fully present to UIA "exactly as on the visible desktop", "may produce no pixels at all" | Presence **confirmed.** "Exactly": **contradicted** (2 s, F8). No pixels: **contradicted** (F1) |
| 3. "No composition running against it", so no frames for WGC | No frames for WGC: **confirmed** (F2). That no capture path can read it: **contradicted** (F1). Whether DWM composes it: not established |
| 4. The capture probe, 8,000 ms | **Contradicted as a measurement:** it fails at once, for every app (F2) |
| 5. The clipboard is shared | **Confirmed** (F12) |
| 6. Never switched to | Kept to. Not tested |

---

## Numbers

Raw data is in `data/raw/` as one JSON line per trial. First launches are dropped from launch and first-frame rows.

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Window appears on the hidden desktop: Notepad | A-win | 4 | 392 | 371 | 479 | 371 | 479 | ms |
| Window appears: Paint | A-win | 4 | 545 | 517 | 571 | 517 | 571 | ms |
| Window appears: LibreOffice Calc | A-win | 4 | 2,843 | 2,761 | 3,046 | 2,761 | 3,046 | ms |
| Window appears: Chrome | A-win | 4 | 533 | 529 | 556 | 529 | 556 | ms |
| Window appears: VS Code (copy) | A-win | 4 | 2,769 | 2,632 | 2,873 | 2,632 | 2,873 | ms |
| Window appears: Explorer | A-win | 2 | 471 | 459 | 483 | 459 | 483 | ms |
| First non-degenerate `printfull`, from spawn: Notepad | A-win | 4 | 885 | 793 | 927 | 793 | 927 | ms |
| First non-degenerate: Paint | A-win | 4 | 1,286 | 1,216 | 1,355 | 1,216 | 1,355 | ms |
| First non-degenerate: LibreOffice Calc | A-win | 4 | 1,549 | 1,537 | 1,595 | 1,537 | 1,595 | ms |
| First non-degenerate: Chrome | A-win | 4 | 1,063 | 1,019 | 1,112 | 1,019 | 1,112 | ms |
| First non-degenerate: VS Code (an empty shell, F4) | A-win | 4 | 4,571 | 4,463 | 4,587 | 4,463 | 4,587 | ms |
| First non-degenerate: Explorer | A-win | 4 | 1,017 | 992 | 1,044 | 992 | 1,044 | ms |
| One `printfull`: Notepad | A-win | 3 | 28 | 23 | 53 | 23 | 53 | ms |
| One `printfull`: Paint | A-win | 3 | 35 | 32 | 38 | 32 | 38 | ms |
| One `printfull`: LibreOffice Calc | A-win | 3 | 22 | 21 | 29 | 21 | 29 | ms |
| One `printfull`: Chrome | A-win | 3 | 33 | 19 | 35 | 19 | 35 | ms |
| One `printfull`: VS Code | A-win | 3 | 34 | 33 | 42 | 33 | 42 | ms |
| One `printfull`: Explorer | A-win | 3 | 66 | 39 | 71 | 39 | 71 | ms |
| UIA whole-tree read: Notepad, 68 nodes | A-win | 10 | 63 | 60 | 67 | 60 | 67 | ms |
| UIA whole-tree read: Paint, 232 nodes | A-win | 10 | 197 | 177 | 215 | 173 | 216 | ms |
| UIA whole-tree read: LibreOffice Calc, 198 nodes | A-win | 10 | 264 | 259 | 266 | 257 | 268 | ms |
| UIA whole-tree read: Chrome, 195 nodes | A-win | 10 | 143 | 124 | 172 | 113 | 173 | ms |
| UIA whole-tree read: VS Code, 245 nodes | A-win | 10 | 173 | 160 | 239 | 157 | 320 | ms |
| UIA whole-tree read: Explorer, 183 nodes | A-win | 10 | 204 | 199 | 233 | 197 | 254 | ms |

The `printfull` times are 3 pictures each, so they are a rough size, not a distribution. All times were taken on battery. UIA action times are in F8.

---

## What was not tested

- **A locked screen, the display off, sleep, or Remote Desktop.** This is the biggest open question for a 3 a.m. run: the spec's concern is a desktop nobody sees, and here the user's desktop stayed the unlocked input desktop. Locking needs a person to unlock.
- **Another GPU, or another Windows build.** Intel integrated graphics on one laptop, 25H2 only. The spec is right that a list of what works could change between releases.
- **A monitor at another scale, or several monitors.**
- **Office.** Not installed, and it is the spec's own example of an app that could change renderer.
- **The Settings app** and other UWP apps. Calculator is the one sample of its kind.
- **Long runs.** The longest live run was 11 pictures over 11 s. Whether frequent `PrintWindow` disturbs an app was not measured.
- **`SwitchDesktop`,** on purpose.
- **Whether the picture is correct for every app state,** such as a video element or a popup window. Popups and menus are separate windows (F1).

---

## Things that did not work

- **VS Code, installed copy:** blocked by its own pending update (F16). A private copy with its mutex name changed was used instead.
- **`CreateWindowStationW` with a name:** error 5. Unnamed works (F13).
- **Reading Calc's in-progress cell text through UIA:** not there. The picture was the evidence (F10).
- **Our Chrome press with `AutoSetFocus` compared:** the button renames itself on press (F8).
- **`CUIAutomation`:** gives no `IUIAutomation2`. Use `CUIAutomation8`.
- **The first `winsta` pass** looked at the station from outside and saw nothing. `winsta2.py` looks from inside, and `data/raw/winsta.jsonl` is superseded on everything except the name refusal and the clipboard.

---

## Surprises and open questions

- Why does `printfull` work for a flip-model window whose `Present` says occluded? Our test shows it does, not why. If it depends on an implementation detail of DWM, a Windows update could change it. **That is the main risk in F1.**
- Is the Chromium result (F3) stable on discrete GPUs, where `Intermediate D3D Window` and direct composition may behave differently? `--disable-direct-composition` already breaks `printfull` here.
- Does the `AutoSetFocus` flag change behaviour for any pattern we did not try?
- Does `SetKeyboardState` on an attached queue affect anything outside it?

---

## How to re-run this

Needs Windows 11, Python 3.11 with `comtypes`, `numpy`, `pillow`, `psutil`, `pywin32`, Rust with the MSVC toolchain, and the apps above. Fresh profiles are made under `profiles/`. Notepad's session folders are renamed aside for the run and put back (`TabState`, `WindowState`). A pending VS Code update needs the copy in `vscode-copy/` (see F16). Close Notepad first: the runner refuses if it is open.

```powershell
cd code\hdcap; cargo build --release; cd ..\testwin; cargo build --release; cd ..
pip install --target pylib --no-deps pycaw
python leakwatch.py out\run\leakwatch.jsonl        # in its own window, for the whole run
python run_windows.py out\run machine
python run_windows.py out\run launch
python run_windows.py out\run probe notepad,calc,paint,libreoffice,chrome,vscode,explorer
python run_windows.py out\run capture notepad,calc,paint,libreoffice,chrome,vscode,explorer
python run_windows.py out\run chrome
python run_windows.py out\run uia notepad,paint,libreoffice,chrome,vscode,explorer-separate
python run_windows.py out\run uiactl notepad,chrome
python run_windows.py out\run autofocus
python run_windows.py out\run post notepad,paint,libreoffice,chrome,vscode
python run_windows.py out\run sendinput            # needs an idle machine; takes the foreground briefly
python run_windows.py out\run clip                 # saves and restores your clipboard
python run_windows.py out\run audio
python run_windows.py out\run handoff
python run_windows.py out\run followup
python run_windows.py out\run leakcheck notepad,paint,libreoffice,chrome,vscode,explorer,calc
python winsta2.py out\run
python vscode_timeline.py out\run
python analyze.py out\run > analysis.md
```

`explorer-separate` in `uia` looks for a button named "Home", which this Explorer does not have; `press_time` in `followup` uses "Sort".
