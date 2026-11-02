# Findings — clicking-without-the-mouse, Windows round

**Who:** Rudra (run unattended by Claude Code, 2026-11-02)
**Code:** `code/` here. `code/README.md` maps each finding to the command that produced it.
**Status:** findings written, Windows only. Linux and macOS are not measured.

**What this round is.** The brief's four tests in its six situations on one Windows laptop, plus follow-up checks wherever a first result could have been caused by the test itself. The brief asks for Rust; this round used Python with `comtypes`, calling the same UI Automation COM interfaces. It ran on the main account, not a `habit-test` account. Every target was a test window with test data, and the one real setting touched is named in "What was not tested".

---

## Machines

| Label | OS and exact version | CPU | RAM | Notes |
|---|---|---|---|---|
| A-win | Windows 11 Home Single Language 25H2, build 26200.9711 | Intel Core Ultra 5 125H | 7.5 GB | Modern Standby (S0 Low Power Idle). Main account, a filtered administrator, not elevated. On battery when read at 16:16 (64%) and 16:29 (59%). The power source during the earlier stages was not recorded. Claude Code was running. |

**App versions:** Calculator 11.2607.0.0, Notepad 11.2607.14.0, Chrome 156.0.8078.74, VS Code 1.143.1. Details in `data/machine.txt`.

---

## Short answer

**Spec point 4, "screen lock is close to a non-issue": false on Windows for windows on the user's desktop.** With the screen locked, Calculator and Settings cannot be driven at all: their content leaves the accessibility tree (F1). Notepad and Chrome keep working while locked with the display on. The same split holds with the screen locked and the display off, the real 3 a.m. case, as long as the apps were opened with the display on (F11).

**Spec points 1 and 2, "works whether or not the window is visible": false for many apps.** Calculator and Settings have an empty tree when minimised, on another virtual desktop, or with the display off (F3, F4, F6). Notepad loses its content on another desktop, and its Save menu when minimised (F4, F5). Chrome is the sturdy one. Nothing is lost for good: the trees come back as soon as the window is shown again.

**"Never touches focus" depends on one client setting.** UI Automation's default, `AutoSetFocus`, brings the window in front of what the user is doing (F7), pulled the user's whole view to another virtual desktop (F8), and wakes a sleeping display even behind the lock (F9). Setting `AutoSetFocus = false` stopped every one of these, and every action that worked by default still worked with it off.

**The pointer never moved:** 0 of 178 calls checked (F12). **No silent no-ops were found** where the result could be checked (F13). One case could not be read back at the time: Settings started while locked accepted a toggle and its tree emptied. The toggle had really happened (F15).

Other results that change the design:

1. **The spec's lock check does not see a lock.** `OpenInputDesktop` succeeded and named the desktop `Default` in 654 of 654 samples taken while locked, where the spec expects `Winlogon` (F2). WTS session flags did see it.
2. **Never use `SC_MONITORPOWER` to sleep the display on this kind of laptop.** It stopped the machine for 79 minutes (F10).
3. **A press takes about 5 ms** in front or behind, and all 1,200 presses landed (F14).

---

## The brief's questions

The brief's matrix, worst case per cell across both focus settings. "Empty" means the tree holds no target, and the call fails with a clear error instead of pretending. Full counts are in `data/analysis.md`.

| Situation | calc-press | editor-set | checkbox | web-set |
|---|---|---|---|---|
| (a) front | worked 6/6 | worked 6/6 | worked 6/6 | worked 6/6 |
| (b) behind | worked 6/6 | worked 6/6 | worked 6/6 | worked 6/6 |
| (c) minimised | empty, 0/6 | text set, Save unreachable, 0/6 | empty, 0/6 | worked 6/6 |
| (c) minimised 60 s | empty, 0/2 | text set, Save unreachable, 0/2 | empty, 0/2 | worked 2/2 |
| (d) other desktop | empty, 0/6 | empty, 0/6 | empty, 0/6 | worked 6/6 |
| (e) locked, display on | empty, 0/8 | worked 8/8 | empty, 0/8 | worked 8/8 |
| (f) display off, not locked | empty, 0/4 | worked 4/4 | empty, 0/4 | worked 4/4 |
| (e+f) locked and display off, opened with the display on | empty, 0/2 | worked 2/2 | empty, 0/2 | worked 2/2 |
| (e+f) locked and display off, opened with the display off | empty, 0/3 | worked 3/3 | empty, 0/3 | field not in tree, 0/3 |

