# files-other-programs-hold — who has a file open, online-only files, and folder permissions

**Platforms:** macOS · Windows · Linux (X11 session)
**Language:** Rust for the holder lookups and the macOS permission test; Python is fine for driving applications and the analysis
**Time:** about 3 days in total (task times below)
**Kind:** Core
**Do this first:** nothing required; `macos-permissions-per-program` helps with task 5

---

## In one paragraph

Sometimes the product writes a user's file directly, with a code library and no application involved: a spreadsheet skill setting a cell in `expenses.xlsx`. If the user has that file open in their spreadsheet application at the time, the application's own copy will later be saved over the product's change, and the change is lost silently. So before writing, the product asks the operating system **which programs have the file open**, and it also looks for the **marker files** some editors leave beside an open document. The spec chose these signals by reasoning about how applications behave. You will check that reasoning against real applications. Two related assumptions get checked along the way: what happens when a sandboxed program reads a file whose contents are still in the cloud, and how macOS asks a background program for permission to open the Documents folder.

---

## Background: what you need to know first

### Who has a file open

Every operating system keeps a table of the files each process has open. Nothing announces "Excel is editing this", but you can ask "which processes currently hold this file?"

| OS | API | Notes |
|---|---|---|
| macOS | libproc: `proc_listallpids`, then `proc_pidinfo(pid, PROC_PIDLISTFDS, …)` and `proc_pidfdinfo(pid, fd, PROC_PIDFDVNODEPATHINFO, …)` | The same calls `lsof` uses. Same-user processes need no special rights |
| Windows | Restart Manager: `RmStartSession`, `RmRegisterResources`, `RmGetList` | Returns each holder's name (`strAppName`) and an `ApplicationType` such as `RmMainWindow`, `RmService` or `RmConsole` |
| Linux | `/proc/<pid>/fd/*` symbolic links | Compare each link's target with the file's resolved path |

Lots of programs open files briefly without being "the user editing them": search indexers, antivirus scanners, cloud-sync clients, backup tools. The spec filters these out. On macOS a holder counts only when `NSRunningApplication(processIdentifier:).activationPolicy` is `.regular`, meaning it has a Dock icon. On Windows it counts only when Restart Manager says `RmMainWindow` or `RmOtherWindow`. On Linux every holder counts.

### Share modes on Windows

When a Windows program opens a file it says what others may do with it meanwhile: read, write, delete. Office applications are believed to deny writing. A later attempt to open the file for writing then fails with `ERROR_SHARING_VIOLATION`. macOS and Linux have nothing like this.

### Marker files

Some editors mark an open document with a small file next to it:

| Editor | Marker for `report.docx` |
|---|---|
| Microsoft Office | `~$report.docx`, or for longer names `~$` replacing the first two characters (`~$port.docx`) |
| LibreOffice | `.~lock.report.docx#` |

### Online-only files

iCloud Drive, OneDrive, Dropbox and others can leave a file's *name* on the computer while its *contents* stay in the cloud. On macOS such a file is called **dataless** (`stat()` shows `SF_DATALESS` in `st_flags`). On Windows it is a **placeholder** (`GetFileAttributesW` shows `FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS` or `FILE_ATTRIBUTE_RECALL_ON_OPEN`). Reading it is supposed to make the operating system download it first.

### macOS folder permissions

macOS asks the user before a program may open the Desktop, Documents or Downloads folders, a network volume, a removable volume, or iCloud Drive. This is part of **TCC** (Transparency, Consent and Control). The answer is stored per program. The product's background program, the daemon, needs this permission in its own right.

---

## What the spec says

The claims below come from the skills rule for writing a user's file (`skills.md`), E7 in `replay-engine.md` ("E7 — Skill execution error"), and the macOS folder-permission step (`system-architecture.md`, "OS-level permissions"):

1. Spreadsheet, word-processor and presentation applications **hold an open document's file** while it is open, and appear as holders through the APIs above.
2. The applications that matter are `.regular` on macOS and `RmMainWindow`/`RmOtherWindow` on Windows. **Sync clients, indexers and antivirus are not.**
3. Office on Windows **denies write share** on an open document, `.csv` included.
4. Office writes `~$` owner files on Windows **and macOS**, in both name forms. LibreOffice writes its lock file on all three systems. Both are deleted on a clean close.
5. Plain text editors (TextEdit, Notepad, gedit) **hold nothing and leave no marker**, which makes them invisible.
6. A file's **size and modification time change** whenever an application saves it, so comparing them before and after an operation detects a save in between.
7. A process confined by a macOS Seatbelt sandbox **can trigger the download** of a dataless file by reading it.
8. On macOS, a background program's first access to `~/Documents` **makes macOS show a prompt**. The access is refused with `EPERM` (not `EACCES`) when permission is denied. Whether the access waits for the user's answer is not known.
9. One holder lookup costs **tens of milliseconds** (reasoned, unmeasured).

### Why we are not sure all of this is true

None of these claims has been measured. Applications change how they open files between versions. Office for Mac might not write owner files, or might not keep the file open. A sync client might show up as `.regular` while its window is open. A sandboxed read of a dataless file might fail instead of downloading. The spec's safety rule rests on claims 1–6, and its error messages rest on claims 7 and 8.

