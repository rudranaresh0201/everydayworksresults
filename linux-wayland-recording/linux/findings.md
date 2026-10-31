# Findings — linux-wayland-recording

**Who:** Rudra
**Code:** private scratch repo `rudranaresh0201/everydayworksresults`, folder `linux-wayland-recording/linux/code/` (access on request). <fill in the commit after pushing>
**Status:** findings written

**What this round covers.** A real logged-in GNOME 50 Wayland session on one Linux laptop. The limits that matter when reading it:

1. **KDE was not tried.** The brief asks for it only "if you can". Every result here is GNOME's.
2. **The tier is not settled as a yes or no.** The keystroke listener registered without error on every run and delivered keys only some of the time. F7 gives the counts.
3. **Most input came from a driver, not from hands.** Pointer and keyboard were injected through Mutter's `org.gnome.Mutter.RemoteDesktop`, which reaches apps as ordinary Wayland input. Only the runs in F7 used a person's real keyboard.
4. **Menu items were picked by keyboard.** Menus were opened with a real click, then chosen with Down and Enter, because popups report positions relative to themselves. A pick with the mouse may send different events.
5. **`watching-the-mouse-and-keyboard` has not been done.** The brief asks for it first.
6. **Not tried:** gedit (not installed), a real Qt app, the no-code Accerciser first look in task 2, more than one monitor. Mapping rows 5, 7, 9, 11 and 16 were not exercised, and a refused restore token was not tested.

---

## Machines

| Label | OS and exact version | Session type | CPU | RAM | Screen | Notes |
|---|---|---|---|---|---|---|
| A-lw | Ubuntu 26.04.1, kernel 7.0.0-38, GNOME Shell 50.1 | Wayland, real login | Intel Core Ultra 5 125H | 6.8 GB | 1920×1080 at 125% (1536×864 logical) | Plugged in, balanced profile |
| A-lw-standin | The same machine | Headless GNOME Shell on a private bus | Same | Same | 1536×864, 100% | Used to debug the scripts and for the one Chrome scroll check in F5. All other numbers are from A-lw |

**App versions:** Text Editor 50.1 (GTK 4.22.4), LibreOffice 26.8.1.1, Firefox 154 (snap), Chrome 156, VS Code 1.143.1.

**Native Wayland or XWayland:** Chrome, Firefox and VS Code are taken to be native Wayland. That is inferred, because their positions behave like the native GTK windows and unlike the one XWayland window (F8). `xlsclients` was not run while they were open.

Chrome and VS Code ran with `--force-renderer-accessibility`, except in the no-flag runs in F11. Each ran with a fresh profile.

---

## Short answer

The accessibility bus is a usable recorder for typing, ticking a box and selecting text. It does not work as the spec's mapping expects for the most common action, a click. **A plain button click sent no `pressed` or `armed` event in any app tried, though each click landed.** In Chrome it sent no event the mapping reads at all. Only GTK4 toggle buttons sent `pressed`.

Typing arrives exactly as the spec says, in all five apps. The fill guard works: 6 fields in 4–13 ms with no focus change, against about 80 ms with focus changes when a field is tabbed through.

**The keystroke listener cannot be trusted on this GNOME.** It registers without error, then delivers keys in some runs and nothing in others. Mouse events never arrived.

Screen coordinates are wrong in every native toolkit tried, in three different ways. At 125%, Chromium also reports web content in physical pixels and its own frame in logical ones.

**The dialog's name is answered:** a bare program shows "An app". Only `org.freedesktop.host.portal.Registry.Register` made it show "Habit Test". The restore token survived a log-out and a reboot, with no dialog.

---

## The mapping table, with what arrived

Three repetitions per app and action, as the brief asks. "n/3" means the event arrived in n of 3 repetitions. Totals are in `data/analysis.txt`.

