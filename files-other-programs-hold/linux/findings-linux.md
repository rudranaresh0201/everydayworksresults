# Findings — files-other-programs-hold, Linux round

**Who:** Rudra (run unattended, 2026-11-09 and 2026-11-21)
**Code:** private scratch repo `rudranaresh0201/everydayworksresults` (access on request), commit `8000547`, folder `files-other-programs-hold/linux/code/`, plus one change made on 2026-11-21 (an app filter for the saves part, `SAVE_APPS`) on local branch `exp/files-other-programs-hold`. Script names below are in that folder.
**Status:** findings written. Linux only. Windows and macOS are not measured.

**What this round is.** The parts of the brief that exist on Linux: the holder probe (Task 2), the applications we have (Task 3), noise, saves and timestamp granularity (Task 4.1–4.2), and the lookup cost (Q6). The applications ran on a **private `Xvfb` display** with Openbox, its own D-Bus session and its own `HOME` (`code/xs`), so their documents were in `/var/tmp/xs-62/home/Documents`. The noise test (Q2) used the real `~/Documents` folder, since that is what the question is about.

**What it is not.** Office and Numbers do not run on Linux, so claims 3 and 4's Office parts, and the Windows share-mode check, are not tested here. There is no sync client on this machine, so the online-only part (Q4) and the sync-client noise have nothing to measure. Q5 is macOS only. No real login session was used for the applications.

All data is in `data/`. Paths in the data have the home folder replaced by `~`.

---

## Machine

| Label | OS and exact version | Session | CPU | RAM | Notes |
|---|---|---|---|---|---|
| A-lx-xvfb | Ubuntu 26.04.1 LTS, kernel 7.0.0-42 (Nov 9) / 7.0.0-43 (Nov 21) | Applications: Xvfb + Openbox 3.6.1, private D-Bus. Noise test: the normal GNOME 50 Wayland login | Intel Core Ultra 5 125H | 6.8 GB | `~/Documents` and `/var/tmp` on ext4. `kernel.yama.ptrace_scope=1` |

**Versions:** LibreOffice 26.8.1.1, GNOME Text Editor 50.1 (GTK 4.22.4), VS Code 1.143.1. Details in `data/machine.txt`.

**The probe** (`holders/`, Rust) takes a path and prints every process whose `/proc/<pid>/fd/*` link resolves to that file (pid, name, fd, open flags), every LibreOffice or Office marker beside it, the file's `stat`, how many processes it scanned, how many it could not read, and the time each part took.

---

## Short answer

**LibreOffice is visible; the two editors are not.** LibreOffice Calc holds the open `.xlsx` read-write and writes `.~lock.<name>#` beside it, for both name lengths, 6 of 6 cycles. GNOME Text Editor and VS Code hold nothing and write no marker while the file is open (F1, F2).

**A forced quit leaves LibreOffice's marker behind**, every time. The holder disappears with the process, so the two signals then disagree (F1).

**Every save changed the modification time**, in all three apps, even Ctrl+S on a document with no change. Size alone is not enough: one LibreOffice save kept the same size. ext4 records a distinct time on every write (F3, F4).

**Nothing held files in `~/Documents` long enough to be seen**: no holder in 10 idle minutes, in 30 s after a write polled every 20 ms, or in 2,674 back-to-back scans after 10 writes. On Nov 9 an unidentified process opened the file three times about 0.29 s after each write (F5).

**One lookup costs 6–10 ms** with 400–900 processes. About two thirds of the processes cannot be read at all (F6).

| # | Finding | Spec |
|---|---|---|
| F1 | LibreOffice: holder + `.~lock.` marker while open; both clear on a clean close; after a forced quit the marker stays | Confirms claims 1 and 4 (LibreOffice part) |
| F2 | Text Editor and VS Code hold nothing and leave no marker | Confirms claim 5; VS Code too |
| F3 | Every save changed mtime (15 of 15, and 3 of 3 unmodified saves); size changed in 14 of 15 | Confirms claim 6 for mtime; size alone is not enough |
| F4 | ext4 timestamps: 2,000 writes, 2,000 distinct mtimes, steps of about 9 µs | Number |
| F5 | No holder seen in `~/Documents` noise; unattributed opens at +0.29 s on Nov 9 | Spec silent (Linux filter) |
| F6 | Lookup 6.1 / 7.3 / 9.7 ms at 401 / 601 / 901 processes; 276 of 401 unreadable | Number; confirms claim 9's order of magnitude |
| F7 | Save style differs: LibreOffice and Text Editor replace the file (new inode), VS Code writes in place | Spec silent |

