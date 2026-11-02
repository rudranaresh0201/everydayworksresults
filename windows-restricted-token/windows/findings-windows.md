# Findings — windows-restricted-token, Windows round

**Who:** Rudra (run unattended by Claude Code, 2026-11-02)
**Code:** `code/` here. Launcher and probe in `code/kit/`, drivers beside it, `code/reproduce-findings.ps1` re-runs the core check of most findings.
**Status:** findings written

**What this round is.** The brief's own questions on one Windows laptop, plus the extra recipes needed to explain the answers. Permissions were changed on test folders only. Real profile folders were counted and read, never changed. Results from the real-file sample are counts, with no file names.

---

## Machines

| Label | OS and exact version | CPU | RAM | Disk | Notes |
|---|---|---|---|---|---|
| A-win | Windows 11 Home Single Language 25H2, build 26200.9711 | Intel Core Ultra 5 125H | 7.5 GB | SSD, NTFS | Main account, a filtered administrator, not elevated. Defender and Quick Heal were both on. On battery until about 12:45, then on mains. Claude Code ran the tests, so the launcher itself was inside an outer job |

**App versions:** Notepad 11.2607.14.0, LibreOffice 26.8.1.1, Chrome 156.0.8078.74. Details are in `data/machine.txt`.

---

## Short answer

**The spec's recipe does not work, and it fails in two separate ways.** Disabling `Users`, `Everyone` and `INTERACTIVE` stops every program from starting, in about 10 ms (F1, F2). If a warm-up gets the program started, those groups turn out to be the wrong ones: system files disappear, and the user's own files stay readable, including `.ssh` (F3).

**A recipe that confines correctly does exist.** Restricting SIDs, Low integrity, no logon SID and a corrected default DACL hid 100% of the sampled user files, blocked the daemon stand-in, and still let Python run and make verified TLS connections (F4, F7, F8, F9). The spec's grant design works on top of it: a made-up SID separates the driver from the application, the code folder runs, the writable folder cannot load code, and the protected exclusion holds (F13). This is the main positive result.

**But real applications did not run under it.** Under every token that confines files, Notepad, LibreOffice and Chrome all failed, including LibreOffice with a real grant over its profile, documents and temp folder (F14). The application profile is therefore unproven on this machine.

Other results that change the design:

1. **A warm-up is not confinement for an ordinary program.** Notepad never drops it, so under R3 it read and saved a Documents file with the user SID deny-only (F5).
2. **Low-integrity programs can kill other processes of the same user,** which the spec says they cannot signal. A DACL on the daemon or removing the logon SID stops it (F7).
3. **DPAPI and the credential store fail under every confining token,** and the spec says they are unaffected (F11). **WinHTTP fails too,** while raw sockets and Python's TLS work (F10).
4. **An inheritable grant over the real `%LOCALAPPDATA%` would take about 2 to 10 minutes** by straight scaling. That rules out per-run grants (F16).
5. **A hidden desktop needs a Low label before a Low token can start on it, and it is not a wall:** from there, every token that started opened the user's desktop and counted its windows (F17).

---

## The brief's questions

| Question | Answer | Where |
|---|---|---|
| Q1 Users, Everyone and INTERACTIVE off, user SID left: which user files can it read? | All of them: 1,812 of 1,812 sampled, including `.ssh`. No sampled file grants those groups, so turning them off takes nothing away. System files become unreadable instead | F3 |
| Q2 User SID deny-only too: what still works? Does Notepad start? | Nothing starts without a warm-up. With one, Notepad starts but runs with the warm-up's rights. After a warm-up is dropped: only 124 of 300 LocalLow files, through `Authenticated Users` | F1, F4, F5, F14 |
| Q3 At Low, can it write a Documents file? Read one? | Write: no, error 5, size unchanged from outside. Read: yes, unless the user SID is also unusable | F6 |
| Q4 Can it open another process of the same user? | Often yes. Low with the logon SID: `QUERY_LIMITED` and `TERMINATE`, and a kill worked. Medium without the user SID: also `VM_READ`, and the marker in memory was read. Without the logon SID: nothing | F7 |
| Q5 Can it read the certificate keys? | R1 to R4: no, error 5. Low alone and every restricting-SID recipe: yes. TLS through Python works under the best recipes | F9 |
| Q6 How long does an inheritable ACE take? | 100,000 files: about 15 s through the API or `icacls` on the top folder, about 60 s with `icacls /T`. Removing costs the same | F16 |
| Q7 Does the job kill all children? | Yes. 60 runs, 132 processes, 0 left alive. Breakaway refused. One hand-off escaped under the unrestricted control only | F15 |

