# Findings — files-and-clipboard-side-effects, Linux round

**Who:** Rudra (run unattended, 2026-11-09)
**Code:** private scratch repo `rudranaresh0201/everydayworksresults` (access on request), commit `3cde078`, folder `files-and-clipboard-side-effects/linux/code/`
**Status:** findings written. Linux (X11 on a private display) only. Windows and macOS not measured.

**What this round is.** The brief's producing actions that exist on Linux, each repeated 10 times after one warm-up, with every raw file event and clipboard change logged on one clock. Every app ran on its own private `Xvfb` display with Openbox, its own D-Bus and its own `HOME` (`code/xs`). The "click" is a key or click injected with `xdotool` into that private display only. The user's desktop and real files were never touched.

**The spec has changed since the brief was written.** The brief quotes a 1,500 ms attribution window, a 300 ms full-score zone, a "`X.tmp` renamed to `X` within 500 ms" rule and a "±15% sync loop" rule. Main at `5c09008` has none of these. `teaching-pipeline.md`, "Attributing side effects to actions" (line 2106), now ends an action's window at **the next input event**, with a grace equal to the channel's reporting delay ("zero" for inotify and the X11 selection-owner change). The noise rules (lines 528–532) now drop the temp half of an atomic rename, metadata-only changes and "ambient" paths. **The rules applied below are the current spec's.** The brief's timing questions are still answered, as measured delays. Spec line numbers are from `5c09008`. All data is in `data/`.

---

## Machines

| Label | OS and exact version | Session type | CPU | RAM | Notes |
|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-42, ext4 | X11: Xvfb 1920×1080 + Openbox 3.6.1, private D-Bus | Intel Core Ultra 5 125H | 6.8 GB | On battery, balanced profile |

**Versions:** GNOME Text Editor 50.1 (GTK 4.22.4, saving through `xdg-desktop-portal-gtk`), LibreOffice 26.8.1.1, Chrome 156.0.8078.47, xterm (Ubuntu 26.04). Details in `data/machine.txt`.

**The instrument.** `code/fswatch/`, Rust:
- `fswatch files DIR…` uses the `notify` crate's recommended watcher, which on Linux is **inotify** (checked in `notify`'s source: `INotifyWatcher` is `RecommendedWatcher` on Linux). It watches Desktop, Documents, Downloads and Pictures/Screenshots of the private `HOME`, recursively.
- `fswatch clip` uses **XFixes `SelectSelectionInput`** on CLIPBOARD and PRIMARY. On each change it resolves the owner window to a PID two ways: the spec's (`_NET_WM_PID` on the owner window, then on its `WM_CLIENT_LEADER`) and the X server's own record of the client that created the window (X-Resource extension, `XResQueryClientIds`).

Every line carries `CLOCK_MONOTONIC`, read the moment the event reached the program. The driver (`code/run_fcs.py`) stamps the producing key with Python's `time.monotonic()`, the same clock, immediately before the `xdotool` call. That call takes 17–47 ms (median per action in `data/summary.json`), so **each delay below may be up to that much too long**. The key lands somewhere inside the call.

---

## Short answer

**Timing.** Every file and clipboard change was reported while it happened. inotify and the XFixes owner change both deliver at once, as the spec says (grace zero).
- Clipboard changes arrived within 26–33 ms of the start of the key call.
- Files took 25 ms (a save over an existing file) to 960 ms (LibreOffice saving `.xlsx`).
- A Save As through the GNOME file portal took about 530 ms before the first event.

So an action's window that ends at the next input event loses the file whenever the person acts again sooner than that: 0.5–1 s after Save in Text Editor or LibreOffice (F1).

**Noise.** With the current rules applied with hindsight, Chrome's download and Text Editor's saves reduce to exactly one created file, 10/10. They need two things the spec does not spell out:
- the recorder has to **wait for the rename** before it can drop the temp file (temp files lived 1–147 ms);
- the temp names (`.goutputstream-XXXXXX`, `.com.google.Chrome.XXXXXX`) are **not in the noise list**, so they are dropped only by the atomic-rename rule (F2).

**LibreOffice's lock file `.~lock.<name>#` slips through on every save and export, 20/20**: the list has Office's `~$*` but not LibreOffice's lock (F3).

**Clipboard owner PID.** The spec's `_NET_WM_PID` found the right program only for LibreOffice (10/10). For Chrome and xterm the owner window has no `_NET_WM_PID` at all (0/30). The X server's own record (X-Resource) named the right process in every case, 40/40 (F4). LibreOffice also sets the owner to "none" for about 1 ms before setting it to its window, on every copy (F5).

**Not measured here, deliberately:**
- **Print to file.** The print dialog on the private display lists this machine's **real printer**, even with `CUPS_SERVER` pointed nowhere. An unattended run could have printed on paper (F7).
- **The screenshot shortcut.** Openbox has no screenshot tool, and keys cannot be injected into the headless GNOME Shell stand-in.

---

## The delay table

