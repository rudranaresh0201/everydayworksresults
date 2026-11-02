# windows-restricted-token — Windows

**Finished 2026-11-02.** One laptop, run unattended by Claude Code. Start with [`findings-windows.md`](findings-windows.md).

**The result in one line:** the spec's token recipe stops every program from starting. A different recipe confines files and works for Python and TLS, but Notepad, LibreOffice and Chrome did not run under it.

| Path | What |
|---|---|
| `findings-windows.md` | The answers, findings F1 to F18, and what was not tested |
| `data/analysis.md` | Result tables, generated from the raw data |
| `data/machine.txt` | Machine and app versions |
| `data/raw/` | Every result, redacted. `invalid-rows/` holds rows from faulty test runs, kept for the record |
| `code/` | Launcher, probe and drivers. `code/reproduce-findings.ps1` re-runs the core check of most findings |
| `NOTES.md` | Open items and how to make the team PR |