### Plain answers to the spec's open questions (brief, point 3)

- **Is the user's own SID disabled too?** It has to be made unusable, or the user's files stay readable. Deny-only works, but only after a warm-up, and leaves `Authenticated Users`. Leaving the user out of a restricting SID list is cleaner: programs start without help, and it hid everything sampled.
- **How long do inheritable grants on `%APPDATA%` and `%LOCALAPPDATA%` take?** On this machine, roughly seconds for `%APPDATA%` (25,239 files) and 2 to 10 minutes for `%LOCALAPPDATA%` (853,761 files). Do it once or on narrower folders. It cannot be done per run.
- **Low or Medium for the application?** Low cannot write the user's normal files, which is the design's cost, and is what stops writes through `Authenticated Users`. Medium does not fix that problem under a restricting list, because the second check still fails on user files (`write Documents` is error 5 under X2M, X4DM and XA). A Low helper cannot read a Medium process's memory.
- **Can it open other processes of the same user?** Yes, unless the logon SID is removed, or the target sets its own DACL. See F7.
- **Can it read the certificate keys?** Not under the recipe in the spec. Yes under the restricting-SID recipes, because `Users` stays usable.

---

## Recipes used

R0 to R4 are from the brief. The rest were added to explain them. `Restrict` means restricting SIDs, the second access check. Full list in `code/wrtlib.py`.

| Recipe | Token | Integrity | Note |
|---|---|---|---|
| R0 | unchanged | Medium | Control |
| R1, R2 | Users, Everyone, INTERACTIVE deny-only | Medium, Low | Spec |
| R3, R4 | same plus the user SID | Medium, Low | Brief |
| L | unchanged | Low | Integrity alone |
| X2, X2M | Restrict Users, Everyone, logon SID, RESTRICTED | Low, Medium | |
| X3, X3M | INTERACTIVE, Authenticated Users, user SID deny-only | Low, Medium | |
| X4, X4M, X4U | Restrict Users, Everyone, RESTRICTED | Low, Medium, Low + UI limits | No logon SID |
| X4D, X4DM, X4DU | same with the default DACL fixed | Low, Medium, Low + UI limits | |
| XD, XD4 | X2 or X4D list plus a made-up driver SID | Low | **XD4 is the candidate driver recipe** |
| XA, XAL | X4D list plus a made-up application SID | Medium, Low | Candidate application recipes |

---

## Findings

### F1 — Contradicts: the spec's recipe stops every program from starting

**The spec says:** `SidsToDisable` strips `BUILTIN\Users`, `Everyone` and `INTERACTIVE` ("Windows V1 read confinement", `system-architecture.md` line 2351).

**What we measured:** R1, R2, R3 and R4 each kill `probe`, `cmd`, `whoami`, `reg` and `powershell` with exit `0xC0000022`, in about 10 ms. 5 of 5 for each. Adding a corrected default DACL to R1 and R4 changes nothing. Notepad, LibreOffice and Chrome die the same way.

**How:** `launch.exe --disable Users,Everyone,INTERACTIVE [--low] -- <program>`, `data/raw/startup.jsonl`.

**What should change:** remove this recipe from the spec. See F4 for the replacement.

### F2 — Spec silent: why, one group at a time

**What we measured,** disabling one group, 5 of 5 each:

