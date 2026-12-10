# Findings — files-other-programs-hold, Windows round

**Who:** Rudra, run by Claude Code (2026-12-10)
**Code:** `code/` here (the kit from `windows-kit/` with the changes in `NOTES.md`).
**Status:** findings written, Windows only. **Not tested on Windows:** Excel, Word (not installed), VS Code (a second copy cannot start while an update is pending), and the OneDrive online-only read (Q4; the optional stage was skipped by choice). Q5 is macOS only. The Linux round is in `../linux/`.

**What this round is.** The brief's Windows parts: a Rust holder probe (`holders`: Restart Manager `RmStartSession`/`RmRegisterResources`/`RmGetList`, the brief's `CreateFileW` share check with its error code, every `~$` and `.~lock.` marker beside the file, and file facts: size, last-write `FILETIME`, NTFS file index and the placeholder attribute bits), a Python driver that opens real programs on test files in `Documents\fhold-test`, closes them cleanly, reopens them and force-quits them (3 repetitions each, a short name `a.*` and a long name `quarterly_expense_report.*`), the 8-save test (5 saves with a change, 3 without), an idle noise watch (probe every second for 10 minutes, then every 20 ms for 30 seconds after a write), a timestamp-granularity test and a lookup-cost test.

**What it is not.** The main account with the person's own programs open. Only two programs were testable: LibreOffice Calc (`.xlsx`) and Notepad (`.csv`). Both claims about Office (claims 1 to 4 for Excel and Word) are therefore **untested**. One machine; NTFS; no SMB share.

---

## Machine

| Label | OS and exact version | CPU | RAM | Notes |
|---|---|---|---|---|
| A-win | Windows 11 Home Single Language 25H2, build 26200.9974 | Intel Core Ultra 5 125H | 7.5 GB | NTFS. Documents is a normal local folder, **not inside OneDrive**, although OneDrive runs. Antivirus: Windows Defender and Quick Heal Internet Security. 289 to 292 processes at the start. LibreOffice 26.8.3.1, Notepad 11.2609.11.0. On battery. |

---

## Short answer

**LibreOffice is a holder, but the spec's filter would throw it away.** Restart Manager lists it as `LibreOffice` (image `soffice.bin`) with `ApplicationType` **5 (`RmConsole`)**, not a window type. The spec keeps only `RmMainWindow` and `RmOtherWindow`, so the one real holder in this test is **not counted** (6 of 6 repetitions) (F1).

**LibreOffice denies write sharing, and leaves a lock file that survives a forced quit.** While the document is open, opening the file for writing fails with error 32 (`ERROR_SHARING_VIOLATION`) (6 of 6), and `.~lock.<name>#` sits beside it. The lock file is gone after a clean close (6 of 6) and **stays behind after a forced quit** (6 of 6) (F2).

**Notepad holds nothing and leaves nothing**, as the spec says: no holder, no marker, no share denial, open, closed or force-quit (6 of 6) (F3).

**A save always changes the modification time, not always the size.** Notepad and LibreOffice changed the last-write time on all 16 saves, including 3 of 3 saves where nothing had changed; the size changed only when the content changed (10 of 10, 0 of 6). LibreOffice also gives the file a **new NTFS file index on every save** (8 of 8): it replaces the file. Notepad writes in place (0 of 8) (F4).

**Nothing else held the file:** no holder at all in 600 idle probes and 1,505 probes in the 30 seconds after a write, with Defender, Quick Heal, OneDrive and the search indexer all present (F5).

**One lookup costs about 10 ms**, 11.8 ms with 600 processes running (F6).

| # | Finding | Spec |
|---|---|---|
| F1 | LibreOffice is a holder with type 5 (`RmConsole`); the spec's filter excludes it | Contradicts claims 1 and 2 |
| F2 | LibreOffice denies write share (error 32) and writes `.~lock.<name>#`; cleared on close, stale after a forced quit | Confirms claim 4 (LibreOffice); Contradicts claim 3's "Office only" |
| F3 | Notepad: no holder, no marker, no share denial | Confirms claim 5 |
| F4 | Mtime changes on every save (16/16); size only with a content change; LibreOffice replaces the file (new file index) | Confirms claim 6 (time); Contradicts "size and time" |
| F5 | No other holder in 10 idle minutes and 30 s after a write | Confirms claim 2 (for this machine) |
| F6 | Holder lookup 9.8 ms median at 292 processes, 11.8 ms at 602 | Contradicts "tens of ms" (faster) |
| F7 | NTFS timestamps move in steps of about 1 ms: 241 distinct values in 2,000 writes | Number |
| F8 | Not tested: Excel, Word, VS Code, OneDrive placeholders | Gap |