| # | Spec expects | Text Editor (GTK4) | Writer | Firefox | Chrome | VS Code |
|---|---|---|---|---|---|---|
| 1 | `pressed`/`armed` true→false = click | **Toggle buttons only.** Plain button: no, 0/3 | No | No | No | No |
| 2 | `checked` on check box, radio, toggle | **Role is `switch`, not in the row's list.** Opening the dialog also fires it (F3) | Yes, with extra events on opening (F3) | Yes, 3/3 | Yes, 3/3 | Yes, 3/3 |
| 3 | `ChildrenChanged:add` of a popup or menu, no press = right-click | Add on `menu`, 3/3 | Add on `application`, 3/3; `showing` on `menu`, 3/3 | Add on `application`, 3/3; `showing` on `menu`, 3/3 | `showing` on `menu`, 3/3; **no add seen** | `showing` on `menu`, 3/3; add only on `tool bar` |
| 4 | `SelectionChanged` up a menu chain, ending in `selected` on a menu item | No selection events. Focus moves between radio buttons | **Yes, 3/3** | No. The menu is a panel of buttons | Partly: `selection-changed` on `menu`, `selected` on `menu item`, 3/3 | Partly: `selected` on `list item`. The item picked was in the command palette |
| 5b | `SelectionChanged` on a tab list | Not tried | Not tried | Yes, 3/3 | Yes, 3/3 | Yes, 3/3 |
| 6 | `TextChanged:insert`, string from the signal | **Yes**, 3/3 | **Yes**, 3/3 | **Yes**, 3/3 | **Yes**, 3/3 | **Yes**, 3/3, plus status-bar noise |
| 8 | `TextSelectionChanged` | Yes, 3/3 | Yes, 3/3 | Yes, 3/3 | Yes, 3/3 | Yes, 3/3 |
| 10 | Scroll: value on a scroll bar | **Yes**, 3/3 | **Yes**, 3/3 | **No**, 0/3 | **No**, 0 events of any kind | **No**, 0/3 |
| 12, 13 | `BoundsChanged` on a frame = move or resize | Size only | **Fires during scrolling**, 36 times, with no move (F4) | Size only | **0 events** across 3 drags | Not tried |
| 14 | `Window:Activate` | Yes | Yes | Yes | Yes | Yes |
| 15 | `Document:LoadComplete` | Not tried | Not tried | Arrived 9 times in the run, but inside the action's window only 1/3 | Yes, on a new tab, 3/3 | Not tried |

Rows 5, 7, 9, 11 and 16 were not exercised: no action in the brief's list reaches them.

---

## The coverage table

| Spec's claim for R3 | What we saw |
|---|---|
| `click` ✓ | **Not from the mapping.** Plain clicks had no row 1 event. Check boxes and Writer's toggle work through row 2 |
| `type` ✓ | Confirmed in all five apps |
| `menu_select` ✓ | Writer only as written. Partly in Chrome. Not in the Text Editor or Firefox |
| `select_text` ✓ | Confirmed in all five apps |
| `slider_set` ✓ | Not tried |
| `right_click` inferred | A menu appearing was visible in all five, by different events |
| `double_click` ambiguous | Confirmed: no signal says so, only the result (F6) |
| `scroll` with a scrollbar node ✓ | Text Editor and Writer. **Firefox and Chrome web pages sent nothing** |
| `scroll` on a canvas ✗ | VS Code's editor: nothing the mapping reads |
| `key_press` chords ✗ on R3 | Confirmed: `Ctrl+S` sent no event for the key. Only its effects show |
| Clipboard ✗ | Confirmed for watching. A one-off read is possible and disturbs focus (F9) |

---

## Findings

### F1 — A plain button click sends no `pressed` event · **Contradicts**

- **The spec says:** `teaching-pipeline.md`, "The Wayland front-end", row 1: "`StateChanged:pressed` or `armed` going true→false on an actionable role" is a `click` at high confidence. "What each tier captures" marks `click` as visible on every tier.
- **What we measured or saw:** across about 170,000 events from the five apps, `pressed` appeared only on GTK4 toggle buttons (11 events). `armed` never appeared.

  | App | Clicked | Proof it landed | Row 1 event | Anything else the mapping reads |
  |---|---|---|---|---|
  | Text Editor | `New Tab`, a plain button | Events show a tab opening | **None**, 3/3 | `focused` on the button, 3/3 |
  | Firefox | Web button | Page text became "pressed 1, 2, 3" | **None**, 3/3 | Focus in 1 of 3 |
  | Chrome | Web button | Picture shows "pressed 1" | **None**, 3/3 | Focus in 1 of 3 |
  | VS Code | Side bar toggle | "Primary Side Bar shown / hidden", 3/3 | **None**, 3/3 | Unrelated changes |