| Disabled | `probe` | `cmd` | `whoami` | `powershell` |
|---|---|---|---|---|
| Everyone | `0xC0000022` | `0xC0000022` | `0xC0000022` | `0xC0000022` |
| Users | `0xC0000135` | starts | `0xC0000135` | `0xC0000135` |
| INTERACTIVE | starts | starts | starts | starts |
| Authenticated Users | starts | starts | starts | starts |
| user SID | starts | starts | exit 1 | `0xFFFF0000` |

**Why, from the DACLs in `data/raw/object-dacls.jsonl`:** the `\KnownDlls` object directory lets a normal user in only through `Everyone`. System32 files grant read to TrustedInstaller, SYSTEM, Administrators, Users, ALL APP PACKAGES and ALL RESTRICTED APP PACKAGES, so with `Users` off only programs that need nothing beyond the known DLLs survive.

**What should change:** the token must keep `Everyone` and `Users` able to grant, or the process must load under a warm-up.

### F3 — Contradicts: the groups hide system files and leave user files

**The spec says:** disabling the groups makes ordinary files "simply invisible". `gaps/architecture_gaps.md` line 60 doubts this.

**What we measured:** a seeded random sample of real files, counts only, up to 300 per folder. Not one sampled file grants `Users`, `Everyone` or `INTERACTIVE`. All but LocalLow name the user SID.

| Folder | Files seen | Sampled | R1, R2, L read | R3, R4 read | X2, X3, X4 family, XD, XD4, XA read |
|---|---|---|---|---|---|
| Documents | 8 | 8 | 8 | 0 | 0 |
| Desktop | 44,212 | 300 | 300 | 0 | 0 |
| Downloads | 404 | 300 | 300 | 0 | 0 |
| Pictures | 930 | 300 | 300 | 0 | 0 |
| AppData\Roaming | 28,649 | 300 | 300 | 0 | 0 |
| AppData\Local | 40,999 | 300 | 300 | 0 | 0 |
| AppData\LocalLow | 314 | 300 | 300 | **124** | 0 |
| .ssh | 4 | 4 | 4 | 0 | 0 |

Under R1 and R2, `win.ini`, Program Files and System32 fail with error 5, as do the HKLM keys. That is the reverse of the claim.

**How:** R1 to R4 ran with a warm-up and dropped it first, because they cannot start otherwise. 3 repetitions, all the same.

**What should change:** the spec's reasoning. Protection comes from the user SID being unusable, not from these groups.

### F4 — Spec silent: what works as the user-SID answer

