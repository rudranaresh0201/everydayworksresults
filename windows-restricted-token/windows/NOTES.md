# Notes — windows-restricted-token, Windows

Finished 2026-11-02. Read `findings-windows.md` first.

## Open items worth another look

- **Applications under the confining recipes (F14).** No app ran. The next useful test is a throwaway Windows account, where granting real `%APPDATA%` and `%LOCALAPPDATA%` is allowed.
- **WinHTTP error 5 at send (F10).** Cause not found.
- **X2 and X3 Python SSL context error (F9).** Stable in 18 of 18 runs, but an earlier run with a different script got past that step. Unexplained.
- **Reach between recipes,** such as the application opening the driver. Not tested.

## Not done, on purpose

- The experiment's status row and the brief in the team repo were not edited.
- Nothing has been committed to the team repo. The branch `findings/windows-restricted-token` exists locally, from main at 5c09008, with no commits. To make the PR, copy `findings-windows.md` to `experiments/windows-restricted-token/` and `data/` to `experiments/windows-restricted-token/data/windows/`.

## Test artefacts

All removed from the machine after publishing: `C:\wrt-test`, `C:\wrt-kit`, `Documents\wrt-test`, `C:\Users\Public\wrt-test`, `%APPDATA%\wrt-test`, `HKCU\Software\wrt-test-*`. Notepad's session folders were restored after each stage.
