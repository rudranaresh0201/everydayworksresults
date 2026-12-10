# files-other-programs-hold — Windows kit

The Windows round of the brief: Tasks 2–4 and Q1–Q4, Q6. Q5 is macOS only. The Linux round is in `../linux/` (F1–F7).

**Status: not yet run on Windows.** Written on Linux on 2026-11-21. `holders` passes `cargo check --target x86_64-pc-windows-msvc` and the Python passes `py_compile`. Run `machine`, `setup` and one `apps` repetition first, and fix what breaks. Write each fix in `NOTES.md`.

## What is here

| File | What |
|---|---|
| `holders/` | Rust probe: Restart Manager holders (pid, `strAppName`, `ApplicationType`, image name, and whether the spec's filter counts it), the brief's `CreateFileW` share check with its error code, every `~$`/`.~lock.` marker beside the file, and file facts: size, last-write `FILETIME`, NTFS file index (to see whether a save replaces the file), and the placeholder attribute bits. Every part is timed. Also `loop`, `cost` and `idle` |
| `run_fhold.py` | The stages, below |
| `wapps.py`, `winput.py` | Finding windows, bringing one forward, closing, force-quitting by name, known folders, SendInput |

## Build

```powershell
cd holders; $env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'; cargo build --release; cd ..
pip install psutil
```

## Run, in this order

Close Notepad, LibreOffice, Excel, Word and VS Code first. `apps` and `saves` refuse to start otherwise, because they force-quit by name. Notepad's saved tabs are moved aside during the run and put back after.

| Stage | Needs you? | Time | What it answers |
|---|---|---|---|
| `python run_fhold.py machine` | no | 10 s | apps installed, where Documents really is (OneDrive?), antivirus |
| `python run_fhold.py setup` | no | 30 s | test files in `Documents\fhold-test` (short and long names, `.xlsx`, `.csv`, `.docx`) |
| `python run_fhold.py apps` | leave alone | ~10 min | Q1, claims 1–5: open, clean close, reopen and forced quit, 3 repetitions per app and file. Excel and Word are skipped if not installed (they were not on 2026-11-02) |
| `python run_fhold.py saves` | leave alone | ~4 min | Q3, claim 6: 5 saves with a change + 3 without, per app; size, mtime and file index before and after |
| `python run_fhold.py granularity` | no | 5 s | NTFS: distinct last-write times over 2,000 writes |
| `python run_fhold.py noise` | **leave the machine idle** | 11 min | Q2: holders in Documents while idle, then 30 s at 20 ms after a write. Defender, Quick Heal, the indexer and OneDrive should show here if anything does |
| `python run_fhold.py cost` | no | 2 min | Q6: one lookup at the natural process count, ~300 and ~600 (it starts tiny idle processes and stops them) |
| `python run_fhold.py online` | **yes, optional, ~5 min** | | Q4 on OneDrive: it asks before uploading a 1 MB random test file, frees it up with `attrib +U -P`, then reads it online and with Airplane mode on (you switch it). The file is deleted at the end |

## Things to check while running

- LibreOffice's holder will be `soffice.bin`, not `soffice.exe`. Note its `ApplicationType`.
- On a LibreOffice `.xlsx` save, a "Keep current format" dialog appears. `saves` presses Enter, which keeps Excel format.
- Win11 Notepad keeps no handle open, by the brief's claim 5. Check `holders` and `markers` are empty for it.
- If `apps` sees `share_open_ok: false` for any app, that is claim 3 (Office share modes) for a non-Office app. Record it.

## Bringing results back

`out/*.jsonl` already has the home folder replaced by `~`. The raw loop files `out/noise-*.raw.jsonl` do **not**. Run a replace over them, or keep only the summary in `noise.jsonl`. Copy to `../windows/data/` and write `../windows/findings-windows.md` like the Linux one: the signal table, noise list, save table, online-only result, lookup cost, and Confirms or Contradicts for claims 1–6 and 9.