**What we measured:** `Authenticated Users` stays enabled under R3 and R4. It is why LocalLow shows 124 of 300 (those files grant it). It also lets R3, at Medium, create folders in `C:\` and create files in `C:\wrt-kit` and `C:\wrt-test`, and 10 of the 18 top-level `C:\` folders grant it write. Low stops those writes (R4, error 5).

Restricting SIDs avoid both problems: the user SID and `Authenticated Users` are simply not on the list, so the second check fails. X2, X3 and the X4 family read 0 sampled files, and programs start without a warm-up.

**What should change:** build the token with restricting SIDs (`Users`, `Everyone`, `RESTRICTED`, plus a stable identity for grants) at Low. See F7 and F8 for why the logon SID stays out and the default DACL is corrected. We did not read Chromium's code in this round, so we make no claim about what the spec means by "the same way Chromium's own sandbox does".

### F5 — Contradicts (for ordinary programs): a warm-up is not confinement

**What we measured:** a warm-up makes R1 to R4 start. The first thread impersonates a token with fuller access until the program calls `RevertToSelf`. Our probe does. Ordinary programs do not.

| Recipe | Read, warm-up kept | Write, warm-up kept | Read, dropped | Write, dropped |
|---|---|---|---|---|
| R1 | ok | ok | ok | ok |
| R2 | ok | error 5 | ok | error 5 |
| R3 | ok | **ok** | error 5 | error 5 |
| R4 | ok | error 5 | error 5 | error 5 |

Under R3 with a warm-up, Notepad opened a Documents test file, saved it, and the saved text was seen from outside. Its token showed the user SID deny-only, which looks confined when inspected. Children get no warm-up, so programs that start helpers fail.

**What should change:** a warm-up is usable only for code that cooperates, such as the driver. It cannot be how a third-party application starts.

### F6 — Confirms: Low stops writes, not reads

**What we measured:** under L and R2 (after the warm-up), read of a Documents file passes. Write and create fail with error 5, and the size from outside is unchanged. Creating in `AppData\LocalLow` works for L and R2 only. 3 repetitions.

### F7 — Contradicts: confined processes can reach, and kill, other processes of the same user

**The spec says:** a driver "cannot see or signal other processes on the machine" (line 2138), and the exclusion needs that it "cannot open the daemon process for reading" (line 2136).

**What we measured** against a stand-in daemon with a default process DACL, and one that set its own DACL to the user and SYSTEM. Ordinary Notepad gave the same results as the default stand-in.

| Recipe | `QUERY_LIMITED` | `VM_READ` | Marker read from memory | `TERMINATE` | Stand-in killed, seen from outside | Tight stand-in killed |
|---|---|---|---|---|---|---|
| R1 | yes | yes | yes | yes | yes | yes |
| R2, L | yes | no | no | yes | **yes** | **yes** |
| R3, X2M, X3M | yes | yes | **yes** | yes | yes | no |
| R4, X2, X3, XD | yes | no | no | yes | **yes** | no |
| X4 family, XD4, XA, XAL | no | no | no | no | no | no |

Each kill row is 3 of 3. No Low recipe got `VM_WRITE`, `CREATE_THREAD` or `DUP_HANDLE`.

The route is the default process DACL, which grants the logon SID. Recipes that keep it can use it. `enumproc` also sees far fewer processes under stronger tokens: about 265 at Medium, 19 under L and R2, and 3 under X4D, XD4 and XAL.

**Peers inside one recipe can read each other** under every recipe except plain X4, and under X4D, XD4, XA and XAL they can also write to and create threads in each other, because the corrected default DACL grants every restricting SID.

**What should change:** remove the logon SID from the token and have the daemon set its own process DACL at start. Correct line 2138. The canary should test opening the daemon. Decide whether processes inside one run are allowed to reach each other.

### F8 — Spec silent: removing the logon SID needs a corrected default DACL

**What we measured:** X4 without the fix cannot open its own token. `whoami` exits 1, PowerShell produced no result in 60 s (5 of 5), and network name lookups fail (error 11001). With the default DACL set to the logon SID, SYSTEM, the user and every restricting SID (X4D), all of them work, including exit 0 from `whoami`.

### F9 — Spec silent, now answered: certificate keys and TLS

**The spec says:** whether the keys are readable "is a property of how that token is built" (line 2081).

**What we measured:**

| Check | R1 to R4 (warm-up dropped) | L, X2, X3, X4D, XD4, XA |
|---|---|---|
| `HKLM\...\SystemCertificates`, EnterpriseCertificates, Policies, Cryptography | error 5 | read |
| Read-only stores: LM ROOT 39, LM CA 6 | error 5 | read |
| CU ROOT 39 | error 5 | read (plain X4: error 5) |
| CU MY | error 5 | error 5 under every restricted token, passes under L |

TLS through Python (LibreOffice's bundled copy, verified connection and `200 OK` from `www.microsoft.com` and `github.com`):

| Recipe | Result |
|---|---|
| R0, L, X4D, XA | 15 of 15 plus 3 of 3 |
| XD4 | 3 of 3 |
| R1 to R4 | do not start |
| X2, X3 | **`ssl.create_default_context()` fails,** `SSLError 524324`, 15 of 15 plus 3 of 3 |

**Open item:** an earlier run with a faulty request got past context creation under X2 and X3, reporting 32 and 31 roots, before stalling on the reply. We do not know why that run differed. X4D and XD4, the recommended recipes, do not have this failure.

**A trap:** `CertOpenSystemStore` asks for write access and returns error 5 for readers. Use a read-only open.

**Also seen:** `www.example.com` fails certificate verification in Python under every recipe and outside any token, so this is not a token result.

### F10 — Spec silent: WinHTTP fails under every confining token

**What we measured:** All three WinHTTP checks (`http0`, `https0`, `https`) give 200 under R0 and L, error 5 at the send step under X2, X3, X4D, XD4 and XA, error 14 under plain X4, and 12004 under R1 to R4. On the same token, raw TCP and Python's TLS succeed, so the failure is in WinHTTP and not in TLS or the network. Doing the work under a warm-up first did not help after it was dropped. We did not find the cause.

**What should change:** anything in the driver that uses WinHTTP needs a broker or a different stack.

### F11 — Contradicts: DPAPI and the credential store are not unaffected

**The spec says:** Credential Manager and DPAPI are "keyed to the user SID rather than group membership" (line 2098), and the key is "readable by that application" (line 1798).

**What we measured:** `CryptProtectData` and `CredEnumerateW`:

| Recipe | DPAPI | Credential store |
|---|---|---|
| R0, L | works | works, count 2 |
| X2, X3, X4D, XD, XD4, XA, XAL | error 5 | error 5 |
| Plain X4 | error 14 | error 1702 |
| R1 to R4 (warm-up dropped) | error 127 | error 1702 |

We called `CredEnumerateW`, not `CredRead`. Kerberos was not tested because this machine has no domain.

**What should change:** the application-data table. Applications that use these will fail under the confining recipes, and the key's readability claim on line 1798 needs revisiting.

### F12 — Confirms: the broker works

**The spec says:** the daemon opens a file and duplicates the handle into the driver.

**What we measured:** a handle duplicated into the process allowed read and write under every recipe tested, including those where a direct open of the same file fails with error 5. The file grew from 13 to 25 bytes, seen from outside.

### F13 — Confirms, and settles an open point: the grant design works, and a made-up SID can be the principal

**The spec says:** D1 and D2 are read and execute, D6 and D7 are writable with a Low label, and "which SID the driver's ACEs name… is not settled" ("Windows V1 read confinement").

**What we measured,** 3 repetitions, all the same:

| Recipe | Folder | read | write | create | list | load DLL |
|---|---|---|---|---|---|---|
| XD4 | driver code | ok | 5 | 5 | ok | ok |
| XD4 | driver run (Low label, no execute) | ok | ok | ok | ok | **5** |
| XD4 | application region | 5 | 5 | 5 | 5 | 5 |
| XD4 | protected exclusion | 5 | 5 | 5 | 5 | 5 |
| XA, XAL | driver code, driver run | 5 | 5 | 5 | 5 | 5 |
| XA, XAL | application region | ok | ok | ok | ok | ok |
| XA, XAL | protected exclusion | 5 | 5 | 5 | 5 | 5 |
| X2, X4D (no grant) | all four | 5 | 5 | 5 | 5 | 5 |

Without a restricting list, L reaches everything: read everywhere, and write everywhere the Low label allows.

**A stable made-up SID that is not a real account works** as the principal in both the ACE and the restricting list. `icacls` refuses it (exit 1332, "No mapping between account names and security IDs"), but `SetNamedSecurityInfo` and .NET's ACL calls accept it.

**Also:** a program's own exe does not need a grant to start, because the parent's token opens it. XA started an exe from a folder not granted to it, and X2 and X4D from a user-only folder.

**What should change:** the spec can settle on two stable SIDs, one each for the driver and the application, created by the daemon, applied through the API. Note that `SetNamedSecurityInfo` is required, not `icacls`.

### F14 — Contradicts the application profile, on this machine: real applications did not run

**The spec says:** target applications run under a restricted token plus ACEs on their own data.

**What we measured.** Full tables are in `data/analysis.md`.

**Notepad:**

| Row | Result |
|---|---|
| R0 | Store Notepad, inside the job, read and saved |
| R1 to R4 | `0xC0000022` |
| L, XAL | No window in 10 s, still running at 6 s |
| X2, X2M, X3, X4D, X4DM, X4DU, XD, XD4, XA | Crash, `0xC0000409` |
| X4, X4M, X4U | Crash, `0xE0464645` |
| X3M | `CreateProcessAsUserW` error 5 |
| R1, R3 with warm-up | System32 Notepad, Medium, read and **saved** (F5) |
| R2, R4 with warm-up | System32 Notepad, Low, read, save did not reach the file |

Under R0, the System32 stub starts Store Notepad as a child inside the job. With a warm-up, the stub ran the classic program instead.

**LibreOffice** (convert a text file with no UI, 70 s limit; open a document with a window, 25 s):

| Row | Result |
|---|---|
| R0 | Converted in 6.8 s, 8,855 bytes. Document window in 1.7 s |
| R1 to R4, also with a warm-up | `0xC0000022` |
| L | Exit `0x4D` in 4 s, no output, a `#32770` dialog we did not capture |
| X2, X3, X4 family, X2M, X3M, XD, XA, XAL (ordinary folders) | Hang or exit 1, no output. A `SALFRAME` window, no document |
| XD4 (ordinary folders) | Exit 1 in 1.6 s, no window |
| XA, XAL with a real grant over profile and documents | **Hang 70 s, no output, no window.** Wrote 2 profile files in the granted folder |
| Same with TEMP also in the grant | Same result |

