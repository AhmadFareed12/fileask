# From the lab to a working endpoint app: the build log

Kept as the work went. All times are local (UTC+2), from Monday 2026-11-23 into Tuesday the 24th.

- **Machine time:** waiting on Windows Setup, VM boots, copies, model warm-ups and test runs.
- **Working time:** reading, writing code and docs, debugging.
- **Who did the work:** one AI agent (Claude), on Ahmad's PC: no admin rights, Hyper-V Administrators only, while Ahmad used the same PC.

**Start: 22:56:52. A first answer on the employee's PC, end to end: 23:33 (37 min). Automatic Windows sign-in in Edge on CLIENT1: 23:52 (55 min). All tests passed: 00:05 (1 h 08 min). The one command and the final numbers: 00:21 (1 h 25 min).**

## Phase log

| Phase | Start | End | Wall clock | Machine time inside it | What |
|---|---|---|---|---|---|
| 0. Reading in | 22:56 | 23:01 | 5 min | 0 | README, DEPLOY, lab README, the playground, live.py, acl.py, search.py, answer.py, the lab module and build script, EFFORT.md. The host's state: RAM, GPU, the VMs, the playground on 8765. |
| 1. CLIENT1 | 23:01 | 23:18 | 17 min | 11 min: ISO hash 4, Windows Setup 4, activation and network 0.5, a failed join, join and setup 1.5 | The module: a 'CL' role, CLIENT1's credential files, Register-ClientAccount, Start-, Stop- and Restore-Client. New-Client.ps1 (about 5 min of writing). The Desktop Experience installed from the same install.wim (image 4, Datacenter Evaluation, InstallationType "Server"), activated (180 days), joined. Console rights checked: SeInteractiveLogonRight = Administrators, Users, Backup Operators; Users holds CONTOSO\Domain Users. |
| (parallel) The agent's code | 23:07 | 23:21 | 14 min, during phase 1's waits | 0.5 min (downloads) | The embeddable CPython 3.14.4 and the numpy, pillow and pypdfium2 wheels, pinned to the host venv's versions. winauth.py (SSPI with ctypes), fileagent.py, worker.py, app.html, Install-Agent.ps1, the test scripts. |
| 2. Python on FS1 | 23:18 | 23:22 | 4 min | 3 min: Restore-Lab, Start-Lab 101 s, Start-Client 46 s, Install-Agent 25 s | The first Install-Agent: bundles built (7 s), 61 MB copied over PowerShell Direct (13 s), the agent up as SYSTEM (4 s). Python runs on Server Core with numpy, pillow and pypdfium2. |
| 3. Windows sign-in | 23:22 | 23:31 | 9 min | 1 min | Two problems (4 and 5 below). Then Kerberos by `fs1` and `fs1.contoso.test`, and NTLM by IP (two legs on one connection), from CLIENT1 as Yousef, with no person picker. The inbound check: FS1 cannot reach a port on this PC. |
| 4. The GPU worker | 23:31 | 23:43 | 12 min | 5 min: warm-ups, smoke runs, a reranker benchmark | Pull worker with an HMAC proof; the first end-to-end answer at 23:33:30 (Yousef: E-301; Lina: not found). The GPU was crowded (problem 7). A test-harness bug (problem 8). |
| 5. Permissions | 23:43 | 23:46 | 3 min | 1 min | All 10 people: token SIDs equal to the snapshot's, file counts equal to the permission layer's; 13 of 13 previews right across the traps; the revoke shown. |
| 6. The page on CLIENT1, the screenshots | 23:46 | 23:58 | 12 min | 3 min | Lina signed in at the console through the virtual keyboard (problem 9). Edge asked for a password (problem 10), fixed with AuthServerAllowlist. Screenshots: Lina "not found", Yousef's blueprint, its preview, the Hebrew answer. |
| 7. The tests | 23:58 | 00:06 | 8 min | 5 min: two full runs (1.1 and 1.4 min), the comparison (2 min) | 22 questions, 5 people: all as expected. Nagle found and fixed (problem 11). The in-process comparison: 22 of 22 identical, word for word. |
| 8. Permanent, and the one command | 00:05 | 00:22 | 17 min | 11 min: CLIENT1's new checkpoint 1.2, the cold start 3.7, sign-ins 2, two runs 2, stop 0.1 | AuthServerAllowlist in New-Client.ps1 and CLIENT1's checkpoint taken again. endpoint.ps1: cold start in 223 s, `-SignIn`, `-Stop`. The Arabic screenshot (problem 12). The reranker's load order (problem 13); the final run: median 1.57 s. |
| 9. Write-up and checks | 00:09 | 00:28 | 19 min, interleaved with phase 8 | 4 min: the lab's referee run again | ENDPOINT.md, this log, DEPLOY.md, README. Test-Access.ps1 run again with the changed module: 9,160 checks, 60 planned surprises, 0 unexplained, truth files byte-identical (only the report's timestamps changed, not committed); CLIENT1 stayed off throughout. The final state checked: three VMs off at "ready", DC1's and FS1's checkpoints untouched (same IDs as at the start); no lab password or the worker secret in any committed file (scanned). |

## Totals

| | |
|---|---|
| Wall clock | 22:56:52 to 00:28: **1 h 31 min**. A working app (the first answer on CLIENT1) at 37 min; everything built, tested and measured at 1 h 25 min. |
| Machine time | **About 45 min**: Windows Setup and VM boots about 25, model warm-ups and test runs about 15, copies and the rest 5. Most of it overlapped with writing. |
| Working time (agent) | **About 1 h 15 min** of the 1 h 31 min. About 15 min was waiting with nothing else to do. |
| Problems hit | 13, below; every one solved or worked around |
| Code | **About 2,140 new lines**: the agent 480, Windows sign-in and impersonation 274, the worker 169, the page 213; lab/New-Client.ps1 321, lab/tools/Install-Agent.ps1 173, endpoint.ps1 101; the tests 390 (6 scripts) and 22 questions. lab/lib/FileLab.psm1 +135/−11. The engine (fileask/) and the two-VM lab's scripts are unchanged. |
| Commits | `315cbc9` (everything), then this log's end time |
| Runs | 4 full end-to-end runs of 22 questions, 1 comparison with the in-process engine, a permissions test of 10 people, the revoke, the lab's referee again |