- **How:** A-lw, real pointer input, 3 repetitions. `data/analysis.txt`, `data/raw/`.
- **The consequence:** clicking a button that already has focus leaves nothing the mapping can read, as repetitions 2 and 3 in Firefox and Chrome show. Only row 16's catch-net could notice, and only if the screen changes enough.
- **What should change in the spec, if anything:** row 1 cannot be the main click signal. A focus change, an appearing window and the tree differences may need to carry more of it, with clicks treated as often unobserved. A mentor will decide.

### F2 — Typing arrives as the spec says · **Confirms**

- **The spec says:** row 6: `type`, "the string taken directly from the signal". Row 6 is called "better than its X11 equivalent".
- **What we measured or saw:** the word `habitword` was rebuilt exactly from the entry's own insert events, 3 of 3 in all five apps. One insert per character. Firefox adds object-replacement characters on nearby `section` nodes, and VS Code adds status-bar text such as "Ln 6, Col 36", so a recorder must read only the focused field.
- **How:** A-lw, real keyboard path through Mutter.
- **What should change in the spec, if anything:** nothing.

### F3 — Opening a dialog or menu fires `checked` without a click · **Contradicts**

- **The spec says:** row 2: `StateChanged:checked` "toggles on `check_box` / `radio_button` / `toggle_button`" is a `click`, at high confidence.
- **What we measured or saw:** one toggle per repetition in the Text Editor's Preferences produced 45 `checked` events on `switch` across 3 repetitions, because building the dialog reports each switch. In Writer, opening a menu fired 46 `checked` events on menu items across 3 repetitions. GTK4's `switch` role is not in the row's list, so the real toggle would be missed, and adding the role without a guard would add phantom clicks.
- **How:** A-lw. `data/analysis.txt`, actions `check` and `menu`.
- **What should change in the spec, if anything:** add `switch`, and ignore `checked` while a window or menu is being built. A mentor will decide how.

### F4 — `BoundsChanged` on a frame does not mean the window moved · **Contradicts**

- **The spec says:** rows 12 and 13: `BoundsChanged` on a `frame` with its origin moved is `window_move`, with its size changed is `window_resize`.
- **What we measured or saw:** Writer fired it 36 times on its main window during scrolling, with no move. Dragging a window gave **no new origin in any native app**: the reported frame position did not change between two drags in GTK4, GTK3, Chrome or Firefox. Chrome sent no bounds event at all. Only the XWayland window reported the new position.
- **How:** A-lw, 2 drags per app in the coordinates runs, `data/results/coords-*.jsonl`.
- **What should change in the spec, if anything:** `window_move` cannot come from a native Wayland app through this row. A mentor will decide whether row 12 stays.

### F5 — Scrolling a web page sends nothing · **Contradicts**

- **The spec says:** "What each tier captures": `scroll` on a widget with a scrollbar node is visible on R3. The gap is described as a canvas, "common in Electron applications".
- **What we measured or saw:** six wheel clicks down and six up, 3 repetitions. The Text Editor and Writer sent scroll bar values. Chrome sent **0 events of any kind**. Firefox and VS Code sent nothing the mapping reads. Chrome draws a scrollbar on that page, and the wheel did move the page: on A-lw-standin, the picture changed after the wheel and no scroll event arrived.
- **How:** A-lw for events. A-lw-standin for proof the wheel moved Chrome's page. It was not repeated in Firefox.
- **What should change in the spec, if anything:** treat browsers as well as canvases as blind to scrolling. A mentor will decide.

### F6 — Double-click shows only by its result · **Confirms**

- **The spec says:** `double_click` is "ambiguous. No signal distinguishes it."
- **What we measured or saw:** in Files, a single click on a folder sent 8 events the first time and 0 when already selected. A double-click sent about 100 events as the folder opened. Nothing in them named a double-click.
- **How:** A-lw, 3 repetitions each. `data/results/files-double-click.jsonl`.
- **What should change in the spec, if anything:** nothing.