We did not find the cause of the hang. These runs had no grant on `%APPDATA%` or `%LOCALAPPDATA%` themselves, only a redirected profile, and they could not write the registry (`regwrite HKCU` is error 5 under every Low and restricting recipe). Either could matter.

**Chrome** (`--headless=new --dump-dom`, granted profile and TEMP where the row has a SID, one run each):

| Row | Result |
|---|---|
| R0 | Page fetched in 1.2 s |
| L | Exit `0x80000003` in 0.3 s |
| R2, R4 | `0xC0000022` |
| X2, X4D, XD4 | Exit `0xFFFF7001`, "crash server failed to launch" |
| XD4 with `--no-sandbox` | Exit 21, "Failed to create a ProcessSingleton" |

Chrome was not debugged further. These are first-failure results, not proof it cannot be made to run.

**What should change:** treat the application profile as unproven. The next test should give an application everything the spec lists, on a machine where changing `%APPDATA%` permissions is acceptable, using a throwaway Windows account.

### F15 — Confirms: the job holds

**The spec says:** `KILL_ON_JOB_CLOSE`, `BREAKAWAY_OK` unset (`replay-engine.md`, "Sandbox mechanism per OS").

**What we measured:** closing the handle and killing the launcher, under R0 to R4, L, X2, X4D, XD4 and XA, 3 runs per method: 60 runs, 132 processes, 0 left alive, checked from outside. R1 to R4 cannot start children (error 5), so those runs have one process. `CREATE_BREAKAWAY_FROM_JOB` is refused with error 5 under R0, X2 and X4D.

