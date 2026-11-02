# Code — windows-restricted-token

- `kit/`: Rust crate. `launch.exe` builds a token and starts a program in a job. `probe.exe` runs checks and prints one JSON line each.
- `reproduce-findings.ps1`: the core check of most findings, printed as measured against now. Start here.
- The Python files drive the full run. They need Python 3.11 with `psutil`, `pywin32` and `comtypes`.

## Build

```powershell
cd kit
$env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'
cargo build --release
mkdir C:\wrt-kit
copy target\release\*.exe C:\wrt-kit
```

`C:\wrt-kit` is used because every recipe can read it through `Authenticated Users`.

## launch.exe

```
launch.exe [--disable A,B] [--restrict A,B] [--low] [--dacl-fix] [--uilimit] [--desktop NAME]
           [--no-job] [--warmup plain|rsa] [--wait MS] [--close-after MS] [--cwd DIR] -- cmd...
```

SID names: `Users`, `Everyone`, `INTERACTIVE`, `AuthUsers`, `USER`, `LOGON`, `RESTRICTED`, `ALLGROUPS`, or a literal `S-1-...`.

## Full run, in the order used

Results go to `out/`. These create test files in `C:\wrt-test`, `Documents\wrt-test`, `C:\Users\Public\wrt-test`, `%APPDATA%\wrt-test` and `HKCU\Software\wrt-test-*`. Notepad's session folders are renamed during Notepad stages and restored afterwards, so close Notepad first.

```
python run_matrix.py machine
python run_matrix.py setup
python run_matrix.py startup
python run_matrix.py matrix
python analyze_matrix.py > out/analysis.txt
python run_apps.py notepad
python run_apps.py libreoffice
python run_apps.py job
python run_apps.py grants
python run_apps.py tls
python run_apps.py chrome
python run_followup.py logrant
python run_followup.py npwarm
python run_lotemp.py
python run_warmcheck.py
python run_tls_repeat.py
python run_desktop.py
python run_timing.py count
python run_timing.py tree
python make_data.py <destination>
```

`run_timing.py count` only reads real folders. `run_timing.py tree` builds and changes test trees in `C:\wrt-test` and must run with nothing else active.

Paths in `wrtlib.py` assume a normal install of Notepad, LibreOffice and Chrome.

One-off patch scripts used while the drivers were being written are not included.