| Question | Answer | Where |
|---|---|---|
| Q1 Does a press work in front, behind, minimised, on another desktop? | Front and behind: yes, all four tests. Minimised and other desktop: depends on the app. Chrome yes, the others no | F3, F4, F5 |
| Q2 Locked? Display asleep? | Depends on the app. Calculator and Settings no in both. Notepad yes in both. Chrome: yes if it was opened with the display on. Opened with the display off, its page is missing from the tree until the display wakes | F1, F6, F11 |
| Q3 Does it move the pointer, change the front app, change focus? | Pointer: never. Front app and focus: yes with `AutoSetFocus` on, no with it off | F7, F8, F9, F12 |
| Q4 Does "success" mean it happened? | Yes wherever the result could be read. One case could not be read: started while locked with the display off, Calculator and Settings accept the call, then their tree empties. Settings really changed. Calculator's effect is unknown | F13, F15 |
| Q5 Does setting a value register? | Yes. Notepad saved the text to disk, and the test page's own copy matched in every run where the set worked. A real React app was not tested | F16 |

### What the spec predicts, per situation (Task 1)

| Situation | Spec prediction | Measured on Windows |
|---|---|---|
| (a) front | works | works |
| (b) behind | works, no focus change | works; no focus change only with `AutoSetFocus` off |
| (c) minimised | works ("visible or in focus" is not required) | Chrome only |
| (d) other desktop | works, same reasoning | Chrome only |
| (e) locked | works ("close to a non-issue") | Notepad, and Chrome opened with the display on; not Calculator or Settings |
| (f) display asleep | works, and a run does not need to touch display sleep | Notepad, and Chrome opened with the display on; not Calculator or Settings |

---

## Findings

### F1 — Contradicts: a locked screen stops Calculator and Settings

**The spec says:** "Screen lock is close to a non-issue on all three platforms" (brief, point 4). "Screen lock does not stop a run on any of the three platforms", with one named exception (`replay-engine.md`, "Cross-OS summary", line 2930).

**What we measured:** locked at 16:20:34 and unlocked at 16:28:30, from Winlogon's log. Apps opened before locking. Display on, as Windows reported it, because the timeout was "never".

| Test | 30 s after locking | 5 min after locking | Tree while locked |
|---|---|---|---|
| calc-press | 0/4, cannot find the button | 0/4 | frame 7 elements, content 0 |
| checkbox | 0/4, cannot find the checkbox | 0/4 | frame 7 elements, content 0 |
| editor-set | 4/4, file saved on disk | 4/4 | 45 elements, same as unlocked |
| web-set | 4/4, page saw the value | 4/4 | 64 elements, same as unlocked |

The trees were 76 and 78 elements just before locking. All 32 cells ran inside the lock, and the heartbeat every 5 s had no gaps, so the process kept running throughout.

**How:** `run_cwm.py locked`, `data/raw/locked.jsonl`, `data/raw/winlogon-events.txt`.

**What should change:** replace "close to a non-issue". On Windows, whether a locked run works depends on the app type: packaged apps (Calculator, Settings) lose their content, and classic windows and Chrome do not. An `unlocked_session` requirement based on placement alone misses this. This round tested windows on the user's desktop, not the automation Desktop the spec mainly relies on, so test that next (see "What was not tested").

### F2 — Contradicts: `OpenInputDesktop` does not see a lock

**The spec says:** "The user locks the screen and the input desktop becomes `Winlogon`", and the executor opens the input desktop before each injection batch, reads its name, and fails with E2 `input_desktop_switched` on a mismatch (`replay-engine.md` lines 1515 to 1517).

**What we measured:** through the second and third locks, every 5 s and then every second while waiting for the password:

| Check | Result while locked | Samples |
|---|---|---|
| `OpenInputDesktop` | succeeded | 654 of 654 |
| Desktop name | `Default` | 654 of 654 |
| WTS `SessionFlags` | 0, locked | 654 of 654 |
| Foreground window | `LockApp.exe` in 639, none in 15 | 654 |

In the first lock, `OpenInputDesktop` succeeded in all 95 samples inside the lock. It was refused once, at 16:28:30, the second of the unlock, which most likely fell while the password box was showing. So the lock screen without a password box appears to be a window on the `Default` desktop. The cause is inferred from these samples and from `LockApp.exe` being in the foreground.

