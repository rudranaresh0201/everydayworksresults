# PR 4 follow-up: a window over 10,000 nodes, and a big spreadsheet

The review comment on PR 4 (accessibility-tree-first-look):

> A window over 10,000 nodes → This is not measured. We should do this.
> Also, what size of excel did we use? Did we use an excel with 50+ columns and 1 lac+ rows?

**What was used before:** a LibreOffice Calc sheet of 1,000 rows × 10 columns (`.ods`). Excel was not installed. No window passed 10,000 nodes.

**What was run now** (Windows, 2026-10-27, A-win: the same laptop, plugged in, 1920×1080 at 150%):

| Window | What it is |
|---|---|
| Chrome 156, `bigtable.html` | A 2,500-row table with a button per row: **15,043 UIA nodes**. The same page has 22,684 nodes through AT-SPI on Linux. |
| Chrome 156, `midtable.html` | 400 rows: 2,443 nodes, for scale. |
| LibreOffice Calc 26.8.1, `sheet-100000x52.xlsx` | **100,001 rows × 52 columns = 5.2 M cells**, an Excel file. Built by `make_bigsheet.py` (deterministic; SHA-256 `df371a1d…45415`, 21.7 MB). Excel itself is still not installed, so LibreOffice opened it. |

Each window was read 1 + 10 times in each of the three ways of the original experiment:
- one property per call;
- one cache request per node;
- one cache request for the whole tree.

The dumper's own 10,000-cell guard was switched off (`--grid-limit 100000000`), so the walk returned everything the API gave. The full tables are in `windows/analysis-pr4.md`.

## Answer, in short

- **Can UIA read a window of more than 10,000 nodes? Yes, completely, but slowly.**
  - 15,043 nodes, 0 failed calls, all three ways.
  - One property per call: **18.8 s** per snapshot (1.25 ms per node).
  - One cache request per node: 3.4 s.
  - One cache request for the whole tree: **0.89 s**.
  - The spec's row for 5,000–15,000 nodes is 100–300 ms. Even the fastest read is 3× over it, and the unbatched one 60×.
  - JSON 3.9 MB, gzip 212 KB (5.3%).
  - Single cells are cheap: `GridPattern.GetItem` read 160 visible cells in 52 ms, and the last row (2,500, off-screen) in 3 ms.
- **The hard cap (spec point 5) would cut off every button in the table.**
  - All 2,502 row buttons sit at depth 11, as does Chrome's own "Bookmark this tab" button at depth 9.
  - On Windows, a web page's content starts at depth 8 or 9, below Chrome's frame, pane and document.
- **The spec's pruning (point 6) removes 99% of this window, including 2,483 buttons.**
  - The rows scrolled out of view are "off-screen subtrees".
  - They are real buttons that are reached by scrolling.
- **Batching (point 7) saves 82% (per node) to 95% (whole tree)** on both big windows. That is at or above the spec's 60–80%.
- **Can UIA see the cells of a 100,000 × 52 sheet? No, and the size changes nothing.**
  - LibreOffice's window has **198 nodes**, the same as with the 1,000 × 10 sheet. Reads take 443 ms unbatched, 64 ms per-node cached, 23 ms whole-tree cached.
  - The sheet's `Table` ("Sheet Data") reports **0 children**. No element offers the Grid pattern.
  - The raw view is the same 198 nodes.
  - MSAA (LibreOffice's native Windows bridge) gives 1,075 objects, mostly toolbars and menus. Its largest list is the font box (189).
  - UIA's focused element stays the window itself, even after keyboard jumps inside the sheet.
  - Setting the system screen-reader flag before LibreOffice started changed none of this.
  - The picture confirms the sheet was loaded (`windows/PR4-win-sheet100k-sr.png`).
  - So for LibreOffice on Windows, "Excel or a complex web page can have 10,000–20,000 nodes" is the wrong worry. **A spreadsheet's cells are not in the tree at all.**
  - **Excel itself is still not measured** (not installed). Excel is known to expose its cells through UIA's Grid/Table patterns, so it may behave quite differently, and it is the next thing to measure if a licence is available.

## Not measured

- **Excel** (not installed).
- **Linux:** `linux-kit/run_linux_pr4.sh` runs the same two windows through AT-SPI. It was written on Windows and has not been run; the Linux boot is needed.
- **macOS.**

## Files

- `windows/`:
  - `analysis-pr4.md`: every table.
  - Per-snapshot timing `*.jsonl` for every run, and the trees of the sheet and the mid table.
  - The 15,043-node tree, gzipped.
  - Grid-probe results, the sheet probe (`*-probe.json`) and the sheet pictures.
  - The machine file and the console log.
- `code/`: `run_pr4.py` (the runs; dumper build `403faf14a9dd5255`, whose walker is the accessibility-tree-first-look one plus `--grid-limit`), `sheet_probe.py` (raw view, MSAA, focus), `analyze_pr4.py` (+ `a11y_analyze.py`, the experiment's own analysis), `make_bigsheet.py`.
  - The dumper changes are in `how-the-screen-changes-after-a-click/windows/code/dumper`: `--grid-limit` and `gridprobe`.
- `linux-kit/run_linux_pr4.sh`: the Linux half. Copy it, and `code/make_bigsheet.py`, `code/analyze_pr4.py`, `code/a11y_analyze.py`, into `how-the-screen-changes-after-a-click/linux/code/`, then follow the comments at its top.