### F7 — The keystroke listener works only sometimes · **Spec silent**

- **The spec says:** "Three recorder tiers": whether the listener works "is a per-compositor fact". "So the tier is measured, never assumed." The calibration decides it at session start.
- **What we measured or saw:** on GNOME 50.1, registering always succeeded, and delivery varied with no cause we could find.

  | Run | Runs | Result |
  |---|---|---|
  | Injected keys, 16 s listening | 4 | 3 delivered all keys, 1 delivered almost none |
  | Injected keys, 6 s listening, four variations | 20 | 18 delivered 0, the other 2 delivered 2 and 4 events |
  | After a reboot, injected keys, 16 s and 6 s | 10 | All delivered 0 |
  | A person's real typing | 4 | All delivered 0 keys. In the 3 with a count, 189, 121 and 164 characters reached the editor |

  Clicking first, listening longer and maximising first did not explain it. In the 2 real-typing runs with controls, the controls did not register either, so those runs do not prove real keys are blocked. In 2 of the injected runs, a letter and a space arrived before the script had sent any letter, while the person was at the keyboard. Those are probably real keys, but that was not proved. A direct call to `org.freedesktop.a11y.KeyboardMonitor.WatchKeyboard` returned `AccessDenied`.

  **Mouse:** `mouse:abs`, `mouse:rel` and `mouse:button` delivered nothing in any run.
- **How:** A-lw. `r2.py` with `pyatspi.Registry.registerKeystrokeListener`. Only key categories and times were logged. `data/results/r2-*`.
- **What should change in the spec, if anything:** one successful check at session start cannot establish R2, because the listener can pass and then deliver nothing. This machine should be treated as R3 for mouse and unreliable for keys. A mentor will decide.

### F8 — Screen coordinates are wrong in three different ways · **Confirms in part, Spec silent in part**

- **The spec says:** `teaching-pipeline.md`, "Element highlight boxes are conditional": "some toolkits report window-relative values through an interface whose contract says screen-relative."
- **What we measured or saw:** a magenta button found in the screen stream gave the true position. All values are in logical pixels unless noted.

  | Toolkit | True position after a drag | Reported as screen position | Reading |
  |---|---|---|---|
  | GTK4 | 803, 560 | **0, 0** | Always zero. Window-relative is available separately |
  | GTK3 | 806, 580 | 180, 186 | Window-relative, including 26 px of invisible shadow |
  | Firefox | Moves | 66, 148, fixed | Window-relative, including a shadow offset |
  | Chrome | Moves | 65, 171, fixed, and 150×75 for a 120×60 button | Window-relative **and in physical pixels** |
  | GTK3 on XWayland | 805, 580 | 803, 578 | **Correct**, within 2 px |
  | Qt test window | 798, 574 | None | A small PySide6 window exposed only a `filler`, so no answer for Qt |

  **Mixed units at 125%:** in Chrome and VS Code, web content is in physical pixels, while the window frame and Chrome's own toolbar are in logical ones. So one scale factor fails for one window. Firefox, Writer and the GTK toolkits were logical throughout. Popups report positions relative to the popup.
- **How:** A-lw. Stream coordinates: at 125% the stream reports 1536 wide while its pictures and pointer space are 1920. `data/results/coords-*.jsonl`.
- **What should change in the spec, if anything:** the `screen_extents_trusted` probe should expect false for native windows, and should also check the scale for Chromium. A mentor will decide.

### F9 — The clipboard cannot be watched, but it can be read once, at a cost · **Confirms in part**

- **The spec says:** `system-architecture.md`, "Linux session capability probe", step 8: Wayland without a data-control protocol: "the clipboard is simply not observable."
- **What we measured or saw:** GNOME advertises no data-control protocol, only `wl_data_device_manager`. `wl-paste --watch` exits at once: "Watch mode requires a compositor that supports the wlroots data-control protocol". An XWayland program polling the clipboard owner saw no change across 5 copies. **A one-off `wl-paste` did read the right text, 5 of 5.** It costs something: the text editor lost and regained focus each time (5 `window:deactivate`), because `wl-paste` opens a small window to get focus.
- **How:** A-lw, 5 copies, comparing hashes only. `data/results/clipboard.jsonl`.
- **What should change in the spec, if anything:** "cannot read it at all" is slightly too strong. Reading disturbs the focus the recorder depends on, so it is not a passive channel. Nothing else needs to change.