**How:** `run_locked2.py`, `data/raw/lock_routes.jsonl`, `data/raw/heartbeat.jsonl`.

**What should change:** the check as written passes on a locked screen, so a mid-step lock would not raise `input_desktop_switched`, and a synthetic batch would be sent to the lock screen. Use `WTSQuerySessionInformation` with `WTSSessionInfoEx`, or session-change notifications. Injecting with `SendInput` while locked was not tested. A UAC prompt was not tested either; the input desktop check may well still be right for that case.

### F3 — Contradicts: minimised Calculator and Settings have an empty tree

**The spec says:** an accessibility action "works whether or not the target window is even visible or in focus" (`replay-engine.md` line 1362).

**What we measured:** 0/6 for each, and 0/2 after 60 s minimised. Retrying for 15 s through the frame, the CoreWindow, a raw-view walk and a search from the desktop root found nothing. Each handle reports 0 elements (raw walk: the root alone). Chrome keeps its tree and worked 8/8.

**How:** `run_cwm.py matrix minimised minimised-long`, `run_treeprobe.py`, `data/raw/treeprobe.jsonl`.

**What should change:** "not visible" is too broad a claim. The engine needs a defined response for an empty tree on a minimised window. Restoring the window would break the no-side-effects promise, so it has to be disclosed.

### F4 — Contradicts: another virtual desktop empties three of the four trees

**The spec says:** as F3.

**What we measured:** with the window confirmed off the user's current desktop at every sample, from 1 s to 25 s after leaving:

| Test | While away | Action | Back on its desktop |
|---|---|---|---|
| calc-press | 0 elements (frame and content) | failed | full tree |
| checkbox | 0 elements (frame and content) | failed | full tree |
| editor-set | 6 elements, no text area | failed | 45 elements |
| web-set | 62 elements, field present | worked | full tree |

Matrix: 0/6 for the first three, 6/6 for Chrome.

**How:** `run_cwm.py matrix desktop`, `run_desktop_tree.py`, `data/raw/desktop_tree.jsonl`.

**What should change:** treat windows on another virtual desktop as not drivable unless the app is shown to keep its tree. Do not rely on "the window exists" as a check.

### F5 — Spec silent: minimised Notepad is left half done

**What we measured:** `SetValue` succeeds and the text is shown when the window is restored, but `Save` cannot be reached because the File menu's items never appear. 0/6 saved, and 0/2 after 60 s. The tree itself stays at 45 elements. A routine would have changed the document and then stopped before saving it.

**How:** `run_cwm.py matrix minimised`, `data/raw/matrix.jsonl`.

**What should change:** a step that opens a menu has a stricter requirement than one that sets a value. Checking that the first step worked says nothing about the next one.

### F6 — Contradicts: with the display off, Calculator and Settings go empty too

**The spec says:** a run keeps executing without touching display sleep (`replay-engine.md` line 2932).

**What we measured:** the brief's method: a 1-minute timeout and nobody touching the machine. A cell ran only with Windows reporting the display off (`GUID_CONSOLE_DISPLAY_STATE` = 0), not locked (no Winlogon lock event in the period).

| Test | Worked | Tree |
|---|---|---|
| calc-press | 0/4 | frame 7, content 0. Back to 76 after waking |
| checkbox | 0/4 | frame 7, content 0. Back to 82 after waking |
| editor-set | 4/4, saved on disk | not counted in this state |
| web-set | 4/4, page saw the value | not counted in this state |

After waking, a press with `AutoSetFocus` off worked and did not change the foreground window.

Each app alone, the display went off at 58 s, so none of them holds it on. An earlier run, in which the display stayed on, is in `invalid-rows/`: a message was typed at the machine during its wait.

**How:** `run_cwm.py asleep`, `run_asleep_tree.py`, `display_probe2.py`, `data/raw/asleep.jsonl`, `asleep_tree.jsonl`.

**What should change:** holding only a system-sleep assertion is not enough for packaged apps. Either keep the display on for those steps, which the spec avoids, or say these steps need a display.

### F7 — Contradicts, for the default client: acting brings the window forward

**The spec says:** S1 "works on background and occluded windows. Never touches the real cursor, keyboard, or focus" (`replay-engine.md`, surface table, line 1765). "UIA needs no focus" (line 1570).

**What we measured,** window fully covered by another:

