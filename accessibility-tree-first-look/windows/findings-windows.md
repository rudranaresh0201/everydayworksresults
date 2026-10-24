# Findings (Windows half) — accessibility-tree-first-look

> Windows content only. Every `TO FILL FROM LINUX` slot is for the final merge with the Ubuntu results. Raw data: `data-windows/`; full tables: `analysis-windows.md`.

**Code:** `dumper/` of branch `exp/accessibility-tree-first-look` (Windows module `src/windows.rs`, UIA via the `windows` crate 0.62), built with the MSVC toolchain. Runner: `run_windows.ps1`. Dumper hash prefix in the machine file: `3ea5c2a06e0c77e4`.
**Status:** Windows data collected; Linux merge and macOS pending (macOS not measured).

## Machine

| Label | OS | CPU | RAM | Screen | Power | Notes |
|---|---|---|---|---|---|---|
| A-win | Windows reported as "Windows 10 Home Single Language 25H2, build 26200.9711" (the registry product name; build 26200 is Windows 11 25H2) | Intel Core Ultra 5 125H, 18 logical | 7,697 MB | 1920x1080, 150% scaling | AC, Balanced plan | Run as `habit-test`; Windows Defender and Quick Heal both active (not disabled); LibreOffice 26.8.1.1 |
| A-lx-x11 | TO FILL FROM LINUX | | | | | same laptop |

## Short answer

On Windows, the five standard windows are small: 46 to 198 nodes in the control view, depth 5 to 10, far below the spec's 500 to 5,000. Reading one property at a time takes 65 to 511 ms for those sizes, 3 to 25 times slower than the spec's 5 to 20 ms for 50 to 200 nodes. The cache request cuts that by 53 to 84%, in line with the spec's 60 to 80%. Clickable elements sit at depth 2 to 9; the depth-8 cap would cut off 1 of 105 on the LibreOffice sheet. The spec's pruning removes 0 to 9% on simple apps with the strict off-screen rule, and does remove clickable nodes on files, settings and the sheet. gzip gives 8 to 14%, and serialising takes 0.03 to 0.17 ms.

## Task 1 — Windows column (partial)

Only what the dumps show; Accessibility Insights was not run. UIA role names: `Button`, `Edit`, `Text`, `ComboBox`, `Custom`, `Document`; actions come as `invoke`, `set_value`, `expand_collapse`.

| App | Button | Text field | Label |
|---|---|---|---|
| calc (UWP, process ApplicationFrameHost.exe) | `Button` "Minimize Calculator", depth 2, [invoke], id `Minimize` | none in Standard mode | `Text` "Calculator", depth 2, no actions, id `AppName` |
| sheet (LibreOffice Calc) | `Button` "Bold", depth 3, [invoke], no id | `Edit` "A1" (Name Box), depth 8, value "A1", [invoke, set_value], no id (parent `ComboBox` "A1", depth 7) | `Text` "" at depth 2, no actions, no id |

| Aspect | Windows (UIA) | Linux (AT-SPI) | macOS |
|---|---|---|---|
| Toggle/Bold button in LibreOffice | `Button` "Bold" [invoke] | TO FILL FROM LINUX (`toggle button`, [press]) | not measured |
| Name Box | `ComboBox` > `Edit`, value "A1" | TO FILL FROM LINUX | not measured |

## Findings

### F1 — Window sizes · **Contradicts** (spec statement 1)
- **Spec:** a typical business app window has 500–5,000 nodes.
- **Measured (control view):** calc 54 nodes, editor 46, files 184, settings 132, sheet 198. Raw view: 89, 68, 237, 213, 198. Max depth 5 to 10 (raw: 6 to 12).
- **How:** `A-win`, 10 snapshots after 1 warm-up per app, 0 failed calls.
- **Notes:** the LibreOffice sheet exposes no cells in this state (toolbars and menus only), so 1,000 x 10 numbers add no nodes. UWP Calculator (54 nodes) has automation ids on most nodes; classic Notepad and LibreOffice give almost none.

### F2 — Unbatched snapshot time · **Contradicts** (statement 2)
- **Spec:** 5–20 ms for 50–200 nodes.
- **Measured (median, one property per call):** calc 65.2 ms, editor 66.4, files 511.3, settings 156.8, sheet 452.8. That is 1.2 to 2.8 ms per node.
- **Notes:** the spec is only met by the whole-tree cache request on the simplest apps (calc 16 ms, editor 27 ms) and still missed on files (93 ms).

