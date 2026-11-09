# files-and-clipboard-side-effects — what a click leaves behind, and when

**Platforms:** macOS · Windows · Linux (X11 session)
**Language:** Rust (the `notify` crate for files). Python is fine for the clipboard parts and the analysis.
**Time:** about 2 days in total (task times below)
**Kind:** Core
**Do this first:** nothing required

---

## In one paragraph

Some actions in a demonstration *produce something*: clicking Save writes a file, `Ctrl+C` fills the clipboard, a screenshot shortcut creates an image, a download lands in Downloads. The recorder watches the file system and the clipboard, and has to decide **which action caused each change.** It does that partly by timing: a file that appears 300 ms after a click on "Export" was probably caused by it. It also filters out noise from the many files that appear on any real computer for unrelated reasons. The spec's timing windows and noise rules are guesses. You will measure how long real applications take to produce their files and clipboard changes, and what extra files they write along the way.

---

## Background: what you need to know first

### File-system watchers

Instead of scanning folders over and over, a program can ask the OS to **notify** it when something in a folder changes. That is the callback idea again.

| OS | Mechanism | Notes |
|---|---|---|
| macOS | **FSEvents** | Reports *paths* that changed, sometimes batched and delayed. Does not say which process did it. |
| Windows | **`ReadDirectoryChangesW`** | Reports file names and the kind of change. Does not say which process. |
| Linux | **inotify** | Reports create / modify / rename / delete per file. Does not say which process. |

The Rust crate **`notify`** wraps all three behind one interface. It is the crate the spec names.

### Applications rarely "just write a file"

To avoid corrupting a file if they crash halfway through, most applications save like this: write everything to a **temporary file** with a strange name, then **rename** it to the real name in one step. Office applications also create **lock files** (Microsoft Office: `~$Report.docx`; LibreOffice: `.~lock.Report.ods#`) while a document is open. Browsers download into `report.pdf.crdownload` (Chrome) or `report.pdf.part` (Firefox) and rename at the end. On macOS, saving can produce names like `Report.docx.sb-1a2b3c4d-XyZ123`. To a watcher, one "Save" can look like five events.

### The clipboard

The **clipboard** holds whatever was last copied. It can hold several **formats** at once: the same copied cell might be offered as plain text, as formatted text, and as an image. Watching it:

| OS | How to notice a change | Who owns the new content |
|---|---|---|
| macOS | `NSPasteboard.general.changeCount` increases. There is no notification, so you must **poll** it. | Not available |
| Windows | `AddClipboardFormatListener` sends your window a `WM_CLIPBOARDUPDATE` message | `GetClipboardOwner()` returns a window handle; you can get its PID |
| Linux X11 | The XFixes extension tells you when the selection owner changes | The owner is a window; its `_NET_WM_PID` property gives a PID |

### Clipboard managers

Tools like Win+V clipboard history on Windows, and Maccy, Alfred or Raycast on macOS, keep a history of everything copied. If the product briefly puts data on the clipboard during a routine, those tools could store it forever. The spec relies on special marker formats that politely ask clipboard managers to ignore an item.

---

## What the spec says

From `teaching-pipeline.md`, sections **"Passive observation channels," "Active capture on hotkey,"** and **"Attributing side effects to actions."** From `replay-engine.md`, section **"The clipboard":**

1. **Timing:** the default window for tying a change to an action is **1,500 ms** (*reasoned default, unmeasured*). It adapts to the person's pace, `clamp(1.2 × median gap between actions, 500 ms, 3000 ms)`, and scores highest for changes within **300 ms** of the action.
2. **Noise rules:** discard `.DS_Store`, `Thumbs.db`, `~$*` Office locks, `*.crdownload` / `*.part` / `*.tmp`, `.dropbox*`, iCloud staging files, and macOS `*.sb-????????-??????` temporary files. A create of `X.tmp` renamed to `X` within **500 ms** collapses to one create of `X`. **Three or more events on one path at intervals within ±15% of each other** count as a background sync loop and are ignored.
3. **macOS clipboard:** poll `changeCount` every **250 ms**.
4. **No process identity for file writes** on any OS without special privileges. Clipboard ownership **is** available on Windows and X11.
5. **Screenshot folders** are found by: `defaults read com.apple.screencapture location` (macOS); `%USERPROFILE%\Pictures\Screenshots` plus the Snip & Sketch temp path (Windows); `XDG_PICTURES_DIR` and desktop defaults (Linux).
6. **Clipboard history suppression:** `org.nspasteboard.TransientType` and `ConcealedType` on macOS; `ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory = 0` and `CanUploadToCloudClipboard = 0` on Windows. "X11 has no convention."

### Why we are not sure all of this is true

The timing numbers are guesses. Slow applications (an Excel export, a Print to PDF) may take seconds, landing outside the window. The noise list was written from memory; real applications may produce patterns it misses, which would become phantom steps, or it may catch real files. The clipboard-history markers depend on every clipboard manager honouring them.