---

## The signal table

3 repetitions per row. "Holder" is what Restart Manager reported while the document was open. "Share" is the result of opening the file for read+write with all sharing allowed (`CreateFileW` from the probe). Data: `data/apps.jsonl`.

| Application | File | Holder while open (type) | Counted by the spec's filter | Write share | Marker while open | After clean close | After forced quit |
|---|---|---|---|---|---|---|---|
| LibreOffice Calc | `a.xlsx` | `LibreOffice`, `soffice.bin`, 5 (`RmConsole`) | **no** | **denied, error 32** | `.~lock.a.xlsx#` | no holder, no marker | no holder, **marker left** |
| LibreOffice Calc | `quarterly_expense_report.xlsx` | the same | **no** | **denied, error 32** | `.~lock.quarterly_expense_report.xlsx#` | no holder, no marker | no holder, **marker left** |
| Notepad | `a.csv` | none | n/a | allowed | none | none | none |
| Notepad | `quarterly_expense_report.csv` | none | n/a | allowed | none | none | none |
| Excel, Word | | not installed | | | | | |
| VS Code | `.csv` | not tested (F8) | | | | | |

After the reopen that precedes the forced quit, LibreOffice showed the holder again and the lock file again (6 of 6). The test removed the stale lock file each time (`stale_markers_removed`).

---

## Findings

### F1 — LibreOffice is a holder with `ApplicationType` 5, and the spec's filter drops it · **Contradicts** (spec claims 1 and 2)

- **The claims:** document applications appear as holders; the applications that matter are `RmMainWindow` or `RmOtherWindow` on Windows, and "sync clients, indexers and antivirus are not".
- **Measured:** the record for the open `a.xlsx`: `{"app": "LibreOffice", "type": 5, "image": "soffice.bin", "counts": false}`. Restart Manager's types are 0 unknown, 1 main window, 2 other window, 3 service, 4 Explorer, 5 console, 1000 critical. The holder is `soffice.bin`, the same process that owns LibreOffice's top-level windows, yet Restart Manager reports it as a console program; why was not found. 6 of 6 repetitions, both file names.
- **What it means:** the spec's safety rule ("is anyone editing this file?") would answer **no** for an open LibreOffice document, and the product would write over it. The lock file (F2) and the share check (F2) would catch it, but the holder filter as written does not.
- **Not tried:** Excel and Word. Their holder is the main process with a window, so they probably are type 1; not measured.
- **Data:** `data/apps.jsonl` (`open.holders`).

### F2 — LibreOffice denies write share and its lock file stays after a forced quit · **Confirms** (claim 4, for LibreOffice) · **Contradicts** (claim 3, that only Office does this)

- **Measured:** while open, `CreateFileW(GENERIC_READ|GENERIC_WRITE, share all, OPEN_EXISTING)` failed with error 32 in 6 of 6 repetitions. `.~lock.<name>#` was beside the file in 6 of 6, in both name lengths. After a clean close both signals were gone (6 of 6). After a forced quit the holder was gone and the **lock file stayed** (6 of 6).
- **What it means:** the share test finds LibreOffice even though the holder filter does not (F1). A stale lock file after a crash means a presence-only check on the marker would report an open document that no longer exists; combined with the holder list it can be told apart (marker present, no holder, write share allowed).
- **Data:** `data/apps.jsonl`.

### F3 — Notepad holds nothing and leaves no marker · **Confirms** (claim 5)

- **Measured:** no holder, no marker and an allowed write share with a `.csv` open, after a clean close, and after a forced quit, in 6 of 6 repetitions. Windows 11 Notepad was run with its saved tabs moved aside so it could not restore the previous session.
- **What it means:** an open Notepad file is invisible to every signal, so the spec's claim that this is a hole is right on Windows.
- **Data:** `data/apps.jsonl`.

### F4 — A save changes the time on every save and the size only when the content changes · **Confirms** (claim 6, time) · **Contradicts** ("size and time")

- **Measured (`saves`, 8 saves per program: 5 with a change, 3 with none):**

  | Program | Saves with a change | Size changed | Modification time changed | New file index | Saves with no change | Size changed | Modification time changed | New file index |
  |---|---|---|---|---|---|---|---|---|
  | Notepad (`a.csv`) | 5 | 5 | 5 | 0 | 3 | 0 | 3 | 0 |
  | LibreOffice (`a.xlsx`) | 5 | 5 | 5 | 5 | 3 | 0 | 3 | 3 |