| Focus setting | Test | Cover lost the foreground | Target above the cover | Worked |
|---|---|---|---|---|
| default | calc-press, checkbox, web-set | 3/3 each | 3/3 each | 3/3 each |
| default | editor-set | 3/3 | 3/3 | 3/3 |
| off | all four | 0/3 each | 0/3 each | 3/3 each |

The default is not the app bringing itself forward. It is the client: UI Automation's `AutoSetFocus` property defaults to true, and `IUIAutomation2` can turn it off.

**How:** `cwm_tool.py --no-autofocus`, `run_cwm.py matrix behind`, `data/raw/matrix.jsonl`.

**What should change:** the spec should require `AutoSetFocus = false` (`IUIAutomation2`, Windows 8 or later) on every automation client. Without it, every background action interrupts the user. The apps here did not bring themselves forward: other apps might, and the brief's risk remains open for them.

### F8 — Contradicts, for the default client: the user's view moved to another desktop

**What we measured:** Chrome on another virtual desktop, default focus setting: 3/3 runs moved the user's whole view to that desktop, with the target in the foreground. With `AutoSetFocus` off: 0/3, and the action still worked. The other three tests could not be found on that desktop, so they had nothing to focus.

**How:** `run_cwm.py matrix desktop`, field `user_view_still_on_first_desktop`.

**What should change:** the same fix as F7. This is the most disruptive case seen: everything the user was looking at disappears.

### F9 — Spec silent: the default client wakes a sleeping display, even behind the lock

**What we measured,** with the display off:

| Focus setting | Actions that found their target | Display woke | Idle timer reset |
|---|---|---|---|
| default, not locked | 4 (editor, web) | 4/4 | 4/4 |
| off, not locked | 4 (editor, web) | 0/4 | 0/4 |
| default, locked | 1 (editor) | 1/1 | |
| off, locked | 2 (editor) | 0/2 | |

Windows logged each wake as leaving Modern Standby with "Reason: Input Keyboard", though no key was pressed: 4 for the 4 rows not locked, and 1 for the locked row, in `data/raw/power-events.txt`.

**How:** `run_cwm.py asleep`, `run_locked2.py`, `data/raw/asleep.jsonl`, `locked2.jsonl`.

**What should change:** the same fix as F7. Without it, a 3 a.m. run lights the screen and resets the idle timer each time it acts.

### F10 — Spec silent: `SC_MONITORPOWER` stops this laptop, the idle timeout does not

**What we measured:** both put the machine in Modern Standby, per events 506 and 507. Sending `WM_SYSCOMMAND` with `SC_MONITORPOWER` at 13:13:37 ("Reason: SC_MONITORPOWER") stopped every process, and nothing ran until a key was pressed at 14:32:39, 79 minutes later. A display timeout ("Reason: Idle Timeout", seen 16 times) did not stop anything: the test scripts kept running and acting with the display off.

One occurrence of the first. The power source at 13:13 was mains by an earlier reading. Power source for the timeout runs was not recorded.

**How:** `data/raw/power-events.txt`.

**What should change:** the daemon must never send `SC_MONITORPOWER`. Test scripts should use `powercfg` timeouts instead, as the brief says.

### F11 — Spec silent: Chrome opened while the display is off has no page in its tree

**What we measured:** whether the lock matters for Chrome turned out to be the wrong question. What matters is the display state when Chrome opens.

| Chrome opened with | State when acting | Tree | Worked |
|---|---|---|---|
| display on | locked, display on | 64 elements, field present | 8/8 |
| display on | display off, not locked | not counted | 4/4 |
| display on | locked, display off | 64 elements, field present | 2/2 |
| display off | locked, display off | 54 elements, no field | 0/3, and 0/1 when started while locked |
| display off | display off, not locked | 54 elements, no field | 0/1 |

Waking the display brought the page back: 64 elements with the field present. The last row is a single clean run. The check was stopped early at the user's request, and it agrees with the 4 locked rows above it. The call fails with a clear "not found", not a false success. Chrome took 26.9 s to report its window when started while locked with the display off, against about 3 s for the other three.

**How:** `run_locked3.py`, `run_chrome_off.py`, `run_locked2.py`, `data/raw/locked3.jsonl`, `chrome_off.jsonl`, `locked2.jsonl`.

