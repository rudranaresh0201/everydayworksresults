# Findings — files-and-clipboard-side-effects, Windows round

**Who:** Rudra, run by Claude Code (2026-12-10)
**Code:** `code/` here (the kit from `windows-kit/` with the changes in `NOTES.md`).
**Status:** findings written, Windows only. macOS and Linux are not in this folder; the Linux round is in `../linux/` (same record format, same `analyze.py`).

**What this round is.** The brief's producing actions that exist on Windows, each repeated 10 times after 1 warm-up, with every raw file event and clipboard change logged on one clock: a Rust watcher (`fswatch`, the `notify` crate, which on Windows is `ReadDirectoryChangesW`, plus `AddClipboardFormatListener`) logging Desktop, Documents, Downloads and Pictures\Screenshots, and Python injecting real keys with `SendInput` into the real desktop. The clock is raw `QueryPerformanceCounter`, read by both. The key call takes 0.5 to 2 ms (median `inject_ms`), so a delay can be up to that much too long. Clipboard content is never read; only format names and the owner window's pid and image.

**What it is not.** The main account, with the person's own programs open. One machine. Firefox is not installed. No macOS. Only one repetition set per action (n = 10), so the 10th percentile and maximum are rough.

---

## Machine

| Label | OS and exact version | CPU | RAM | Notes |
|---|---|---|---|---|
| A-win | Windows 11 Home Single Language 25H2, build 26200.9974 | Intel Core Ultra 5 125H | 7.5 GB | NTFS. OneDrive running (Documents is not inside OneDrive). Notepad 11.2609.11.0 (WinUI), LibreOffice 26.8.x, Chrome 157.0.8103.79, Edge 157.0.4341.60, Snipping Tool (Windows 11). On battery. Clipboard history turned on for F9. |

---

## Short answer

**Files land 4 to 280 ms after the key; clipboard changes 3 to 13 ms after it.** A save over an existing file shows up in 4 ms; a Notepad Save As in 16 ms (a probe, F2) and 167 ms (the real file); LibreOffice 8 ms and 141 ms; Chrome 38 and 210 ms; Edge 53 and 279 ms; print to PDF 17 ms and 1.1 s (F1). Clipboard changes from Notepad, Chrome and Edge arrive within 3 to 5 ms and LibreOffice within 13 ms (F5).

**The first file event of a Save As is a ghost.** Within about 15 ms of the Enter key, a file with the final name is created and deleted again within 1 ms (the file dialog checks the name). The real file comes 150 to 230 ms later. Notepad, LibreOffice and print to PDF all do it (F2).

**With the current spec's noise rules, downloads and screenshots reduce to one clean change, and saves and exports do not.** Chrome, Edge and the screenshot: exactly one meaningful change to the final file, 10 of 10. Notepad Save As, LibreOffice Save As, print and export are left with extra changes: the parent folder's "modified" event (10/10) and, for LibreOffice, its `.~lock.<name>#` lock file (create, modify, delete: 10/10 each for the save and the export). The `.~lock.` pattern is not in the noise list (F3), as on Linux.

**The clipboard owner is right for ordinary programs and wrong or empty for two of the brief's cases.** `GetClipboardOwner` named the right program in 40 of 40 copies (Notepad, Chrome, Edge, LibreOffice). For the screenshot it named the Snipping Tool process, not the program that received the keys (9 of 10), and there were two clipboard changes for one capture (10 of 10). `clip.exe` has no owner window at all (10 of 10) (F6).

**Nothing happened by itself in 10 idle minutes:** 0 file events and 0 clipboard changes in the four watched folders, with OneDrive running (F8).

**Windows' clipboard history left out the marked texts:** with the spec's exclusion markers, the 2 marked texts were not in the history and the 2 plain ones were (F9). Confirmed by eye in a second run.