- **What it means:** comparing the modification time before and after detects every save here, even one that wrote the same content. Size alone would miss a save of unchanged content (6 of 6). LibreOffice replaces the file (a new NTFS file index each time), so a lookup by file index, or a handle held open across a save, would lose the file.
- **Not tried:** an SMB share, ReFS, Excel.
- **Data:** `data/saves.jsonl`.

### F5 — No other program held the file when nothing was going on, or after a write · **Confirms** (claim 2, on this machine)

- **Measured (`noise`):** the lookup ran every second for 10 minutes on a file in `Documents` (600 probes) while the machine was idle, then every 20 ms for 30 seconds after the file was written (1,505 probes). Zero holders in both. OneDrive was running (Documents is not in its folder), Windows Defender and Quick Heal were installed, and the search indexer was on.
- **What it means:** on this machine, nothing that matters showed up as noise, so the spec's filter has nothing to exclude here. A scanner that holds the file for under about 20 ms between probes would be missed; the probe cannot see that.
- **Data:** `data/noise.jsonl` (the raw probe lines were redacted of the user's home path).

### F6 — One holder lookup takes about 10 ms · **Number** · **Contradicts** ("tens of milliseconds")

- **Measured (`cost`, 200 lookups each, Restart Manager only):** 292 processes: median 9.8 ms (p10 9.3, p90 11.2, max 15.0). 302 processes: 9.8 ms (9.1 to 11.0, max 14.0). 602 processes: 11.8 ms (11.0 to 13.0, max 17.1). The first lookup after starting a program is slower: 163 ms in the first LibreOffice repetition, 21 ms for Notepad's.
- **What it means:** doubling the process count adds about 2 ms. The "tens of milliseconds" is a safe upper bound, not the typical cost.
- **Data:** `data/cost.jsonl`.

### F7 — NTFS last-write times move in steps of about a millisecond · **Number**

- **Measured:** 2,000 appends of one byte each to a file, reading `st_mtime_ns` after each: 241 distinct values; the smallest step between distinct values was 0.24 ms and the median step 1.02 ms.
- **What it means:** two saves within about a millisecond can share a modification time. For saves a person makes by hand this does not matter.
- **Data:** `data/granularity.jsonl`.

### F8 — Not tested · **Gap**

- Excel and Word: not installed.
- VS Code: a second copy (the test needs a private profile) cannot start while the person's own VS Code is waiting to finish an update ("Code is currently being updated"). The same blocker as in `menus-and-shortcuts-without-hover`.
- OneDrive placeholders (Q4): the optional stage uploads a test file to the person's OneDrive and was not run.
- The file's placeholder attribute bits were read for every probe and were all clear (`recall_on_open`, `recall_on_data_access` false) because the folder is local.

---

## Numbers

| What | Setting | n | Median (p10 to p90) |
|---|---|---|---|
| Holder lookup | 292 processes | 200 | 9.8 ms (9.3 to 11.2) |
| Holder lookup | 602 processes | 200 | 11.8 ms (11.0 to 13.0) |
| Timestamp step | NTFS, 2,000 writes | 241 distinct | 1.02 ms median step |
| Share check on an open document | LibreOffice | 6 | denied, error 32, 6 of 6 |

## Things that did not work

- LibreOffice's first `saves` run changed nothing: the "Non-standard file format" box (empty title, no default button) was left unanswered, and Enter alone does nothing. Two Tab presses and Enter answer it. The rows are in `data/invalid-rows/`.
- VS Code and the OneDrive stage (F8).

## Surprises and open questions

- Why is `soffice.bin` reported as `RmConsole` although it owns windows? Is it always, or only when started by the launcher `soffice.exe`? A second LibreOffice window (Writer) was not tried.
- What does Excel report? The spec's filter was written with it in mind.
- Notepad rewrites the file with a new modification time even when nothing changed (3 of 3).

## How to re-run this

```
cd code
set RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc
cargo build --release --manifest-path holders\Cargo.toml
pip install psutil
set FHOLD_SKIP=vscode          # only while VS Code cannot start a second copy
python run_fhold.py machine
python run_fhold.py setup
python run_fhold.py apps
python run_fhold.py saves      # SAVE_APPS=libreoffice to run one program
python run_fhold.py granularity
python run_fhold.py noise
python run_fhold.py cost
python run_fhold.py online     # optional: uploads a test file to OneDrive, needs the person
```
Run each stage directly in a console and leave the machine alone.