**What should change:** a browser or Electron window that a scheduled run opens at night needs its own check that the page is in the tree. A test that opens everything with the screen on would miss this. This is Chrome driven through UI Automation: CDP, the spec's path for its own browser, was not tested in this state.

### F12 — Confirms: the pointer never moves

**The spec says:** an accessibility action "never touches the shared mouse or keyboard" (line 1362).

**What we measured:** the pointer position before and after 178 calls across the matrix, the display-off run and the three locks: 0 moved. It also stayed put through all 12 speed runs (1,200 presses). No key or mouse event was generated by the actions, except that the default setting produced a wake logged as keyboard input (F9).

**How:** `data/analysis.md`, "Which lock check sees the lock".

**What should change:** nothing for the pointer.

### F13 — No silent no-ops where the result could be read

**The brief asks:** find a case where the call reports success and nothing happens, especially in Electron apps and system dialogs.

**What we measured:** none. In 104 matrix rows, no row had every call succeed and the outside check fail.

| Case | Call | What really happened |
|---|---|---|
| Disabled Calculator buttons (2) | error `0x80040200` | display unchanged |
| Disabled web button | error `0x80040200` | page counted 0 clicks |
| `div` with `role=button` and a click listener | success | page counted 1 click |
| Read-only web field | error `0x80131509` | value unchanged |
| System Save As dialog, Cancel button | success | dialog gone |
| VS Code buttons that accepted Invoke (2 of 12), in front and behind | success | tree changed each time |
| VS Code disabled Back and Forward | error `0x80040200` | no change |
| VS Code activity tabs, through `SelectionItem.Select` | success | panel changed |

Not an exhaustive search, so "none found" is not "none exist". F15 is the one case that could not be read.

**How:** `run_cwm.py tricky`, `run_vscode.py`, `data/raw/tricky.jsonl`, `vscode.jsonl`.

**What should change:** this supports trusting an error. It does not remove the need to check postconditions (F15).

### F14 — Number: a press takes about 5 ms, and none were lost

**What we measured:** 100 presses of Seven per run, 3 runs per row. Every press was read back from the display.

| Situation | Focus setting | Median per press | Slowest | Landed |
|---|---|---|---|---|
| front | default | 5.9 ms | 39.1 ms | 300/300 |
| front | off | 5.4 ms | 34.8 ms | 300/300 |
| behind | default | 5.6 ms | 50.0 ms | 300/300 |
| behind | off | 4.9 ms | 43.4 ms | 300/300 |

These times are the `Invoke` call alone. Finding an element takes longer: median 36 ms (22 to 323 ms across 130 finds). Each matrix call ran in a fresh process, which took a median of 918 ms in total. A long-running daemon would not pay that.

**How:** `run_cwm.py speed`, `data/raw/speed.jsonl`.

### F15 — Spec silent: started while locked, a success can't be read back

**What we measured:** apps started with the screen locked and the display off, `AutoSetFocus` off:

| Test | Window appeared | Tree just after start | Call | Read back |
|---|---|---|---|---|
| calc-press | 3.2 s | 68 elements, button present | success | failed: the tree had emptied. Effect unknown |
| checkbox | 2.6 s | 70 elements, checkbox present | success | failed: the tree had emptied. **The checkbox read off after unlocking, so the toggle had happened** |
| editor-set | 2.8 s | 45 elements | success | saved on disk |
| web-set | 26.9 s | 54 elements, no field | not found | nothing changed (F11) |

One run each. So a packaged app started while locked has a brief window in which a call succeeds, then its tree empties.

**How:** `run_locked2.py`, `data/raw/locked2.jsonl`, `after_unlock.jsonl`.

**What should change:** when a postcondition cannot be read, the result is "unknown", not "failed". Retrying here would have toggled the checkbox back, so a toggle must not be retried on a failed read.

### F16 — Partly confirms the brief's worry: setting a value registers here

**The brief asks:** does the app register the new text, or does a framework keep its old copy?

**What we measured:** Notepad: the text saved to disk in every run where `Save` could be reached. The web form: `field` and the page's own `state` matched in every run where the set worked, with an `input` event fired each time. The page's `state` is a stand-in that listens to `input` events. It is not React, whose tracked value setter is the known risk, so that risk remains open for real apps. A read-only field refuses with an error instead of pretending (F13).

**How:** `run_cwm.py matrix`, `tricky`, `data/analysis.md`, "What the web page saw".