**One escape, under the control only:** starting `explorer.exe` on a folder from R0 gives a window hosted by `explorer.exe` that outlives the job. Under X2 and X4D the same request produced no window. This was one run each.

### F16 — Number: inheritable grant timing

**How:** test trees of 1-byte files, 500 per folder, SID `LOCAL SERVICE` (`icacls` refuses a made-up SID; see F13), 5 repetitions. A deep file was checked after every grant and removal, and all 90 were right.

| Files | Method | Grant, median s (min–max) | Remove, median s (min–max) |
|---|---|---|---|
| 10,000 | `SetNamedSecurityInfo` | 1.4 (1.3–1.8) | 1.3 (1.3–1.8) |
| 10,000 | `icacls` top folder | 1.4 (1.3–1.6) | 1.4 (1.3–1.5) |
| 10,000 | `icacls /T` | 6.0 (5.4–6.7) | 6.2 (5.5–7.2) |
| 30,000 | `SetNamedSecurityInfo` | 4.1 (4.0–5.0) | 4.1 (3.9–4.8) |
| 30,000 | `icacls` top folder | 4.1 (4.1–4.4) | 4.1 (4.0–4.9) |
| 30,000 | `icacls /T` | 17.3 (16.3–20.2) | 16.9 (16.3–17.4) |
| 100,000 | `SetNamedSecurityInfo` | 15.8 (12.3–18.2) | 14.6 (11.7–18.6) |
| 100,000 | `icacls` top folder | 14.3 (12.0–18.5) | 15.5 (11.8–21.0) |
| 100,000 | `icacls /T` | 59.2 (56.0–71.6) | 56.4 (46.5–72.2) |