---

## Task 1 — the spec's claims, before measuring

1. Office-type apps hold the open document → **testable here for LibreOffice only.**
2. Sync clients, indexers and antivirus are filtered out (macOS/Windows rule); on Linux every holder counts → **noise measured; no sync client here.**
3. Office denies write share → **Windows only, not tested.**
4. Office `~$` files; LibreOffice lock on all three systems, deleted on a clean close → **LibreOffice part testable.**
5. Plain text editors hold nothing and leave no marker → **testable (Text Editor, VS Code).**
6. Size and mtime change on every save → **testable.**
7. Seatbelt read of a dataless file → **macOS only.**
8. TCC prompt for a background program → **macOS only.**
9. One lookup costs tens of milliseconds → **testable.**

---

## The signal table

3 cycles per row. Each cycle: open → 5 probes → the app's own Quit (Ctrl+Q) → 5 probes → reopen → SIGKILL every process of the app → 5 probes. Data: `data/signals.jsonl.gz`.

| App | File | While open: holder (flags) | While open: marker | After clean close | After forced quit |
|---|---|---|---|---|---|
| LibreOffice Calc | `a.xlsx` | `soffice.bin`, read-write (`O_RDWR`), 3/3 | `.~lock.a.xlsx#`, 3/3 | no holder, no marker, 3/3 | no holder; **marker left**, 3/3 |
| LibreOffice Calc | `quarterly_expense_report.xlsx` | `soffice.bin`, read-write, 3/3 | `.~lock.quarterly_expense_report.xlsx#`, 3/3 | no holder, no marker, 3/3 | no holder; **marker left**, 3/3 |
| GNOME Text Editor | `a.csv` | none, 3/3 | none | none | none |
| VS Code | `a.csv` | none, 3/3 | none | none | none |

LibreOffice's marker keeps the whole file name for both lengths; there is no short form like Office's `~$`. The runner removed each stale marker before the next cycle, so a stale lock never affected the next open.

---

## Findings

### F1 — LibreOffice holds the file and marks it; a forced quit leaves the marker · **Confirms** (claims 1 and 4, LibreOffice part)

- **The claim:** an office-type application holds an open document's file and appears as a holder; LibreOffice writes `.~lock.<name>#` and deletes it on a clean close.
- **Measured (6 cycles, 2 file names):** `soffice.bin` held the file read-write (`O_RDWR`) in every probe while it was open, and `.~lock.<name>#` was beside it. After Ctrl+Q both were gone in 6 of 6. After SIGKILL the holder was gone and the marker **stayed** in 6 of 6.
- **What it means:** after a crash, the marker alone says "open" while the holder says "closed". A check that trusts either signal alone would give a false "file is open" after every crash.
- **Data:** `data/signals.jsonl.gz`, `data/run.log`.

### F2 — GNOME Text Editor and VS Code hold nothing and leave no marker · **Confirms** (claim 5)

- **The claim:** plain text editors hold nothing and leave no marker, which makes them invisible.
- **Measured (3 cycles each):** with `a.csv` open, no probe found a holder or a marker, for both apps. Both read the file and close it.
- **What it means:** on Linux, a `.csv` open in either editor cannot be detected by holder or marker. VS Code, which the brief lists separately, behaves like a plain editor.
- **Data:** `data/signals.jsonl.gz`.

### F3 — Every save changed the modification time; size alone missed one · **Confirms** (claim 6, for mtime)

- **The claim:** size and modification time change whenever an application saves.
- **Measured (5 counted saves per app after a warm-up, plus one Ctrl+S with nothing changed):**

  | App | Saves | mtime changed | size changed | inode changed | Ctrl+S, unmodified |
  |---|---|---|---|---|---|
  | LibreOffice Calc (`.xlsx`) | 5 | 5 | 4 | 5 | mtime changed, size same, new inode |
  | GNOME Text Editor (`.csv`) | 5 | 5 | 5 | 5 | mtime changed, size same, new inode |
  | VS Code (`.csv`) | 5 | 5 | 5 | 0 | mtime changed, size same, same inode |

  One LibreOffice save produced a file of exactly the same size (6,079 → 6,079 bytes).
- **What it means:** comparing mtime catches every save here; comparing size alone does not. All three apps also rewrote the file on a save with no change.
- **Note:** the 2 Text Editor rows from the interrupted Nov 9 run showed the **same** inode (in place); the complete run on Nov 21 showed a new inode on all 6 saves. The cause was not found. The Nov 9 rows are kept apart in `data/saves-interrupted-2026-11-09.jsonl`.
- **Data:** `data/saves.jsonl`.