---

## The questions

- **Q1.** For each producing action below, how long from the click (or keypress) to the first file event, and to the *final* file being complete?
- **Q2.** What exact sequence of file events does each action produce? Does the spec's noise list and rename rule reduce it to exactly one "file created"?
- **Q3.** What background file noise does an idle computer produce in Desktop, Documents and Downloads over 10 minutes? Does the sync-loop rule catch it?
- **Q4.** How long from a copy to the clipboard change being noticed? With macOS polling at 250 ms, what is the delay?
- **Q5.** Is the clipboard owner's PID available and correct on Windows and X11?
- **Q6.** Do the clipboard-history markers keep data out of Win+V history and Maccy?

---

## Tasks

### Task 1 — Read
Read the spec sections named above. Write the noise list and the rename rule as a small function in pseudocode. You will implement it in task 4.

### Task 2 — A watcher with a click log
Write a program that:

1. Watches Desktop, Documents, Downloads and the screenshot folder (found as in spec point 5) with `notify`, **recursively**, logging every raw event with a monotonic timestamp: kind of event, path(s).
2. Also logs every mouse click and key **category** with a timestamp, using your input logger, so you can measure click-to-file delay.

### Task 3 — The producing actions
Do each action 5 times per OS, and save the logs:

| Action | How |
|---|---|
| Save new document | Editor: type text, Save As → Documents |
| Save existing document | Editor: change it, Save (keyboard shortcut) |
| LibreOffice save | Calc: Save As `.xlsx` into Documents |
| Export to PDF | LibreOffice: File → Export as PDF |
| Print to PDF | Any app: Print → Save as PDF (macOS) / Microsoft Print to PDF (Windows) / Print to File (Linux) |
| Screenshot shortcut | `Cmd+Shift+4` and select / `Win+Shift+S` / `PrtScn` |
| Browser download | Download a small PDF in Chrome and in Firefox |
| Copy text | Select a sentence in a browser, Copy |
| Copy a cell | LibreOffice Calc, copy one cell |

### Task 4 — Analyse the file events
For each action:

1. List the raw event sequence for one repetition (e.g. `create X.tmp → modify X.tmp ×3 → rename X.tmp→X`).
2. Run your noise filter and rename rule from task 1 over it. Does exactly one meaningful "created X" survive? If not, what slipped through or what was wrongly dropped?
3. Report the delay from the click to the first event, and to the last event, as median and max of 5.

Then leave the computer **idle for 10 minutes** with only the watcher running, plus whatever normally runs: a cloud-sync client like Dropbox, OneDrive or iCloud if you have one on the test account. List everything that happened. Does the sync-loop rule catch it?

### Task 5 — Clipboard
1. Write a clipboard watcher per OS using the mechanism in the background table. On macOS, poll `changeCount` at 250 ms, and also at 50 ms for comparison.
2. Measure the delay from the copy keypress (from your input log) to the change being noticed, 10 copies per OS.
3. On Windows and X11, read the owner's PID on each change and check it is the application you copied from. Try copying from a browser, from LibreOffice and from a terminal.
4. **History suppression:** write a small program that puts text on the clipboard with the spec's markers:
   - macOS: add the `org.nspasteboard.TransientType` type alongside the text;
   - Windows: register the `ExcludeClipboardContentFromMonitorProcessing` format and add it, plus `CanIncludeInClipboardHistory` set to 0.

   Then check whether the text appears in Win+V history (Windows) or in Maccy (macOS, free from maccy.app). Then do the same **without** the markers, as a control.

---

## What to record

In `findings.md`:

- **The delay table:** action × OS → click-to-first-event and click-to-final-file, median and max.
- **The event sequence** of each action, raw and after your filter. Flag anything the filter got wrong.
- **The idle-noise list** and whether the rules handle it.
- **Clipboard:** detection delay per OS (and both polling rates on macOS); owner-PID correctness.
- **History suppression:** worked / did not, per tool.
- **A Number finding** for the attribution window, based on your delays. Should 1,500 ms be larger or smaller? Should the 300 ms "full score" zone be different?
- **Contradicts** findings for any noise pattern the spec missed or any rule that dropped a real file.

## When you are done

- [ ] Nine producing actions × 5 repetitions × 3 OSes logged.
- [ ] Noise filter run over every log.
- [ ] Idle noise captured on each OS.
- [ ] Clipboard timing, ownership and history suppression tested.

## Traps and tips

- **FSEvents on macOS batches events** and may deliver them up to a second or so late, unless the watcher is configured for low latency. Note how `notify` is configured; its defaults matter.
- **Rename events look different on each OS:** sometimes one event with two paths, sometimes a "from" and a "to" event. Log them raw first, then interpret.
- **Do not copy anything private** while the clipboard watcher is logging. Use the test account.