The last repetitions of the 100,000-file tree ran on mains and were faster (about 12 s against 14–18 s). The scale is close to linear. A grant on the top folder alone does propagate, so `/T` is not needed.

**The real folders, counted read-only:**

| Folder | Files | Folders | Reparse points skipped | Protected DACLs in sample | Owner not the user in sample |
|---|---|---|---|---|---|
| `%LOCALAPPDATA%` | 853,761 | 136,903 | 6 | 1 of 4,000 | 4 of 4,000 |
| `%APPDATA%` | 25,239 | 4,209 | 1 | 5 of 4,000 | 14 of 4,000 |

**Scaled to `%LOCALAPPDATA%`:** about 2.0 to 2.6 minutes with the API or a top-folder grant, 8.4 to 9.7 with `/T`. This is a straight multiplication from a tree with 500 files per folder, where the real one has about 6. Antivirus activity could also differ, so treat it as a size, not a forecast. Walking the folder just to count it took 156 s.

**What should change:** a per-run grant on these folders is out. Grant once, or on narrow folders. Protected folders block inheritance, so a small number of folders will not receive the grant. What happens if the daemon dies part way through was not tested.

### F17 — Spec silent: the hidden desktop needs a Low label, and is not a wall

**What we measured:** `probe.exe` on a new desktop, 8 recipes, with and without DACL entries for the token's SIDs, with and without a Low label on the desktop. 3 repetitions of 32 combinations, with the driver checking the desktop was alive around every launch.

| Token | Unlabelled desktop | Desktop with a Low label |
|---|---|---|
| R0, X2M, X4DM, XA (Medium) | starts | starts |
| L, X2, X4D, XAL (Low) | **`0xC0000142`, dies at load** | starts |

DACL entries made no difference to either column.

From the hidden desktop, every token that started opened `Default` by name and counted its 15 visible windows.

**What should change:** `CreateDesktop` must set a Low mandatory label if a Low token runs there. Do not count the hidden desktop as confinement. We tested opening and enumerating only. We did not test a real application on a hidden desktop under a token, or capturing the user's desktop from there.

### F18 — Contradicts: confined programs still see the user's screen and clipboard

**What we measured on the user's desktop,** under every recipe without UI limits, including XD4 and XA: visible windows were listed (16), the screen was copied with real content (200–377 of 576 sample points were not black), and test text on the clipboard was read, even at Low. Post message to Notepad is blocked at Low by UIPI (error 5).

Job UI limits (X4U, X4DU) stop clipboard reading (error 5), window listing (0), and posting (error 1400). **The screen copy still works.**

**What should change:** line 2138 again. The UI limits should be part of the recipe, and the screen is not covered by the token, the job's limits or (F17) the hidden desktop as tested.

---

## Recommended recipe

**For the driver,** from this data (XD4 plus UI limits, whose combination was tested only as X4DU, without the driver SID):