**What should change:** nothing yet. Test a real React form before relying on this.

### F17 — Spec silent: Invoke is not universal in Electron

**What we measured:** in VS Code, 5 of the 12 button names tried had no Invoke, including the Toggle Panel and side bar buttons, and the activity bar tabs needed `SelectionItem`. 3 others disappeared because an earlier press changed the layout. In front and behind gave the same results.

**How:** `run_vscode.py`, `data/raw/vscode.jsonl`.

**What should change:** the action layer has to choose a pattern per element, and treat "no suitable pattern" as an honest failure.

---

## Spec points 1 to 5

| Point | Windows result |
|---|---|
| 1. Never touches shared mouse or keyboard; works visible or not | Pointer confirmed. "Visible or not" contradicted for many apps (F3, F4, F6, F12) |
| 2. Works on background and occluded windows; no focus change | Occluded works. Focus only with `AutoSetFocus` off (F7, F8) |
| 3. macOS Mach-IPC claim | Not measured here |
| 4. Screen lock close to a non-issue | **Contradicted on Windows for the user's desktop** (F1, F11). Linux and macOS not measured |
| 5. macOS `AXPosition` | Not measured here |

---

## Things that did not work the first time

- **`SC_MONITORPOWER`** froze the machine (F10).
- **The first display-off run** never reached a sleeping display, because a message was typed during its wait. Its rows looked like successes and are in `invalid-rows/`. The re-run only acts with the display reported off.
- **My Calculator check** rejected `7,777` against `7777` once. Fixed; no matrix row was affected.
- **The first check on another desktop** did not confirm the window had left, and was misleading. An unrequested lock from 16:09:20 to 16:10:54 also fell across the end of it. Replaced with guarded samples.
- **My lock check** used `OpenInputDesktop`, so it read "not locked" during the first lock (F2). Winlogon's log gives the real times.
- **The "started while locked" rows of the first lock** started one second after the password was entered, so they do not count.
- **The second lock's apps** opened after the display had already gone off (Modern Standby at 16:31:55, apps from about 16:32), so it could not separate the lock from the display. That is why there is a third (F11).
- **The first try at opening Chrome with the display off** was spoiled by typing at the machine, which woke the display at 16:45:36. A second run gave one clean row, then was stopped early at the user's request.

## Surprises

- The worst side effect was not a window jumping forward, but the user's view changing desktops (F8).
- Windows logs a focus change from a test script as "Input Keyboard" (F9).
- The lock screen is a window on the `Default` desktop until the password box appears (F2).

---

## How to re-run

```powershell
pip install comtypes psutil pywin32
cd code
python run_cwm.py matrix          # about 25 minutes. Takes over the screen, then needs nobody near it
python run_cwm.py speed
python run_cwm.py tricky
python run_cwm.py asleep          # sets a 1-minute display timeout, restores "never"
python run_cwm.py locked          # locks the screen; enter the password after it finishes
```

`code/README.md` has the finding-to-command map, the other scripts, and what each one touches.

---

## What was not tested

- **UI Automation on the automation Desktop while locked or with the display off.** The spec runs most Windows work there. This round tested the user's desktop only, as the brief does. **The next test to run,** because F1 and F6 may or may not carry over. The exception in line 2930 only covers apps placed on the interactive desktop.
- `SendInput` on a locked screen (F2), and CDP as an action path while locked or with the display off. CDP is the spec's path for its own browser. This round's web test uses UI Automation against Chrome.
- A real React form (F16). Firefox and Edge.
- A second machine, a standard user, the `habit-test` account, or a non-Modern-Standby laptop. Everything is one laptop.
- A lock from `Win+L` by hand. All three test locks came from `LockWorkStation`. A lock after waking from real sleep.
- Other packaged apps. Calculator and Settings were the only ones tested as packaged apps with a frame and CoreWindow. Store Notepad behaved like a classic window: its class is `Notepad`.
- Why the trees empty. The pattern fits Windows suspending or stopping updates to windows it considers not visible, but the cause was not traced.
- macOS and Linux. The brief needs both. Its "background slowdown" task is macOS only. A 60-second minimised check on Windows showed the same as a short one.
- **One real setting was used:** the Settings checkbox "Show recently added apps". It was on before the tests. After the second lock's toggle it stayed off from about 16:35 until the script put it back on at 16:42:59. It read on after the third lock, at 16:55:19. See `data/analysis.md`.
