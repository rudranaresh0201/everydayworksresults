# Windows results — accessibility-tree-first-look (not committed, not pushed)
- findings-windows.md   the Windows findings (F1-F8, tables, caveats); Linux slots marked TO FILL FROM LINUX
- analysis-windows.md   full tables from analyze.py
- data-windows/         raw jsonl/json per app and config, machine file, console log, results zip
- Small dump for data/: data-windows/A-win-editor.json (46 nodes). Large: A-win-files.json (184) or A-win-sheet.json (198). All from habit-test.
- Code used: dumper/, run_windows.ps1, prepare_windows.ps1, analyze.py (as supplied; no changes).
- Setup deviations: MSVC toolchain (GNU lacked dlltool); sheet .ods replaced with the Linux copy (hash matched).