### F10 — The fill guard's numbers hold · **Confirms**

- **The spec says:** "Guarding against phantom actions": inserts on 3 or more elements within `SEMANTIC_BATCH_MS` (250 ms) with no focus change are one programmatic fill.
- **What we measured or saw:**

  | Case | App | n | Fields | Span, median (min–max) | Focus changes inside |
  |---|---|---|---|---|---|
  | Real address autofill | Firefox | 5 | 6 | 7.2 ms (5.6–8.9) | 0 |
  | Fill by page script | Firefox | 11 | 6 | 5.6 ms (4.1–8.2) | 0 |
  | Fill by page script | Chrome | 11 | 6 | 10.7 ms (7.3–12.6) | 0 |
  | Very fast tabbing, 3 fields | Firefox | 5 | 3 | 76.9 ms (76.6–87.9) | 2 |
  | Very fast tabbing, 3 fields | Chrome | 5 | 3 | 82.1 ms (65.8–83.2) | 2 |

  The focus test is what separates them. Even at a speed far above a person's, tabbing fell inside 250 ms and was kept apart only by focus changes. Inserts in a fill arrive in no fixed order. Other events show focus moving just after a Firefox autofill, outside the burst.
- **How:** A-lw. A saved fake address and `pages/fill.html`. `data/results/fill-*.jsonl`.
- **What should change in the spec, if anything:** nothing.

### F11 — Chrome shows nothing without a flag, VS Code does · **Spec silent**

- **The spec says:** the mapping assumes apps send these events. It does not say what turns them on.
- **What we measured or saw:** without `--force-renderer-accessibility`, Chrome's tree had 4 nodes and 4 events arrived in the whole run, and every action failed for want of a target. With the flag, 35 listed nodes. VS Code without the flag still produced a full tree and 15,239 events, and showed "Screen Reader Optimized".
- **How:** A-lw, 1 repetition without the flag. A user's own Chrome will not have this flag.
- **What should change in the spec, if anything:** say how Chrome's accessibility gets turned on for a recording. A mentor will decide.

### F12 — Event floods are large · **Number**

- **The spec says:** "The queue's capacity is not stated, and this design does not invent one."
- **What we measured or saw:**

  | App | Events, whole run | Peak in 1 s | Peak in 100 ms | Share that are `defunct` |
  |---|---|---|---|---|
  | Writer | 102,749 | 7,658 | 1,164 | 84% |
  | VS Code | 50,264 | 3,963 | 709 | 95% |
  | Firefox | 10,536 | 3,429 | 524 | 78% |
  | Text Editor | 4,664 | 564 | 506 | 15% |
  | Chrome | 2,029 | 158 | 153 | 72% |

  This listener subscribed to all `object:`, `window:`, `document:` and `focus:` events, which is more than the spec's table, so the spec's own rate will be lower. `state-changed:defunct` is not in the spec's table, and it is most of this traffic. Whether a toolkit stops sending what nobody registered for was not measured.
- **How:** A-lw, 3 repetitions of 8 actions.
- **What should change in the spec, if anything:** these are figures to size the queue against. A mentor will decide.

### F13 — The probe is fast, but `GetRoot` was not there · **Confirms in part**

- **The spec says:** `system-architecture.md`, probe step 6: "GetRoot on org.a11y.atspi.Accessible"; `teaching-pipeline.md`: single-digit milliseconds; bound 2,000 ms.
- **What we measured or saw:** `GetAddress`, connecting and a call on the registry root took a median of **1.0 ms** (p10 0.8, p90 1.9, max 3.2, n=50 after one warm-up). Calling `GetRoot` on `org.a11y.atspi.Accessible` at `/org/a11y/atspi/accessible/root` returned `UnknownMethod`. The same was true on `org.a11y.atspi.Application`. A reply still shows the bus is up, so the timing stands, but the named call did not exist at the path we tried.
- **How:** A-lw, `getroot.py`, `data/results/getroot.json`.
- **What should change in the spec, if anything:** check which call the probe should make. A mentor will decide.

