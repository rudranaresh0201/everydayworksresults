# clicking-without-the-mouse — Windows

**Finished 2026-11-02.** One laptop, run unattended by Claude Code. Linux and macOS are not measured. Start with [`findings-windows.md`](findings-windows.md).

**The result in one line:** screen lock is not a non-issue on Windows. Calculator and Settings cannot be driven while locked, minimised, on another desktop or with the display off, and the spec's lock check does not see a lock. UI Automation's default focus setting causes visible side effects; turning it off removes them.

| Path | What |
|---|---|
| `findings-windows.md` | The answers, findings F1 to F17, and what was not tested |
| `data/analysis.md` | Result tables, generated from the raw data |
| `data/machine.txt` | Machine and app versions |
| `data/raw/` | Every result, redacted. `invalid-rows/` holds rows from faulty test runs, kept for the record |
| `code/` | The press and set-value tool and the drivers. `code/README.md` maps each finding to its command |
| `NOTES.md` | Open items and how to make the team PR |
