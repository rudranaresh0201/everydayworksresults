# Notes — clicking-without-the-mouse, Windows

Finished 2026-11-02. Read `findings-windows.md` first.

## Open items worth another look

- **UI Automation on the automation Desktop, while locked and with the display off.** The spec runs most Windows work there. F1 and F6 were measured on the user's desktop.
- **`OpenInputDesktop` during a UAC prompt, and `SendInput` on a locked screen (F2).**
- **A real React form (F16).**
- **Chrome opened with the display off, not locked (F11).** One clean run; the check was stopped early. Worth two more.
- **Why the trees empty (F1, F3, F4, F6).** The cause was not traced.
- **The unrequested lock at 16:09:20 to 16:10:54.** No script asked for it. Rows it touched were set aside. Its cause is unknown.

## Not done, on purpose

- The experiment's status row and the brief in the team repo were not edited.
- Nothing has been committed to the team repo. To make the PR, branch from main, copy `findings-windows.md` into `experiments/clicking-without-the-mouse/`, and merge it with the Linux round first, as with the other experiments.