```
CreateRestrictedToken with restricting SIDs: Users, Everyone, RESTRICTED, <driver SID>
Nothing deny-only, logon SID not in the list
Low integrity
TokenDefaultDacl: logon SID, SYSTEM, user, every restricting SID
Job: KILL_ON_JOB_CLOSE, no breakaway, UI limits
Daemon: its own process DACL set at start
Grants: SetNamedSecurityInfo, with a Low label on writable folders
Hidden desktop: Low label
```

It starts Python, runs TLS, hides 100% of sampled user files, cannot open or kill the daemon stand-in. It does not have DPAPI, the credential store or WinHTTP. It can still list windows and copy the screen.

**For applications:** no working recipe was found (F14).

---

## Numbers

| What | Result |
|---|---|
| Recipes in the matrix | 20, 3 repetitions each, all repetitions the same |
| Start-up tests | 28 variants × 5 programs × 5 |
| Time to die under the spec's recipe | about 10 ms |
| Real files sampled | 1,812 |
| Readable under the spec's recipe, warm-up dropped | 1,812 |
| Readable under X4D, XD4, XA | 0 |
| Job runs | 60, 132 processes, 0 alive |
| Grant on 100,000 files, API | 15.8 s median |
| Grant on 100,000 files, `icacls /T` | 59.2 s median |
| `%LOCALAPPDATA%` | 853,761 files, 136,903 folders |
| Scaled grant on it | about 2 to 10 minutes |

---

## Things that did not work

These were faults in our tests, caught during the run. The rows they produced are kept in `data/raw/invalid-rows/` and are not results.

- **Grants through `icacls` with a made-up SID failed silently in our driver.** The first LibreOffice "granted" rows had no grant, and the grants stage crashed. Fixed by using the API. This is also the source of the finding in F13.
- **The first TLS script stalled even on the control,** because the request lacked a User-Agent and the server held the reply or returned 403. The second had a syntax error. The third is the data above.
- **The first hidden-desktop runs used pywin32's `CreateDesktop`,** whose handle was intermittently invalid, which gave inconsistent results. Rewritten with direct API calls and a liveness check.
- **The first Notepad run used a warm-up by mistake,** and those rows were discarded.
- **R0 caught test bugs,** such as an empty DACL from `icacls /T` on locked files, and a key created by our own run. Fixed before the matrix.
- **Rust's `std::net` panics when `WSAStartup` fails** under R1 to R4, losing later checks. The probe now reports it.

---

## Surprises

- The spec's recipe fails before a single line of the program runs.
- A token can look fully confined under inspection (user SID deny-only) and still save to Documents, because of a thread's impersonation.
- Removing the user from the token did not stop `Authenticated Users` from writing to `C:\`.
- A made-up SID that no account has works fine for access checks, and only the tools reject it.

---

## How to re-run

```powershell
# Core check per finding, prints measured against now. About a minute.
cd code\kit; $env:RUSTUP_TOOLCHAIN='stable-x86_64-pc-windows-msvc'; cargo build --release
mkdir C:\wrt-kit; copy target\release\*.exe C:\wrt-kit
cd ..; powershell -ExecutionPolicy Bypass -File reproduce-findings.ps1
```

Full drivers and the order they ran in are in `code/README.md`.

---

## What was not tested

- A second machine. Everything is one laptop, with one account that is a filtered administrator. A standard user, a domain-joined machine or Windows Pro may differ.
- Kerberos (no domain), AppContainer (V2), and the lock screen.
- A real grant on `%APPDATA%` or `%LOCALAPPDATA%`, by the brief's rule. So applications never ran with their real data folders granted.
- A real application on a hidden desktop under a token, and capturing the user's desktop from a hidden one.
- Reach between different recipes, such as the application opening the driver. Peer tests were within one recipe.
- XD4 with UI limits as one combination.
- A daemon crash during a grant.
- The cause of the WinHTTP failure, the LibreOffice hang, and the Chrome failures. LibreOffice's `#32770` dialog text was not captured.
- Process Explorer. The brief suggests it, and we used the probe's own `inspect` check to read tokens instead.