**In an engineer's time.** EFFORT.md estimated the impersonation check at 5 to 8 engineer-days and the client at 6 to 10, for production.
- What exists now is the lab version of both: the Windows sign-in, the token-based early binding, the impersonated live check with the live share permission, the page with previews, the pull worker, the one-command lab.
- An experienced Windows and Python engineer would need **about 4 to 6 days** to build and debug this much by hand. The SSPI code, the CLIENT1 build and join, and the test harness take most of it.
- **The production gap is still there:** TLS, a Windows service with a virtual account, Kerberos only, installers, a load test and a security review, about 6 to 9 days.

## Problems hit, and how they were solved

1. **DC1's checkpoint predates CLIENT1** (seen while reading, before it bit). Every Restore-Lab erases CLIENT1's computer account, and DC1's "ready" must not be replaced. First design: a fixed machine password and an unsecured join. Replaced in problem 4.
2. **NetJoinDomain returned 87 (invalid parameter).** NetSetup.LOG said "Machine password and the user account are passed". PowerShell passes `$null` to a string parameter of a .NET method as `""`, so the API saw an (empty) account name. Fixed with `[NullString]::Value`. Cost: one failed run, about 2 minutes.
3. **The ISO's SHA-256 check takes 4 minutes** of every build (8 GB). Kept: it is the lab's own guarantee that the media is the expected one.
4. **No domain sign-in on CLIENT1 after Restore-Lab** (error 1789, "the trust relationship failed"), although `Test-ComputerSecureChannel` said True.
   - The unsecured join had changed the machine password during the join (NetSetup.LOG, event 5823). The account re-created on DC1 matched only CLIENT1's *previous* password: Netlogon falls back to it, Kerberos does not.
   - Fixed the way an admin fixes a PC restored from an old backup. `Start-Client` re-creates the account, runs `Test-ComputerSecureChannel -Repair` with the domain administrator's credential (3 s, no reboot), and proves a domain sign-in.
   - About 10 minutes.
5. **The agent crashed on the first sign-in** (0xC0000374, heap corruption in ntdll; the scheduled task ended with 255).
   - A ctypes mistake: `SecPkgContext_Names.sUserName` was declared as a wide-string pointer. ctypes turns that into a Python string on access, so `FreeContextBuffer` freed a temporary copy instead of SSPI's buffer.
   - Fixed with a raw pointer and `wstring_at`; the agent also restarts itself within 3 s if it ever exits.
   - About 6 minutes, found through FS1's Application log (WER).
6. **The inbound check failed, as expected.** FS1 could ping this PC but not open TCP 18080 on it: the lab adapter is on the Public firewall profile, and no admin rights to add a rule. So the GPU box pulls; nothing listens on it.
7. **The GPU was crowded.**
   - At 23:31 another Ollama client (qwen3:30b-a3b, 19 GB, not ours) held the GPU while the worker warmed up. Windows' compositor (dwm) grew from under 0.5 GB to 3.2 GB of the 8 GB card while Ahmad used the PC.
   - The first questions took 25 and 60 s: answers 16 s, the embedding up to 33 s.
   - A standalone benchmark confirmed it: 60 pairs took 21.7 s on cuda in fp16.
   - Solved in problem 13; the slow runs were thrown away.
8. **The test harness sent a list as the question** when a person had two questions: an extra comma wrapped the batch in another array. HTTP 500 from the agent, which was right to refuse it. One-character fix.
9. **The first console sign-in failed** ("The user name or password is incorrect"). The password, typed through Hyper-V's virtual keyboard right after Tab, lost its first characters before the box had focus. Fixed with pauses in `Send-ClientSignIn`.
10. **Edge asked for a password** instead of signing in.
    - Windows' own zone check put `http://fs1:8080` in the Internet zone (zone 3). CLIENT1's network is classified Public, and Network Location Awareness never saw the domain network, even after a restart.
    - Neither IE Enhanced Security Configuration off (for that user) nor a Site to Zone Assignment policy in the registry changed the zone.
    - Edge's own `AuthServerAllowlist` policy did: sign-in automatic, Kerberos.
    - About 6 minutes.
11. **Nagle's algorithm cost about 0.2 s per question.** Python's HTTP server writes headers and body separately, and the peer's delayed ACK holds the second write back: about 60 ms per GPU job and 40 ms on the page's request. `TCP_NODELAY` on the agent's and the worker's sockets brought the overhead outside the GPU box from 242 ms to 55-94 ms.
12. **Typing on CLIENT1 outran the windows.**
    - An Arabic question in a URL was longer than the Run box's 259 characters and was cut.
    - Later, keys sent after Alt+F4 landed on the desktop's Shut Down dialog and signed Hana out.
    - Fixed in the product, not the test: the example questions are now buttons a keyboard can reach (Tab, Enter), and Esc closes the preview.
13. **The reranker's memory landed in system RAM.** On the shared 8 GB card, when Gemma and bge-m3 were resident before the reranker loaded, every rerank took 1-4 s instead of 0.2-0.6 s (runs 1 and 2). The worker now asks Ollama to unload its two models, loads the reranker, then warms them up again. Run 4: reranker median 293 ms, total median 1.57 s.