| # | Finding | Spec |
|---|---|---|
| F1 | Delay table: first event 4 to 53 ms, final file 4 to 1,100 ms | Number |
| F2 | Save As: a create-and-delete probe of the final name ~15 ms after Enter; the real file 150 to 230 ms later | Spec silent |
| F3 | Noise: downloads and screenshot clean; saves leave the folder event, LibreOffice leaves its lock file | Contradicts the list (LibreOffice lock); Confirms the atomic-rename rule for Chrome and Edge |
| F4 | Chrome and Edge temp files live 28 and 31 ms; their names are `<GUID>.tmp` and `*.crdownload` | Number |
| F5 | Clipboard change 3 to 13 ms after the copy key | Number |
| F6 | Clipboard owner: right 40/40; Snipping Tool differs, 2 changes per capture; `clip.exe` none | Confirms for apps; Contradicts for the rest |
| F7 | LibreOffice's "Non-standard file format" box has an empty title and no default button | Spec silent |
| F8 | 10 minutes idle: 0 events | Number |
| F9 | Win+V history: marked texts excluded | Confirms |

---

## The delay table

From the start of the key call to the first file event, and to the final file being complete (the last change to the final name). n = 10 after the warm-up. Median, with p10 to p90 and max in brackets. Data: `data/*.jsonl`, `data/summary.json`.

| Action | Producing key | Click → first event, ms | Click → final file complete, ms | Raw events per repetition |
|---|---|---|---|---|
| Notepad: Save As a new document | Enter in the Save as dialog | 16 (14 to 23), max 37 | 167 (148 to 209), max 228 | 6 |
| Notepad: save an existing document | Ctrl+S | 4.4 (4.0 to 6.0), max 7.7 | 4.4 (4.0 to 6.0), max 7.7 | 1 |
| LibreOffice Calc: Save As `.xlsx` | Enter in the Save As dialog | 8 (7 to 13), max 14 | 141 (130 to 154), max 155 | 16 |
| LibreOffice Calc: Export as PDF | Enter in the file dialog | 11 (10 to 15), max 17 | 118 (105 to 129), max 142 | 16 |
| Chrome: download a 20 KB PDF from a local server | Enter in the address bar | 38 (33 to 47), max 48 | 210 (170 to 237), max 242 | 7 |
| Edge: the same | Enter in the address bar | 53 (49 to 58), max 65 | 279 (239 to 319), max 321 | 7 |
| Notepad: print to Microsoft Print to PDF | Print button (UI Automation) then Enter in the Save dialog | 17 (15 to 18), max 19 | 1,100 (1,072 to 1,151), max 1,156 | 7 |
| Screenshot: Win+Shift+S then drag | release of the mouse button | 151 (150 to 165), max 167 | 210 (206 to 228), max 245 | 2 |
| Terminal: `echo … | clip` from cmd | starting `clip.exe` | no file | no file | 0 |

| Copy | Key → clipboard change, ms |
|---|---|
| Notepad: Ctrl+A, Ctrl+C | 3.4 (3.0 to 4.0), max 5.7 |
| Chrome: Ctrl+A, Ctrl+C on a page | 4.5 (3.8 to 5.6), max 5.9 |
| Edge: the same | 2.7 (2.3 to 4.3), max 12.3 |
| LibreOffice Calc: Ctrl+C on one cell | 13.3 (12.1 to 14.1), max 15.6 |
| Snipping Tool: screenshot | 78 (73 to 90), max 93 |
| `clip.exe` | 205 (117 to 222), max 239 (the time to start the program) |

For the LibreOffice Save As, the "Keep format" box (F7) appears once per document: in the warm-up only. In the 10 measured repetitions the producing key is the Enter in the Save As dialog.

---

## Findings

### F1 — Files land 4 to 280 ms after the click, print to PDF about 1.1 s · **Number**

- **The spec says:** an action's window ends at the next input event, with a grace equal to the channel's reporting delay (`teaching-pipeline.md`, "Attributing side effects to actions", as quoted in the Linux findings).
- **Measured:** the delay table. `ReadDirectoryChangesW` adds no measurable delay of its own: where a delay is long, the time is spent inside the program (Chrome's download 210 ms, Edge's 279 ms, print to PDF 1.1 s).
- **What it means:** an action window that ends at the next input event loses a file when the person acts again sooner than this: a Save As (167 ms) and an Edge download (279 ms) are both inside normal double-click time; a print to PDF (1.1 s) is not.
- **Data:** `data/summary.json` and the per-action files.

