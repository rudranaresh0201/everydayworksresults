# Windows kits — four experiments (written 2026-11-21)

For the Windows run of: `watching-the-mouse-and-keyboard`, `files-other-programs-hold`, `files-and-clipboard-side-effects` and `menus-and-shortcuts-without-hover`. Each has a `windows-kit/` folder with a README that gives the build, stages, timings and what to bring back.

**None of this has run on Windows yet.** The three Rust tools pass `cargo check --target x86_64-pc-windows-msvc`. The Python passes `py_compile`. Expect to fix small things: element names, dialog keys and focus. Run each kit's first stage alone before the full run, and write each fix in that kit's `NOTES.md`.

## Setup once
```powershell
git pull
pip install psutil comtypes
$env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'
cargo build --release --manifest-path watching-the-mouse-and-keyboard/windows-kit/hook/Cargo.toml
cargo build --release --manifest-path files-other-programs-hold/windows-kit/holders/Cargo.toml
cargo build --release --manifest-path files-and-clipboard-side-effects/windows-kit/fswatch/Cargo.toml
```

## Suggested order (about 2 hours; most of it can be left alone)

1. **watching-the-mouse-and-keyboard**: about 15 min. Only `elevated` needs you, for the UAC prompt and about 3 minutes of typing and clicking.
2. **menus-and-shortcuts-without-hover**: about 20 min, unattended once the names are fixed.
3. **files-and-clipboard-side-effects**: about 40 min, unattended. `history` needs one look at Win+V.
4. **files-other-programs-hold**: about 30 min, unattended. `online` (OneDrive) is optional and needs you to switch Airplane mode.

Everything unattended still takes the screen and keyboard: injected keys and clicks go to the real desktop, since Windows has no private display. Don't touch the machine during those stages. Close Notepad, LibreOffice and VS Code before kits 2–4.

## Never
- Push raw output before checking it for the user name, hostname and printer name.
- Edit the team repo from Windows. The findings go in `<exp>/windows/` here, and the team PR is made later, from Linux.