### F4 — ext4 gives every write its own timestamp · **Number**

- **Measured:** 2,000 one-byte appends in a row on ext4 (`/var/tmp`) gave 2,000 distinct `st_mtime_ns` values, with steps of about 9 µs (median 9,193 ns, smallest 8,737 ns). `stat -f` names the filesystem type "ext2/ext3", because ext4 shares their magic number; `findmnt` reports ext4.
- **What it means:** on ext4, two saves cannot share a modification time. No SMB share was available.
- **Data:** `data/granularity.jsonl`.

### F5 — No holder was seen in `~/Documents`; unattributed opens on Nov 9 · **Spec silent** (the Linux filter)

- **The claim:** on Linux every holder counts (there is no filter). The spec does not say what non-application processes hold files there.
- **Measured:**
  - **Idle, 10 minutes,** probe every second on a file in the real `~/Documents`: no holder in 600 scans.
  - **After a write, 30 s,** probe every 20 ms: no holder in 1,493 scans.
  - **Nov 21, 10 writes,** back-to-back scans for 1.5 s after each (about 4 ms apart): no holder in 2,674 scans. No indexer process (`tracker`) was running.
  - **Nov 9, inotify** on the same folder: after each of two writes, something opened the file three times about 0.29 s later. inotify does not name the process, and the probe never caught it, so it held the file for less than one scan.
- **What it means:** on this machine, background holds in `~/Documents` were too short to see. A short-lived holder can still coincide with a lookup and, with no filter on Linux, count as "open". This was not observed.
- **Data:** `data/noise.jsonl`, `data/noise-inotify.jsonl`, `data/noise-identify.json`.

### F6 — One lookup takes 6–10 ms, and most processes can't be read · **Number**

- **The claim:** one holder lookup costs tens of milliseconds (reasoned, unmeasured).
- **Measured (50 lookups after a warm-up, at each process count, idle `sleep` processes added):**

  | Processes | Median ms | p10–p90 ms | Could not read |
  |---|---|---|---|
  | 401 | 6.12 | 5.12–6.93 | 276 |
  | 601 | 7.33 | 5.95–8.49 | — |
  | 901 | 9.70 | 8.45–11.17 | — |

  With LibreOffice open on the private display (428 processes), a lookup took 14 ms.
- **What it means:** the cost is a few milliseconds, at the low end of "tens", and grows slowly with the process count. The unreadable two thirds are almost all other users' processes (root, system services), whose `/proc/<pid>/fd` is closed to us, so a holder owned by another user would be invisible. A recount on Nov 21 found 280 processes of other users, and 3 of the person's own 101 that could not be read either (likely sandboxed helpers; not identified). The applications tested were all readable.
- **Data:** `data/cost.jsonl.gz`.

### F7 — Apps save in two different ways · **Spec silent**

- **Measured:** LibreOffice and Text Editor write a new file and rename it over the old one (new inode on every save). VS Code rewrites the same file (same inode on every save). See the table in F3.
- **What it means:** anything that remembers a document by its inode, or keeps it open across a save, loses it after a LibreOffice or Text Editor save. Comparing by path and mtime works for both.

---

## Numbers

| What | App / setting | n | Median | p10 | p90 |
|---|---|---|---|---|---|
| Lookup, all parts | 401 processes | 50 | 6.12 ms | 5.12 | 6.93 |
| Lookup, all parts | 601 processes | 50 | 7.33 ms | 5.95 | 8.49 |
| Lookup, all parts | 901 processes | 50 | 9.70 ms | 8.45 | 11.17 |
| mtime step, ext4 | 2,000 appends | 1,999 steps | 9,193 ns | — | — |

## Things that did not work

- The first saves run (Nov 9) stopped during Text Editor's saves. It was re-run for Text Editor and VS Code on Nov 21 with `SAVE_APPS`; the LibreOffice rows are from Nov 9.
- Firefox and a sync client could not be tested (Firefox is a snap that cannot reach a private display; no sync client is installed).

## Surprises and open questions

- Which process opened the file 0.29 s after each write on Nov 9 is unknown; it was not running on Nov 21.
- Text Editor's save style differed between the two days (F3 note).

## How to re-run this

```
cd files-other-programs-hold/linux/code
cargo build --release --manifest-path holders/Cargo.toml --target-dir /var/tmp/fhold-target
python3 run_fhold.py granularity cost signals saves     # apps on private display :62
python3 noise.py                                        # the ~/Documents noise test
```