### F14 — The dialog's name comes only from `Registry.Register` · **Spec silent**

- **The spec says:** `teaching-pipeline.md`, "Screen capture on Wayland": "The app has already registered Habit's application id with the portal … so the dialog can name the product that is asking." The brief calls the name an open question.
- **What we measured or saw:** with a `.desktop` file named `Habit Test` in `~/.local/share/applications/`:

  | How the program ran | Dialog text |
  |---|---|
  | Bare, from a terminal | "An app wants to share your screen." |
  | In a systemd scope, `app-com.everydayhabit.HabitTest-….scope` | "An app wants to share your screen." |
  | Called `org.freedesktop.host.portal.Registry.Register` first | **"Habit Test wants to share your screen."** |

  The dialog is titled "Share Screen", lists "Built-in display", and has "Remember this selection" ticked by default. Unticking it was not tried, so we do not know whether a token still comes back.
- **How:** A-lw, `xdg-desktop-portal` 1.21.1 with the GNOME backend, portal version 5. `data/pictures/`, cropped to the dialog.
- **What should change in the spec, if anything:** name the call. A mentor will decide.

### F15 — The restore token survives a log-out and a reboot · **Confirms**

- **The spec says:** "the `restore_token` it returns is stored and replayed on later sessions, so a returning user sees no dialog."
- **What we measured or saw:** no dialog in any of 9 reruns. `Start` took 8–27 ms, against a person's time of 1.5–8.4 s with the dialog. The token came back unchanged each time.

  | Rerun | Identities tried | Dialog | `Start`, ms |
  |---|---|---|---|
  | Same login | Bare, registered, scope | None | 10, 11, 12 |
  | After log-out and log-in (GNOME Shell restarted) | The same three | None | 27, 12, 10 |
  | After reboot (boot id changed) | The same three | None | 23, 8, 10 |

  The bare program kept its grant too, though the dialog could not name it.
- **How:** A-lw, `portal.py`, `portal_round.sh`. Monitor capture, `multiple: true`, cursor embedded, `persist_mode: 2`. `data/results/screencast-portal.jsonl`. The token's refusal was not tested, and only one monitor was attached.
- **What should change in the spec, if anything:** nothing.

### F16 — The stream's rate follows the screen, not 5 per second · **Number**

- **The spec says:** "The stream runs continuously at `SCREENCAST_SAMPLE_FPS` (5 frames per second) into a rolling `SCREENCAST_RING_SECONDS` (2 second) buffer".
- **What we measured or saw:** frames received in 12-second windows, with nothing limiting the rate:

  | Window | Frames per second |
  |---|---|
  | After reboot, three runs | 35.4, 36.3, 33.6 |
  | Same login, three runs | 12.3, 14.6, 20.1 |
  | With the terminal updating | 13.9 |
  | After log-in, three runs | 3.8, **0.08**, 0.25 |

  What was on screen was not controlled, so these show a range and not a rate per case. **One window had a single frame in 12 seconds.** A ring buffer of the last 2 seconds would hold nothing newer than that frame, though it would still be what is on screen. Frames arrived only with `videoconvert` before the sink: without it, `pipewiresrc` failed with "target not found".
- **How:** A-lw, buffers counted as they arrived, monotonic clock, nothing saved.
- **What should change in the spec, if anything:** the 5 per second needs a limit on the fast side, and the ring must allow for a long silence on the quiet side. A mentor will decide.

---

## Spec points 1–8, in the brief's numbering

| Point | Result | Finding |
|---|---|---|
| 1. Mapping | Typing, selection and check boxes hold. Clicks, most menus and web scrolling do not | F1, F2, F3, F5 |
| 2. Coverage per tier | Partly. See the coverage table | F1, F5, F6 |
| 3. R2 | Unreliable for keys, none for mouse | F7 |
| 4. Fill guard | Holds | F10 |
| 5. Probe | Fast. The named call was not found | F13 |
| 6. Coordinates | Holds, and is worse than stated | F8 |
| 7. Clipboard | Cannot be watched. A one-off read disturbs focus | F9 |
| 8. ScreenCast | Token holds. The rate varies from under 1 to 36 per second | F14, F15, F16 |

