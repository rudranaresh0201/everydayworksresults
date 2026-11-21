# files-and-clipboard-side-effects — Windows kit

The Windows round of the brief: Tasks 2–5 and Q1–Q6. The Linux round is in `../linux/` (F1–F7). The record format is the same, so `analyze.py` here is the Linux analysis with Windows rename events and clipboard owners added.

**Status: not yet run on Windows.** Written on Linux on 2026-11-21. `fswatch` passes `cargo check --target x86_64-pc-windows-msvc` and the Python passes `py_compile`. The keyboard steps, such as dialog shortcuts and `Alt+N` for the file name field, are the likely places to need fixing. Run one stage, look at `out/`, and fix before running all. Write each fix in `NOTES.md`.

## What is here

| File | What |
|---|---|
| `fswatch/` | Rust: `fswatch files DIR...` uses the `notify` crate, which on Windows is `ReadDirectoryChangesW`. `fswatch clip` uses `AddClipboardFormatListener`. For each change it logs the sequence number, the `GetClipboardOwner` window's pid and image, and the format names only, never the content. It also flags whether the three history-suppression formats are present. The clock is raw QPC |
| `run_fcs.py` | The actions, below |
| `analyze.py` | Delay tables, raw sequences, the spec's noise and rename rules, owner-pid correctness → `summary.json` |
| `clipmark.py`, `history.ps1` | Q6: text with and without the spec's markers, then which tokens are in Win+V history (WinRT `GetHistoryItemsAsync`; only the test tokens are searched for) |
| `serve.py` | Local server on 127.0.0.1:8765 (the download page and the PDF) |
| `uia.py`, `wapps.py`, `winput.py` | UI Automation (LibreOffice's Export menu, the print dialog), windows, SendInput |

## Build

```powershell
cd fswatch; $env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'; cargo build --release; cd ..
pip install psutil comtypes
```

## Run, in this order

Close Notepad and LibreOffice first. Each run is 10 repetitions after 1 warm-up. Leave the machine alone during every stage except `history`.

| Stage | Time | Actions |
|---|---|---|
| `python run_fcs.py machine` | 5 s | folders watched, clipboard history on or off, versions |
| `python run_fcs.py notepad` | ~4 min | Save As new, Ctrl+S existing, copy text |
| `python run_fcs.py lo` | ~6 min | Calc Save As `.xlsx` (Keep format → Enter), File › Export As › Export as PDF (through UIA), copy a cell |
| `python run_fcs.py browser chrome`, then `browser edge` | ~3 min each | download a PDF, copy text (private profiles in this folder). Firefox is not installed |
| `python run_fcs.py terminal` | 1 min | `echo … \| clip` from cmd |
| `python run_fcs.py print` | ~2 min | Notepad → Microsoft Print to PDF. **It refuses to press Print unless that printer is the one selected**, so nothing reaches the real HP printer |
| `python run_fcs.py screenshot` | ~2 min | Win+Shift+S, a drag over a full-screen grey window. The PNGs this stage made are deleted afterwards. They also land in the clipboard and in Win+V history if that is on |
| `python run_fcs.py idle` | 10 min | the watchers alone (Q3) |
| `python run_fcs.py history` | 1 min, **you look at Win+V once** | Q6. Clipboard history must be on (Settings › System › Clipboard). If it is off, the stage says so and stops; it does not change the setting |
| `python analyze.py out` | | writes `out/summary.json` |

## Privacy

File names in the four user folders are kept only if they are this script's test files or known temp and lock patterns. Every other name and folder is replaced by `h:` and a short hash. The home folder is `~`. Clipboard content is never read. Even so, don't copy anything private while `clip` runs.

## Bringing results back

Copy `out/` to `../windows/data/`. Search it for your user name, hostname and printer name before pushing. Write `../windows/findings-windows.md` like the Linux one: the delay table, event sequences raw and after the rules, idle noise, clipboard delay and owner pid, history suppression, and a Number finding for the attribution window.