### F2 — A Save As creates and deletes the final name about 15 ms after Enter · **Spec silent**

- **Measured (Notepad Save As, LibreOffice Save As, print to PDF):** the first raw events are `create X`, `delete X` less than 1 ms later, then a modify of the parent folder, and only 120 to 230 ms later the real `create X` and `modify X`. Example (Notepad, repetition 1): create at 15.0 ms, delete at 15.7, folder at 17.8, create at 227.0, modify at 227.9. Print to PDF: create 14.9, delete 15.7, real create 185.9, modify 727.3, modify 1,155.5. It is the common file dialog checking the name.
- **What it means:** a recorder that stops at the first "create" for the path gets a file that no longer exists. The "first event" column in the table is the probe for these three and the real file for the others. The spec's rule for a created and then deleted file would need to drop it, and "file complete" is later than it looks.
- **Data:** `raw_sequence_rep1` in `data/summary.json`.

### F3 — Noise after the spec's rules: downloads clean; saves leave the folder event; LibreOffice's lock file slips through · **Contradicts** (the noise list) · **Confirms** (the atomic-rename rule)

- **The rules applied** (`analyze.py`, the current spec, as on Linux): drop known-noise names (`~$*`, `*.crdownload`, `*.tmp`, …), drop the temp half of an atomic rename, drop metadata-only changes.
- **Measured (10 of 10 each):**
  - Chrome, Edge, screenshot, Notepad save over an existing file: exactly one meaningful change to the final file.
  - Notepad Save As, LibreOffice Save As, print to PDF: the final file plus the parent folder's modify event.
  - LibreOffice Save As and Export as PDF: also `.~lock.<name>#` (create, modify, deleted again), the lock file's modifies and deletes. The list has Office's `~$*` but not LibreOffice's `.~lock.`, as on Linux. Windows' LibreOffice also creates `lu….tmp`, dropped by the `*.tmp` pattern.
- **What it means:** a folder "modified" event has to be treated as metadata, and `.~lock.*#` belongs in the list.
- **Data:** `after_spec_rules` in `data/summary.json`.

### F4 — Chrome and Edge temp files live about 30 ms; their names differ · **Number**

- **Measured:** Chrome: `<GUID>.tmp` created, renamed to `Unconfirmed <n>.crdownload`, renamed to `report (n).pdf`, then a modify of the final file about 110 ms after that. The temp lived 28 ms (20 to 31). Edge: `<GUID>.tmp`, renamed to `report (n).pdf.crdownload`, then `report (n).pdf`, 31 ms (25 to 45). Files get the name `report (n).pdf` when one already exists.
- **What it means:** the recorder has to wait for the rename before it can drop the temp file, and `*.crdownload` (in the list) catches both browsers' final temp names but `<GUID>.tmp` also needs the `*.tmp` pattern.
- **Data:** `data/chrome-download.jsonl`, `data/edge-download.jsonl`.

### F5 — The clipboard change arrives 3 to 13 ms after the copy key · **Number**

- **Measured:** the copy table above. The listener (`AddClipboardFormatListener`) delivered within a few ms of the program setting the clipboard. Format lists: Chrome and Edge add `Chromium internal source …` formats, Notepad adds `EnterpriseDataProtectionId`; LibreOffice offers about 20 formats; the screenshot adds `CanUploadToCloudClipboard` and `CanIncludeInClipboardHistory`.
- **What it means:** the grace for the clipboard channel is a few milliseconds, as the spec's "zero" assumes.
- **Data:** `data/*-copy-*.jsonl`, `data/lo-copy-cell.jsonl`.

### F6 — The clipboard owner: right for programs, not for the screenshot or `clip.exe` · **Confirms** (for programs) · **Contradicts** (for the other two)

- **Measured:** `GetClipboardOwner`, mapped to a process id and image: Notepad, Chrome, Edge and LibreOffice: the right process, 40 of 40. Screenshot: the owner was `SnippingTool.exe`, not the process that was sent the keys, 9 of 10 (1 of 10 had no owner), and each capture made 2 clipboard changes (10 of 10). `clip.exe`: no owner window, 10 of 10.
- **What it means:** attributing a clipboard change to the program in front works for ordinary copies, not for the screenshot tool (a different process takes over) and not for a command-line copy.
- **Data:** `owner_pid` in `data/summary.json`.

