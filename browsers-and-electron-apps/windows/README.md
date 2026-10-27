# Windows results — browsers-and-electron-apps
- findings.md   Windows findings F1–F8 (Chrome 156, Edge 156, VS Code 1.143.1; Firefox not installed). Linux: ../linux/findings.md
- NOTES.md      setup: fresh profiles as "cold", the three readers, what was not tested
- data/         analysis.md (every table), cold.jsonl (24 cold starts), switch.jsonl (60 timed starts), persist.jsonl, wake.jsonl (the Chrome anomaly re-check), detail.json (tasks 5–6), screenshots/ (with and without the flag), machine file
- code/         runner, readers (dumper / MSAA / .NET UIA), detail and wake probes, analysis, test pages. The dumper is ../../how-the-screen-changes-after-a-click/windows/code/dumper