### F3 — The spec's two speed claims · **Number** (statement 3)
- 50–200 ms (Threading model) is closer for unbatched reads of small apps (calc 65, editor 66, settings 157 ms). 10–50 ms matches only batched reads (calc 25, editor 31, settings 53 ms per-node cache; 16, 27, 30 ms whole-tree). Files (511 ms) and the sheet (453 ms) exceed both unbatched.

### F4 — Linux vs Windows speed · **TO FILL FROM LINUX** (statement 4)
- Windows medians for the same app names, unbatched: calc 65.2 ms / 54 nodes, editor 66.4 / 46, files 511.3 / 184, settings 156.8 / 132, sheet 452.8 / 198.
- Linux (from NOTES.md, X11 v2 medians): calc 64.6 / 106, editor 64.1 / 109, files 100.9 / 174, settings 99.2 / 173, sheet 894.5 / 2,025. Per node, Linux is faster everywhere (0.4 to 0.6 ms vs 1.2 to 2.8 ms). Node counts differ a lot, so compare with care. On this evidence the "Linux is 1.5–2x slower" claim is not supported for equal-size windows; verify with the Linux files before stating a verdict.

### F5 — Depth of clickable nodes and the depth-8 cap · **Confirms, with exceptions** (statement 5)
- Deepest clickable node: calc 5, editor 6, files 7, settings 8, sheet 9 (control view). Clickable deeper than 8: 1 of 105 on the sheet (1%). In the raw view: files 4 of 78 (5%), settings 1 of 37 (3%).
- The cap applies only past 10,000 nodes, so it never fires here (all windows under 240 nodes). Windows trees are shallow, unlike GTK4 on Linux.

### F6 — Pruning · **Contradicts** (statement 6)
- Strict off-screen rule: calc 0%, editor 0%, files 7%, settings 9%, sheet 42% removed. Lenient (zero-size boxes also count): 7%, 7%, 11%, 48%, 45%. Only the sheet reaches the spec's 20 to 40%.
- Clickable nodes removed: strict files 1, sheet 40; lenient files 6, settings 10, sheet 43. Examples: File Explorer "Filter dropdown"; LibreOffice scroll bars and "Move To Home" (a strict-rule loss caught by the invisible-subtree rule; I did not check whether the other sheet losses are closed-menu items). The spec says no actionable element is lost, so this contradicts it.

### F7 — Batching · **Confirms** (statement 7)
| App | per-node cache saved | whole-tree cache saved |
|---|---|---|
| calc | 62% | 75% |
| editor | 53% | 60% |
| files | 60% | 82% |
| settings | 66% | 81% |
| sheet | 84% | not run |
- macOS: not measured.

### F8 — Storage · **Contradicts** (statement 8)
- gzip 8.2 to 14.1% of the JSON as written (spec fields only: 8.8 to 14.9%), against the spec's ~17%. Serialising 0.03 to 0.17 ms, against 5–15 ms. Both measured on small trees (11 to 56 KB).

## Numbers (median walk time, ms, 10 snapshots)

| App | Nodes | Depth | Unbatched | Per-node cache | Whole-tree cache |
|---|---|---|---|---|---|
| calc | 54 | 5 | 65.2 (p90 67.1) | 24.8 | 16.2 |
| editor | 46 | 6 | 66.4 (67.7) | 31.3 | 26.7 |
| files | 184 | 7 | 511.3 (613.4) | 207.0 | 92.6 |
| settings | 132 | 10 | 156.8 (168.0) | 52.8 | 29.6 |
| sheet | 198 | 10 | 452.8 (462.3) | 71.5 | not run |

## Things that did not work
- The GNU Rust toolchain could not build the dumper (`dlltool.exe` missing); the Visual Studio 2022 Build Tools were installed and the MSVC target was used.
- `prepare_windows.ps1` looked for Linux's checksums in the wrong folder, so its "fixtures identical to Linux" message was false. The Windows-built `sheet-1000x10.ods` differed in hash; it was replaced with the Linux copy (SHA-256 `c2cc78571a3f...`), and all 14 fixtures then matched.
- The first install script started two installers at once (error 1618).
- Not done: macOS, Accessibility Insights inspection, Excel.

## Caveats
- Single run of the whole set (10 snapshots each), one laptop, plugged in, user not touching the machine. Windows Defender and Quick Heal were active.
- Q3 needs the Linux data merged before a verdict.