From the start of the key call that did the producing action to the first file event, and to the final file being complete (the last `CLOSE_WRITE` on, or rename onto, the final name). n = 10 each, after a warm-up. Median, with p10–p90 in brackets, and max.

| Action | What the producing key was | Click → first event, ms | Click → final file complete, ms | Raw events per repetition |
|---|---|---|---|---|
| Text Editor: Save As a new document | Return in the portal's Save dialog | 531 (529–532), max 533 | 549 (546–552), max 553 | 4 |
| Text Editor: save an existing document | Ctrl+S | 26 (23–27), max 29 | 30 (27–47), max 172 | 10–11 |
| LibreOffice Calc: Save As `.xlsx` | the "Use Excel 2010–365!" button, pressed through AT-SPI | 836 (828–842), max 844 | 928 (910–955), max 962 | 25 |
| LibreOffice Calc: Export as PDF | Return in the file dialog | 559 (556–584), max 584 | 648 (610–674), max 687 | 22 |
| Chrome: download a 20 KB PDF from a local server | Return in the address bar | 37 (34–40), max 40 | 44 (40–47), max 48 | 18 |

| Copy | Selection | Key → owner change, ms |
|---|---|---|
| Chrome: Ctrl+A, Ctrl+C on a page | CLIPBOARD (and PRIMARY) | 27 (25–29), max 30 |
| LibreOffice Calc: Ctrl+C on one cell | CLIPBOARD (two changes, F5) | 26 (25–28), max 28 |
| xterm: drag-select | PRIMARY only (xterm's default) | 33 (31–37), max 39 |
| xterm with `selectToClipboard: true`: drag-select | CLIPBOARD | 32 (31–34), max 35 |

---

## Findings

### F1 — Files land 25–960 ms after the click; Save As through the GNOME portal takes about 530 ms · **Number**

- **The spec says:** `teaching-pipeline.md` line 2134: an action's window "runs from the action to the earliest of the next input event, the start of a capture hole …, or the end of the recording". The grace "is the channel's reporting delay, and no more", and is zero for inotify and the X11 selection-owner change. (The brief's 1,500 ms window and 300 ms full-score zone are gone from main.)
- **What we measured:** the delay table above. The channel itself adds nothing measurable: inotify events and XFixes notifications arrived within a millisecond of the write or copy they report. Where a delay is long, the time is spent **inside the application before it writes**:
  - Text Editor's Save As waits about 530 ms for the portal dialog to hand back the file;
  - LibreOffice spends about 830 ms between the "Keep format" click and its first write.
- **How:** `run_fcs.py editor lo chrome`, 10 repetitions each after a warm-up. `analyze.py` gives `data/summary.json`.
- **What should change in the spec, if anything:** the "next input event" rule is right to give the channel zero grace, but a person who clicks again less than 0.6 s (Text Editor Save As) or 0.95 s (LibreOffice `.xlsx`) after the producing click cuts the window before the file exists. The file then goes to the catch-net question. The brief's old 1,500 ms window would have caught all of these, and 300 ms would have caught only the saves over an existing file and the downloads.

### F2 — Chrome's and GTK's temp files are not in the noise list; they are dropped only by the atomic-rename rule, which needs the recorder to wait for the rename · **Spec silent**

- **The spec says:** line 528, noise list: "`.DS_Store`, `Thumbs.db`, `~$*` Office locks, `*.crdownload`/`*.part`/`*.tmp`, `.dropbox*`, iCloud staging, macOS `*.sb-????????-??????`". Plus the "temp half of an atomic rename" and line 530: "A temporary source name (`X.tmp`) is already matched by the known-noise patterns above, so what survives is one create of `X`."
- **What we measured:** raw sequences (one repetition each, times from the click):
  - **Text Editor saving an existing file (GIO's atomic replace):** create `.goutputstream-8N5XY3` (26 ms) → write → rename to `existing.txt` (30 ms).
  - **Chrome download:** create `.com.google.Chrome.L9FIa5` (35 ms) → rename to `Unconfirmed 918394.crdownload` (43 ms) → rename to `report (1).pdf` (45 ms).

  Neither `.goutputstream-*` nor `.com.google.Chrome.*` matches the noise list. With the rule "a rename's source is dropped, with its earlier events", both reduce to exactly one create of the final file, **10/10 each**. But that needs hindsight: the temp file existed 1.0–8.5 ms (Chrome) and 3.4–147 ms (Text Editor) before its rename. A filter that decides each event as it arrives would first report a new `.goutputstream-…` or `.com.google.Chrome.…` file.
- **How:** `analyze.py`, `apply_rules`, on every repetition. Raw events are in `data/events/`.
- **What should change in the spec, if anything:**
  - The noise list should name the Linux temp patterns: `.goutputstream-??????` (every GIO app saving with `g_file_replace`), and Chrome's `.com.google.Chrome.??????` (the macOS counterpart of which would be similar).
  - Or the spec should say that events on a path are held until it is clear whether the path is a rename source. The 147 ms worst case is an upper bound seen here.
  - Chrome names repeated downloads `report (1).pdf`, `report (2).pdf`. The final name is not the one the server sent, so the attribution should read it from the rename, not predict it.

### F3 — LibreOffice's lock file `.~lock.<name>#` survives the noise filter on every save and export · **Contradicts**

- **The spec says:** line 528 lists "`~$*` Office locks" as noise. LibreOffice's lock name is not in the list.
- **What we measured:** every LibreOffice save and export (20 of 20):
  1. creates `.~lock.calc-1.xlsx#`;
  2. writes the document through a `lu…tmp` file that is **deleted, not renamed**, while the final file is created and written directly;
  3. deletes the previous document's lock.

  After the current rules, each repetition leaves **the final file plus a created and a deleted `.~lock.…#`**. Export as PDF creates and deletes `.~lock.export-1.pdf#` within about 60 ms.
- **How:** as F2.
- **What should change in the spec, if anything:** add `.~lock.*#` to the noise list. The brief's own `files-other-programs-hold` table names this file as LibreOffice's lock.

### F4 — `_NET_WM_PID` on the selection owner names the copying program for LibreOffice only; for Chrome and xterm it is missing, while X-Resource is right every time · **Contradicts**

- **The spec says:** line 2130: what is free is "clipboard ownership … on X11 (selection owner → `_NET_WM_PID`)".
- **What we measured**, one check per copy (10 copies each):

| Copied from | Owner window's `_NET_WM_PID` (then `WM_CLIENT_LEADER`'s) | X-Resource client PID |
|---|---|---|
| LibreOffice Calc | right, 10/10 | right, 10/10 |
| Chrome | **missing**, 0/10 | right, 10/10 |
| xterm (PRIMARY) | **missing**, 0/10 | right, 10/10 |
| xterm (CLIPBOARD) | **missing**, 0/10 | right, 10/10 |

  Chrome and xterm own the selection through a window that carries neither `_NET_WM_PID` nor `WM_CLIENT_LEADER`. "Right" means the PID was one of that app's processes on the private display.
- **How:** `fswatch clip`, `analyze.py`, `owner_pid`.
- **What should change in the spec, if anything:** on X11, read the owner's PID with the X-Resource extension (`XResQueryClientIds`, `XRES_CLIENT_ID_PID_MASK`), present on Xorg and Xvfb here, and use `_NET_WM_PID` only as a fallback. With `_NET_WM_PID` alone, a copy from a browser is "not attested".

### F5 — LibreOffice sets the clipboard owner to "none" and then to itself, on every copy · **Spec silent**

- **What we measured:** each Ctrl+C in Calc produced two CLIPBOARD owner changes about 1 ms apart: owner 0 (no owner) first, then LibreOffice's window. 10/10.
- **What should change in the spec, if anything:** a watcher that reads the owner on the first notification sees "no owner" and attests nothing. It should take the last owner change in a short burst.

### F6 — A program's clipboard is lost when it exits, because the private display has no clipboard manager · **Spec silent** (seen once, not measured)

- **What we saw:** while testing the watcher, a small GTK program that set the clipboard and then exited produced a `SELECTION_CLIENT_CLOSE` with no new owner: the clipboard became empty. On a desktop with a clipboard manager that would not happen. On the spec's own `Xvfb` replay display there is none.
- **What should change in the spec, if anything:** relevant to `replay-engine.md`, "The clipboard": on the run's `Xvfb` display, a value copied by an app that then quits is gone.

### F7 — The print dialog on a private display still offers the machine's real printers · **Spec silent**

- **What we saw:** GNOME Text Editor's print dialog, opened on the private display with `CUPS_SERVER` set to a socket that does not exist, listed "Print to File" and the machine's real network printer. The Print button was disabled because no printer was selected, so nothing was printed. The print-to-file action was then left out, so that an unattended run could not print on paper.
- **What should change in the spec, if anything:** a routine that prints, run on the hidden display, reaches real printers. That may be intended, but it is a real-world side effect a person cannot see happening.

---

## Numbers

All in the delay tables above, from `data/summary.json`.

## Things that did not work

- **Ptyxis** (Ubuntu's terminal) could not start a shell on the private session ("Terminal (Failed)"), so the terminal rows use xterm.
- **The LibreOffice "Keep current format" window has no title**, and its focus starts on the "Do not show again" checkbox, so Return does not press the right button. The button was pressed through AT-SPI by name.
- **Firefox:** a snap, cannot reach a private display.
- **Clipboard-history suppression (Q6):** not testable here. The spec already says "X11 has no convention" (`replay-engine.md` line 2205), and no clipboard manager is installed.

## How to re-run this

```
cd experiments/files-and-clipboard-side-effects/code
(cd fswatch && CARGO_TARGET_DIR=/var/tmp/fcs-target cargo build --release)
./run_all.sh editor lo chrome term idle      # about 30 minutes; /var/tmp/fcs-run/out
python3 analyze.py ../data
```
