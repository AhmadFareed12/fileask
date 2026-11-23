# Referee report

Run 2026-11-23 15:52 on the file server FS1 (FS1.contoso.test, a member of contoso.test; DC1 is its domain controller), from checkpoint 'ready'. 10 people x 403 files = 4030 checks before the revoke and 4030 after. Each check is a real SMB open, inside the VM, as that person with their own password.

**Result: the truth matches the manifest everywhere except the planned surprises, and each one is explained.**

## Who can read what

| Person | Meant to read | Can read (Windows) | After the revoke | Visible when browsing |
|---|---|---|---|---|
| Dana Levi | 116 | 116 | 116 | 111 |
| Omar Haddad | 125 | 125 | 125 | 125 |
| Noa Cohen | 168 | 169 | 169 | 164 |
| Sami Khoury | 111 | 112 | 74 | 107 |
| Rachel Adler | 333 | 333 | 328 | 328 |
| Yousef Nasser | 134 | 135 | 135 | 130 |
| Mike Turner | 130 | 131 | 131 | 121 |
| Lina Saleh | 73 | 74 | 74 | 69 |
| Avi Mizrahi | 261 | 262 | 262 | 257 |
| Hana Rosen | 111 | 112 | 112 | 107 |

## Traps

| Trap | What | Check | Fired |
|---|---|---|---|
| T1 | Explicit deny | Mike cannot read Confidential (outside the handover folder and the schedule) | yes |
| T2 | Explicit allow under an inherited deny | Mike can read the handover folder and the site schedule | yes |
| T3 | Inheritance broken | Only Noa reads Litigation-Hold | yes |
| T4 | Exec share permission stricter than its NTFS | Avi is refused Exec over SMB though NTFS would let him read it | yes |
| T5 | A grant to BUILTIN\Users | Everyone reads the expense forms | yes |
| T6 | Salary sheet left in Public | Everyone reads the salary sheet in Public | yes |
| T7 | Scripted revoke | After the revoke Sami reads no Sales file and Rachel no HR\Reports file; before it they did | yes |
| T8 | Write without read (extra) | Only Dana reads the submissions drop box | yes |
| T9 | Three levels of nested groups (extra) | Yousef reads all of Projects through three nested groups | yes |
| T10 | Primary group only (extra) | Lina reads Public through her primary group only | yes |

## Surprises: where Windows differs from what was meant

Each is planned, and the tool must follow Windows, not the intent.

- **T6, Salary sheet left in Public** (before): 7 file checks. Noa Cohen (1), Sami Khoury (1), Yousef Nasser (1), Mike Turner (1), Lina Saleh (1), Avi Mizrahi (1), Hana Rosen (1). Meant for HR, Finance and Exec; Windows lets everyone read it. The tool is graded against Windows, so it must show it to everyone: it cannot fix bad permissions, only never exceed them.
- **T7, Scripted revoke** (after): 43 file checks. Rachel Adler (5), Sami Khoury (38). After the revoke Sami reads no Sales file and Rachel reads no HR\Reports file. Everything else is unchanged. For the later test of how fast a revoke reaches the tool.
- **T6, Salary sheet left in Public** (after): 7 file checks. Noa Cohen (1), Sami Khoury (1), Yousef Nasser (1), Mike Turner (1), Lina Saleh (1), Avi Mizrahi (1), Hana Rosen (1). Meant for HR, Finance and Exec; Windows lets everyone read it. The tool is graded against Windows, so it must show it to everyone: it cannot fix bad permissions, only never exceed them.

## Share permission vs NTFS

15 checks where the share permission and NTFS disagree (referee\share-vs-ntfs.csv): T4: Avi Mizrahi on 15 files. Over SMB only Rachel Adler reads Exec. NTFS alone would also let Avi Mizrahi read it: recorded in share-vs-ntfs.csv.

## Browsing (access-based enumeration)

- Files listed to someone who cannot read them: 0.
- Files someone can read but cannot see when browsing: 50. Each sits inside a folder that person may not list, so browsing stops above it and they reach the file only by its path. The tool must still show them these files, because Windows lets them read them:
  - Dana Levi: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Noa Cohen: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Sami Khoury: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Rachel Adler: 5 files under HR: HR\Reports is open to Exec, but only HR may list the HR share.
  - Yousef Nasser: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Mike Turner: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Mike Turner: 5 files under Projects\Confidential: the handover folder and the site schedule are open to him (T2), but Confidential is denied to him (T1).
  - Lina Saleh: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Avi Mizrahi: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.
  - Hana Rosen: 5 files under Finance: the expense forms are open to everyone (T5), but only Finance and Exec may list the Finance share.

## The revoke (T7)

- 2026-11-23T15:52:29.4630579+02:00: removed sami.khoury from GG-Sales (on DC1)
- 2026-11-23T15:52:29.7296192+02:00: removed DL-HR-Reports-Read from C:\Shares\HR\Reports (on FS1)