---

## Numbers

| What | Machine | n | Median | p10 | p90 | Min | Max | Unit |
|---|---|---|---|---|---|---|---|---|
| Bus address, connect, root call | A-lw | 50 | 1.0 | 0.8 | 1.9 | 0.7 | 3.2 | ms |
| Connect only | A-lw | 50 | 0.38 | 0.29 | 0.65 | 0.25 | 1.29 | ms |
| Autofill, first to last field, Firefox | A-lw | 5 | 7.2 | 5.6 | 8.9 | 5.6 | 8.9 | ms |
| Script fill, Firefox | A-lw | 11 | 5.6 | 4.9 | 7.5 | 4.1 | 8.2 | ms |
| Script fill, Chrome | A-lw | 11 | 10.7 | 7.9 | 11.9 | 7.3 | 12.6 | ms |
| Fast tabbing, Firefox | A-lw | 5 | 76.9 | 76.6 | 87.9 | 76.6 | 87.9 | ms |
| Fast tabbing, Chrome | A-lw | 5 | 82.1 | 65.8 | 83.2 | 65.8 | 83.2 | ms |
| `Start` with a restore token | A-lw | 9 | 11 | 8 | 27 | 8 | 27 | ms |

With n=5 or 9, p10 and p90 are close to the minimum and maximum. The script-fill n=11 includes the first repetition. Peak event rates are in F12 and frame rates in F16.

---

## Things that did not work

- **KeyboardMonitor directly:** `AccessDenied`.
- **`GetRoot`:** `UnknownMethod`, on both interfaces tried.
- **`wl-paste --watch`:** exits at once on GNOME.
- **XWayland clipboard owner:** no change across 5 copies. `python-xlib` here had no XFIXES support, so the owner was polled every 50 ms instead.
- **Qt:** a PySide6 test window exposed only a `filler`, with or without `QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1`. No real Qt app was installed.
- **`pipewiresrc` straight into `fakesink`:** "target not found", with any target form. Adding `videoconvert` fixed it. WirePlumber logged a Lua error at about the same time.
- **Super+Left and Super+Right to move windows:** Ubuntu's tiling assistant takes focus with a picker. Dragging was used instead.
- **Launching from a terminal:** a new window can open behind it without focus. Running on an empty workspace fixed that.
- **Reading `SCREEN` extents to aim clicks:** impossible in native apps (F8). Clicks were aimed from window-relative extents on maximised windows.

---

## Surprises and open questions

- Why does the keystroke listener deliver in some runs and not others? We did not find the cause. A KDE run would show whether it is GNOME's.
- Does a real mouse pick from a menu send the same events as the keyboard pick used here?
- Opening a save dialog in Chrome or VS Code puts it in a separate portal process, so a listener watching the app does not see the dialog. This matched `Ctrl+S` in Chrome and Firefox, where only `window:deactivate` showed.
- Files on a real login opens in the user's existing Files process, so a per-process filter has to allow it by name.
- Unticking "Remember this selection" and a refused token are both still to try.
- On this machine, `gsettings` `toolkit-accessibility` was already `true`.

---

## How to re-run this

From `code/`, on a Wayland login, plugged in, hands off, on an empty workspace:

```bash
python3 prep_firefox.py
export WLR_WORK=67,32,1469,832     # the desktop's work area, measured from a shadowless GTK4 window
./sitting_auto.sh /var/tmp/wlr-run/real fresh wsdown machine getroot editor writer firefox chrome vscode chrome0 vscode0 files fillc fillf gtk4 gtk3 qt qtf gtk3x cfox cchrome clip wsup
python3 analyze.py /var/tmp/wlr-run/real/m
./portal_round.sh /var/tmp/wlr-run/real/portal first     # needs someone to click Share
```

Every injected step stops if another app is active or the machine is touched. Raw event logs carry window titles and text, so only times, types and roles are kept in `data/raw/`.