### F7 — LibreOffice's "Non-standard file format" box has no title and no default button · **Spec silent**

- **Measured:** after Enter in the Save As dialog, a window of class `SALSUBFRAME` with an empty title appeared, with the buttons "Use ODF Format" and "Use Excel 2007 Format" and a "Do not show again" tick box. UI Automation sees only its Close button. Enter does nothing. Two Tab presses reach "Use Excel 2007 Format". It appeared once per document, in the warm-up only, not in the 10 measured repetitions.
- **What it means:** a first-time Save As to `.xlsx` in LibreOffice needs a step that an accessibility tree cannot show, and it is invisible to a recorder that looks for a dialog by title. This cost four reruns (see `NOTES.md`).
- **Data:** `data/lo-save-xlsx.jsonl` (`keep_format_dialog`, `timed_from`).

### F8 — Ten minutes idle: nothing · **Number**

- **Measured:** the watchers alone for 10 minutes on Desktop, Documents, Downloads and Pictures\Screenshots, OneDrive running, the person's hands off: 0 file events, 0 clipboard changes.
- **What it means:** on this machine the four folders are quiet when nothing is happening, so "ambient" noise (spec rule R4) is not a problem here. One run, one idle period.
- **Data:** `data/idle-10min.jsonl`.

### F9 — With the spec's markers, Windows' clipboard history keeps the marked texts out · **Confirms**

- **Measured (`history`, clipboard history on):** four texts put on the clipboard alternately without and with the spec's three exclusion formats. Read back through `Clipboard.GetHistoryItemsAsync`, the 2 plain texts were in the history and the 2 marked ones were not.
- **Confirmed by eye:** the `history` stage was run a second time (API result the same: 2 plain present, 2 marked absent). The person then opened Win+V and saw only `fcs-plain-` items, no `fcs-marked-` ones.
- **Data:** `data/history.jsonl`.

---

## Numbers

| What | Setting | n | Median (p10 to p90) |
|---|---|---|---|
| Existing-file save to file event | Notepad Ctrl+S | 10 | 4.4 ms (4.0 to 6.0) |
| Save As to the real file | Notepad | 10 | 167 ms (148 to 209) |
| Save As to the real file | LibreOffice `.xlsx` | 10 | 141 ms (130 to 154) |
| Download to final file | Chrome | 10 | 210 ms (170 to 237) |
| Download to final file | Edge | 10 | 279 ms (239 to 319) |
| Print to PDF to final file | Notepad | 10 | 1,100 ms (1,072 to 1,151) |
| Copy to clipboard change | Chrome | 10 | 4.5 ms (3.8 to 5.6) |
| Browser temp file lifetime | Chrome / Edge | 10 / 10 | 28 ms / 31 ms |

## Things that did not work

- LibreOffice's first Save As runs saved nothing until the "Keep format" box was answered (F7); three earlier attempts are in `data/invalid-rows/`.
- Stages started from a background shell (`… &` inside a chain) silently did nothing in the browsers; run directly they worked (see `NOTES.md`).
- The kit's print step never found the Windows 11 print dialog (titled "Notepad - Print") and, as designed, refused to press Print in all 11 repetitions; it now works.

## Surprises and open questions

- Why does the file dialog probe the name (F2)? Is it the same for every program on this Windows build?
- The two clipboard changes per screenshot (F6): the second is probably the image format conversion, not checked.

## How to re-run this

```
cd code
set RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc
cargo build --release --manifest-path fswatch\Cargo.toml
pip install psutil comtypes
python run_fcs.py machine
python run_fcs.py notepad
python run_fcs.py lo
python run_fcs.py browser chrome
python run_fcs.py browser edge
python run_fcs.py terminal
python run_fcs.py print
python run_fcs.py screenshot
python run_fcs.py idle
python run_fcs.py history      # clipboard history must be on; then look at Win+V
python analyze.py out
```
Run each stage directly in a console, not from a background shell, and leave the machine alone.