---

## The questions

- **Q1.** For each application below, with a document open: which signals fire? That is, does it appear as a holder (and with what `activationPolicy` or `ApplicationType`), does it deny write share on Windows, and does it write a marker (with which name)? Does each signal clear on a clean close, and what is left after a forced quit?
- **Q2.** Which non-application processes hold files in `~/Documents` while the computer is idle, and in the 30 seconds after a file there is written? Does the filter exclude every one of them? On Linux, how long does each one hold the file?
- **Q3.** Does an application save always change the file's size or modification time, on APFS, NTFS, ext4 and an SMB share? What is the timestamp granularity on each?
- **Q4.** Can a Seatbelt-confined process read a dataless file, and does reading it make the download happen? On Windows, does a read through a handle the daemon opened download a placeholder? What error comes back when the computer is offline?
- **Q5.** When a background program (a LaunchAgent inside an app bundle) first lists `~/Documents`: is a prompt shown, which name does it show, does the listing call wait for the answer or return at once, and which error code comes back on refusal?
- **Q6.** How long does one holder lookup take on each system, with 300 and with 600 processes running?

---

## Tasks

### Task 1 — Read (½ day)
Read the three spec sections named above. Write down each claim as a yes/no line in your findings file before you measure anything.

### Task 2 — A holder probe (½ day)
Write one small program per system that takes a path and prints:

- every process holding the file, with its name and process id, and on macOS its `activationPolicy`, on Windows its `ApplicationType`;
- on Windows, whether `CreateFileW(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING, 0, NULL)` fails, and with which error;
- every marker file found beside it.

Print the time each part took.

### Task 3 — Real applications (1 day)
For each application and system you have, open a test document, run your probe, close the document cleanly, run it again, then reopen it, force-quit, and run it again.

| Application | File |
|---|---|
| Microsoft Excel | `.xlsx` and `.csv` |
| Microsoft Word | `.docx` |
| LibreOffice Calc | `.xlsx` |
| Apple Numbers (macOS) | `.xlsx` |
| TextEdit / Notepad / gedit | `.csv` |
| VS Code | `.csv` |
| Excel with the file in OneDrive and AutoSave on (Windows, if available) | `.xlsx` |

Use a short file name (`a.xlsx`) and a long one (`quarterly_expense_report.xlsx`) to see both forms of the Office owner file.

### Task 4 — Noise, saves and online-only files (½ day)
1. **Noise (Q2).** With your probe running every second on a file in `~/Documents`, leave the computer idle for 10 minutes, then write the file from a script and watch for 30 seconds. Keep a sync client on that folder (Dropbox, OneDrive or iCloud) and leave search indexing on. List every holder you see and whether the filter would count it.
2. **Saves (Q3).** Save a document 5 times in each application from task 3, recording size and modification time before and after each save. Repeat on an SMB share if you have one.
3. **Online-only files (Q4).** Mark a file online-only (Finder: "Remove Download"; Windows: "Free up space"). Then, on macOS, read it from a process started under `sandbox-exec` with a profile that allows only that file's folder. On Windows, read it through a handle opened by a separate, unrestricted process. Record what happens. Then repeat with the network off.

### Task 5 — The macOS folder prompt (½ day)
Build a minimal app bundle containing a LaunchAgent helper, registered with `SMAppService` (macOS 13+). From the helper, list `~/Documents` for the first time, and record:

- whether a prompt appears;
- which name it shows;
- how long the listing call takes;
- the return value and `errno`.

Do it once allowing, and once (after `tccutil reset SystemPolicyDocumentsFolder <bundle id>`) refusing. Then, from the helper, open a document with `NSWorkspace` and separately launch a command-line tool with `posix_spawn`, each reading a file in `~/Documents`, and note which program the prompt names.

---

## What to record

In `findings.md`:

- **The signal table:** application × system → holder (and its policy or type), write-share denial, marker (and its name form), state after a clean close and after a forced quit.
- **The noise list**, and for each entry whether the filter counts it.
- **The save table:** whether size or time changed on every save, and the granularity on each filesystem.
- **Online-only results:** sandboxed read on macOS, daemon-handle read on Windows, offline errors.
- **The prompt results:** shown or not, the name shown, whether the call waited, the error codes, and which program each launched child was charged to.
- **A Number finding** for the holder lookup's cost.
- A **Confirms** or **Contradicts** finding for each of the nine claims above.

## When you are done

- [ ] Probe built on all three systems.
- [ ] Every application in task 3 tested with a short and a long file name.
- [ ] Noise, saves and online-only files measured.
- [ ] macOS prompt behaviour recorded for allow and refuse.
- [ ] Nine claims each marked confirmed or contradicted.

## Traps and tips

- **Restart Manager needs the full path** and returns nothing for a file nobody holds. That is not an error.
- **Office owner files are hidden** on Windows and macOS. List the folder with hidden files shown.
- **Test with the test user account** from `GETTING-STARTED.md`, especially for the TCC task. `tccutil reset` only touches the bundle id you give it.
- **A forced quit is the interesting case** for markers. A stale marker is what produces a false "file is open".
