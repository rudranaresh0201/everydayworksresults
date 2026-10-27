# Windows results — how-the-screen-changes-after-a-click
- findings.md   Windows findings F1–F6 (Notepad, Calculator, File Explorer, Settings). Linux: ../linux/findings.md
- NOTES.md      the dumper's Windows modes (events / poll / diffbench), the clock, the logger crash and its fix, privacy hashing
- data/         analysis.md (every table), reps/<action>-<rep>/ (events.jsonl, poll.jsonl.gz, meta.json), ambient/, diffbench.jsonl, machine file
                (names in the editor, files and settings runs are salted hashes; calculator runs are readable)
- code/         the Windows dumper (src/observe_win.rs, src/diffcore.rs; also used by browsers-and-electron-apps and the PR 4 follow-up),
                run_windows.py, analyze.py (Linux's), redact.py, event_probe.py, test pages
