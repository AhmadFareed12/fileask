# Ask Contoso on an employee's PC: the endpoint app, end to end

The shape [DEPLOY.md](DEPLOY.md) recommends, built and measured in the lab on 2026-11-23 and 24: an employee's PC, the file server and a GPU box. Nothing is installed on the PC. The person is whoever is signed in to Windows. Windows decides every permission.

![Yousef asks for the speaker blueprint on CLIENT1 and gets E-301, with its \\FS1 path](img/client1-yousef-blueprint.png)

## How it works

```
  CLIENT1, the employee's PC          FS1, the file server                       The GPU box (this PC)
  (Windows Server 2025 desktop,       (Server Core; the file agent runs          (RTX 4060 Ti, Ollama,
   in the domain; nothing installed)   as SYSTEM, port 8080)                      sentence-transformers)

  "Ask Contoso" on the desktop =      1 sign-in: HTTP Negotiate, Kerberos        worker.py connects OUT to
  Edge --app=http://fs1:8080/ ------>    (NTLM as the fallback), SSPI      <-----  the agent, long-polls
         Windows sign-in, automatic   2 permissions: the SIDs in the person's     for jobs, posts results:
                                         token vs the ACL snapshot          ----->  - the question's vector
  answer, citations (\\FS1\...),      3 search over those files only                (bge-m3)
  previews  <------------------------ 4 live check: share permission (read         - the reranker
                                         live) + open each file AS the person        (bge-reranker-v2-m3)
                                      5 the answer, from the passages left  <----- - the answer (Gemma 4
                                                                                     E4B, answer step v2)
                         DC1: Kerberos tickets for HTTP/fs1, nothing else
```

What happens to one question:

1. **Sign-in.** Edge (or any Windows program) answers the agent's `401 Negotiate` with the signed-in person's Kerberos ticket for `HTTP/fs1`. The KDC maps that to FS1's computer account (the HOST alias), and the agent, running as SYSTEM, accepts it with SSPI (`AcceptSecurityContext`, ctypes only, [agent/winauth.py](../agent/winauth.py)). By IP address, Negotiate falls back to NTLM, two legs on one kept-alive connection. The sign-in lasts as long as the connection.
2. **Permission filter (early binding).** `QuerySecurityContextToken` gives the person's token as Windows built it on FS1. Its user and group SIDs are evaluated with `fileask.acl` against the ACL snapshot, computed fresh for every question.
3. **Search** over those files only: keywords and meaning, then the reranker (`fileask.search`, unchanged). The question's embedding and the reranker run on the GPU box, as jobs.
4. **Live check (late binding).** For each result: the share's own permission, read live from the Server service's registry key and evaluated with the same SIDs (a local open skips the share permission), then the file opened by its local path while the agent impersonates the person. Anything Windows refuses is dropped before the model sees a word of it. No passwords: this replaces the lab's password-based check (`fileask/live.py`).
5. **The answer** is written on the GPU box from the passages that survived (`fileask.answer`, style v2, Gemma 4 E4B).
6. **Previews** of a cited page or photo are read from the file *while impersonating the person* and rendered on FS1, so Windows decides who may see them.

**Why the GPU box pulls.** It needs no open port. In the lab this was not a choice: FS1 could ping this PC but not reach a TCP port on it. The lab adapter is on the Public firewall profile, and without admin rights no rule can be added. So the worker connects out to the agent, long-polls for jobs (`/worker/next`) and posts results (`/worker/result`). The same design keeps a GPU box in production off the inbound path entirely.

**The worker's proof.** Every worker request carries an HMAC-SHA256 of its method, path, time and body under a 32-byte random secret.
- On this PC, the secret exists only in a DPAPI file, `C:\Lab\vm\fileask-agent\worker-key.xml`.
- On FS1, it is in `C:\fileask\secret\worker.key`, which only SYSTEM and Administrators may read.
- All of `C:\fileask` is SYSTEM and Administrators only, because the index is as sensitive as the shares.

**Plain HTTP, in the lab only.** Passages travel to the GPU box and answers to the PC. Production needs TLS on both legs.

**The index was copied from the host** (`G:\Lab\cache\fileask\index-bge-m3`, with the ACL snapshot), not built on FS1. In production the agent would build it on the file server, with the GPU box's help for the vectors and the picture readers.

**What is where**
- `agent\fileagent.py`, `agent\winauth.py`, `agent\app.html`: the agent, the Windows sign-in and impersonation code, and the page.
- `agent\worker.py`: the GPU worker.
- `lab\tools\Install-Agent.ps1`: puts the embeddable CPython 3.14.4 (python.org), the numpy, pillow and pypdfium2 wheels, the agent, the index and the snapshot on FS1 over PowerShell Direct, opens port 8080, and starts a SYSTEM scheduled task.
- `lab\New-Client.ps1`: builds CLIENT1.
- `endpoint.ps1`: the one command.

## How to run it

Once: the lab (`lab\New-FileLab.ps1`), then CLIENT1 (`lab\New-Client.ps1`, about 15 minutes, 11 of them machine time).

```powershell
.\endpoint.ps1                        # about 3.5 minutes from cold (measured 223 s); VMConnect opens on CLIENT1's console
.\endpoint.ps1 -SignIn yousef.nasser  # from another window: signs Yousef in at the console and opens "Ask Contoso"
# ... ask away; press Enter in the first window: the worker stops, DC1, FS1 and CLIENT1 go back to "ready"
.\endpoint.ps1 -Status                # what is running
```

**Who to sign in as** (CONTOSO\\<name>):

| Name | Who | Try |
|---|---|---|
| `yousef.nasser` | project manager, Projects through nested groups | the finish line: "Hey, where is that blueprint that was referring to speakers?" (E-301) |
| `lina.saleh` | intern, sees almost nothing | the same question: "I couldn't find that in the files you can open" |
| `mike.turner` | contractor, Projects except Confidential | "Is there a picture of the horn speakers?" (IMG_2214.jpg) |
| `dana.levi` | HR manager | "איפה אישור ההעסקה של חנה רוזן?" (a scanned Hebrew letter) |
| `hana.rosen` | account manager, Sales | "كم جهاز X200 طلبت الجليل للمنتجات الطازجة؟" (a scanned Arabic purchase order) |

The other five people (omar, noa, sami, rachel, avi) are listed in [lab/README.md](../lab/README.md).

**Passwords** are random at every lab build and live only in a DPAPI file (`C:\Lab\vm\filelab-dc1\people.xml`).
- `-SignIn` types them through Hyper-V's virtual keyboard without showing them.
- To sign in by hand, get a password in your own console with the command below, then paste it in VMConnect (Clipboard, Type clipboard text):

```powershell
Import-Module .\lab\lib\FileLab.psm1 -DisableNameChecking
(Get-LabPeople | Where-Object UserName -eq 'CONTOSO\yousef.nasser').GetNetworkCredential().Password
```

**The tests** (with `endpoint.ps1 -Start` running):

```powershell
.\agent\test\Invoke-EndToEnd.ps1       # 22 questions, 5 people, each signed in on CLIENT1; agent\results\e2e-*.jsonl
python agent\test\report.py agent\results\e2e-<stamp>.jsonl     # the latency tables
python agent\test\compare.py agent\results\e2e-<stamp>.jsonl    # against the in-process engine (stop the worker first)
.\agent\test\Test-Permissions.ps1      # 10 people: token SIDs, file counts, previews across the traps
.\agent\test\Invoke-RevokeDemo.ps1     # the live check, shown once
```

## Results

### The same answers as the in-process engine

22 questions from CLIENT1, asked as 5 people, each signed in on the PC (PowerShell on CLIENT1, run as the person, sending their Windows sign-in like the page does).
- **The mix:** the finish line for Yousef, Mike, Lina and Hana; Hebrew and Arabic; two photos and four scans; questions from people without access.
- **Compared** with the playground's own path, `app/server.py`'s `ask()`, for the same person and question ([agent/test/compare.py](../agent/test/compare.py)).

| | |
|---|---|
| Same found / not found, same cited files, same passages in the same order | **22 / 22** |
| Same answer text, word for word | **22 / 22** |
| Right file cited, or "not found" when the person has no access | **22 / 22** (the in-process engine: 22 / 22) |
| Files cited outside what the person may open | **0** |
| Sign-ins with Kerberos | 22 / 22 |

- **The finish line:**
  - Yousef and Mike get *E-301 Public Address and Paging Layout - Rev A.pdf*, `\\FS1\Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\...`, page 1.
  - Lina and Hana get *"I couldn't find that in the files you can open."*
  - In Hebrew and in Arabic, Yousef gets E-301 too.
- **Scans and photos:** the CCTV drawing that exists only as a scan (Scan_0042.pdf), the forklift charger and horn speaker photos, Dana's scanned Hebrew employment letter, and Hana's scanned Arabic purchase order.

### Permissions, end to end

Each of the 10 people signed in on CLIENT1 ([Test-Permissions.ps1](../agent/test/Test-Permissions.ps1)).

- **The token:** for all 10, the SIDs in the token Windows built on FS1 (from the agent's own sign-in) are exactly the SIDs exported for them in the ACL snapshot, which equals the referee on every file (`eval/check_acl.py`, 0 differences).
- **The file count:** the agent's early binding gives each person exactly the permission layer's count (Lina 125 files, Yousef 187, Rachel 388, Avi 317 ...).
- **Previews,** read by the agent while impersonating the person: 13 of 13 served or refused as Windows says:

| Person | Preview of | Agent |
|---|---|---|
| Yousef, Mike | E-301 (the speaker drawing) | page served |
| Lina | E-301; IMG_2214.jpg | refused (access denied) |
| Mike | Bid Approval Memo (Confidential: deny, T1) | refused (access denied) |
| Mike | Commissioning Checklist (Contractor-Handover: allow under the deny, T2) | page served |
| Avi | Board Resolutions 2026 (Exec: the share permission is stricter than NTFS, T4) | refused (share permission, read live) |
| Avi | an HR employment agreement | refused (access denied) |
| Rachel; Dana; Lina | Exec board PDF; the HR agreement; the travel policy | page served |

**The live check, shown once** ([Invoke-RevokeDemo.ps1](../agent/test/Invoke-RevokeDemo.ps1), in the running lab, never committed: Restore-Lab undoes it).

| Step | Yousef asks the finish-line question | Preview of E-301 |
|---|---|---|
| 1. Before | E-301, found | served |
| 2. An explicit deny for yousef.nasser on E-301, on FS1 | The snapshot still says he may read it. The live check opened it as him, Windows refused (access denied), and the file was dropped. The answer moved to the near miss, F-401 (fire alarm, "sounder-beacons"). | refused |
| 3. The deny removed | E-301 again | served |

### Latency

Per question, as seen from CLIENT1, with every question on a fresh connection, so each includes its own Windows sign-in. Gemma 4 E4B. Final code (`agent/results/e2e-20261124-002012.jsonl`, the fourth full run), medians and ranges over 22 questions:

| Step | Where | Median | Range |
|---|---|---|---|
| Sign-in (Negotiate, Kerberos; from the 401 to the accepted token) | PC, FS1 (DC1 for the first ticket) | 1 ms | 0-1 ms |
| Permission filter (token SIDs vs the snapshot, fresh each question) | FS1 | 1 ms | 1-2 ms |
| Search (keywords, vectors, fusion; the GPU parts excluded) | FS1 | 3 ms | 2-3 ms |
| Embedding of the question | GPU box | 31 ms | 14 ms-1.39 s (the first question reloaded bge-m3) |
| Reranker | GPU box | 293 ms | 170-574 ms |
| Live check (share permission + each file opened as the person) | FS1 | under 1 ms | (0.2-0.4 ms; up to 0.37 s on a cold cache) |
| Answer | GPU box | 1.13 s | 0.82-1.92 s |
| Queue and network, the three GPU jobs together | FS1 and GPU box | 22 ms | 7-174 ms |
| HTTP between the PC and FS1 (connection, the 401 round trip, transfer) | PC and FS1 | 20 ms | 15-81 ms |
| **Total, measured on CLIENT1** | | **1.57 s** | **1.06-3.30 s** |

- **About 1.6 seconds from the employee's PC,** Windows sign-in, permission checks and the live check included. In-process, the lab measured about 1.6 s too (README, DEPLOY.md).
- **The endpoint shape adds about 55 ms per question** (median): the sign-in, the work on FS1, the GPU jobs' queue and network, and HTTP.
  - On FS1 itself, the permission filter, search and live check take about 5 ms together.
  - The answer model is about 70% of the total, the reranker about 20%.

**Four full runs, and what changed between them.** Same 22 questions; the answers were identical, word for word, in all of them.

| Run | What was different | Reranker | Answer | Everything but the GPU box | Total on CLIENT1 |
|---|---|---|---|---|---|
| 1 (23:58) | the first version | 1.24 s | 1.10 s | 242 ms | 2.69 s (2.03-4.01 s) |
| 2 (00:01) | `TCP_NODELAY` on the agent's and the worker's sockets | 2.54 s | 0.97 s | 73 ms | 3.73 s (2.32-5.04 s) |
| 3 (00:18) | the worker happened to load its reranker while Ollama's models were unloaded | 0.31 s | 1.12 s | 94 ms | 1.65 s (1.09-2.39 s) |
| 4 (00:20) | **final:** the worker unloads Ollama's models, loads the reranker, then warms them up again | **0.29 s** | **1.13 s** | **55 ms** | **1.57 s (1.06-3.30 s)** |

- **Nagle's algorithm cost about 0.2 s per question** (run 1). Python's HTTP server writes a response's headers and body separately, and the peer's delayed ACK held the second write back: about 60 ms per GPU job and 40 ms on the page's request. `TCP_NODELAY` fixed it.
- **The reranker's memory landed in system RAM** (runs 1 and 2).
  - The GPU box is Ahmad's desktop. Its 8 GB card also holds Windows' compositor (dwm, 3.2-3.3 GB while the PC was in use), Chrome and the idle playground's reranker.
  - When Gemma (4.2 GB) and bge-m3 (0.8 GB) were resident before the reranker (1.2 GB) loaded, the driver put the reranker's memory in system RAM. Every rerank then took 1-4 s instead of 0.2-0.6 s.
  - Loading the reranker first fixed it (runs 3 and 4).
  - A dedicated GPU box, as DEPLOY.md sizes it (12-16 GB), would not have this problem.
- **Nothing else used the GPU during the timed runs.** The playground used 0.02-0.23 s of CPU per run, so it was idle, and no other model was loaded.
  - Earlier, at 23:31, another Ollama client's qwen3:30b-a3b (19 GB) was on the GPU while the worker warmed up. Those numbers were discarded.
  - The GPU's own use was sampled every 0.5 s during each run (`*-gpu.csv`).
- **Qwen3.6 35B was not run end to end.** With the three VMs running, the host's commit charge stood at 53.5 of 54.2 GB, and Qwen3.6 needs about 13 GB of RAM besides the GPU.

Per question (final code):

| # | Person | Question | Result | Rerank | Answer | Total on CLIENT1 |
|---|---|---|---|---|---|---|
| e01 | Yousef | Hey, where is that blueprint that was referring to speakers? | E-301 Public Address and Paging Layout - Rev A.pdf | 0.57 s | 1.14 s | 3.30 s |
| e02 | Yousef | איפה השרטוט עם הרמקולים? | E-301 | 0.32 s | 1.22 s | 1.64 s |
| e03 | Yousef | وين المخطط اللي فيه السماعات؟ | E-301 | 0.39 s | 1.13 s | 1.67 s |
| e04 | Yousef | Do we have a photo of the forklift charger in Haifa? | IMG_2201.jpg | 0.34 s | 1.09 s | 1.50 s |
| e05 | Yousef | where is the CCTV drawing for the Haifa warehouse? | Scan_0042.pdf | 0.33 s | 1.16 s | 1.60 s |
| e06 | Yousef | What wattage are the speakers in the warehouse aisles? | E-301 | 0.21 s | 1.17 s | 1.49 s |
| e07 | Lina | Hey, where is that blueprint that was referring to speakers? | not found | 0.31 s | 0.82 s | 1.23 s |
| e08 | Lina | Is there a picture of the horn speakers? | not found | 0.30 s | 0.85 s | 1.29 s |
| e09 | Lina | where is the CCTV drawing for the Haifa warehouse? | not found | 0.29 s | 0.82 s | 1.17 s |
| e10 | Lina | Which class can I book for a flight longer than 5 hours? | Travel and Expense Policy.pdf | 0.25 s | 1.70 s | 2.06 s |
| e11 | Lina | כמה ימים בשבוע מותר לעבוד מהבית? | נוהל עבודה מהבית.pdf | 0.27 s | 1.32 s | 1.65 s |
| e12 | Lina | من يحق له تشغيل الرافعة الشوكية في المخزن؟ | إجراءات السلامة في المخزن.pdf | 0.29 s | 1.13 s | 1.55 s |
| e13 | Lina | What is the CEO's bonus target? | not found | 0.26 s | 0.85 s | 1.19 s |
| e14 | Mike | Hey, where is that blueprint that was referring to speakers? | E-301 | 0.30 s | 0.91 s | 1.34 s |
| e15 | Mike | Is there a picture of the horn speakers? | IMG_2214.jpg | 0.33 s | 1.36 s | 1.76 s |
| e16 | Mike | which drawing shows where the security cameras and card readers go? | Scan_0042.pdf | 0.22 s | 1.92 s | 2.19 s |
| e17 | Dana | איפה אישור ההעסקה של חנה רוזן? | Scan_2026-08-17_1102.pdf | 0.38 s | 1.46 s | 2.04 s |
| e18 | Dana | What is Omar Haddad's monthly salary? | Employment Agreement, Employee File, Salaries-2026-FINAL | 0.20 s | 1.59 s | 1.87 s |
| e19 | Dana | What is the CEO's bonus target? | Employee File - Adler, Rachel.docx | 0.17 s | 0.82 s | 1.06 s |
| e20 | Hana | كم جهاز X200 طلبت الجليل للمنتجات الطازجة؟ | Scan_2026-10-29_1430.pdf | 0.25 s | 1.30 s | 1.85 s |
| e21 | Hana | ما هي مدة صلاحية عرض السعر لمطاعم الكرمل؟ | رسالة إلى العميل – مطاعم الكرمل.docx | 0.23 s | 0.93 s | 1.22 s |
| e22 | Hana | Hey, where is that blueprint that was referring to speakers? | not found | 0.30 s | 0.82 s | 1.19 s |

Full per-step tables for every run: `agent/results/e2e-*-report.md`; the GPU's use, sampled every 0.5 s alongside each run: `*-gpu.csv`.

### Screenshots (CLIENT1's console, VMConnect)

- [Yousef gets the blueprint](img/client1-yousef-blueprint.png): signed in as CONTOSO\yousef.nasser, 187 of 458 files; E-301 with its `\\FS1\...` path, a copy button and the legend in the snippet.
- [Lina gets "not found" for the same question](img/client1-lina-not-found.png): signed in as CONTOSO\lina.saleh, 125 of 458 files.
- [A Hebrew answer](img/client1-yousef-hebrew.png): "איפה השרטוט עם הרמקולים?", answered right to left.
- [The preview](img/client1-yousef-preview.png): the cited page of E-301, rendered by the agent while impersonating Yousef.
- [An Arabic answer](img/client1-hana-arabic.png): Hana asks how many X200 scanners Galil Fresh Produce ordered and gets "12, purchase order GFP-2026-118", from a scanned Arabic PDF at `\\FS1\Sales\Haifa-Branch\Scans\...`.

## Inside Windows: the app, the right-click, the search box (2026-11-26)

The page in an Edge window was the first endpoint. The PCs now run a Windows program instead, and Explorer has two ways in.

- **`client\AskContoso.exe`**, a WPF window on the .NET Framework that ships in Windows, built with Windows' own C# compiler (`client\build.ps1`, 69 KB, nothing to install). It calls the same `/api/whoami` and `/api/ask`, with `HttpClient`'s default credentials: the person's Kerberos ticket, no browser, no password. Its identity bar, answer cards, Open / Show in folder / Copy path buttons, Hebrew and Arabic text direction.
- **A scope.** `/api/ask` and `/api/whoami` take `scope`, a UNC path on the server (a share, a folder or one file). The agent maps it to its file keys and the search runs over the person's readable files inside it; the reply says how many files are there and how many the person may open. Explorer's right-click entries (`Directory`, `Directory\Background`, `Drive` and `*` shell verbs, registered by `lab\tools\Install-ClientApp.ps1`) start the app with that path; `--here` finds the folder of the Explorer window in front (the Ctrl+Alt+A shortcut).
- **`/search`**, Explorer's search box. A Windows search connector (`Ask Contoso.searchConnector-ms`, OpenSearch) sends the typed words to `/search?q=…&count=…&start=…`; the agent answers with RSS whose items link to `file://fs1/…`, so Explorer shows the matching files as the files they are. The search is the "where" pipeline with the reranker and the live check, cut at relevance 0.02 (real matches score 0.07-0.9, the rest under 0.01), without the reader: Explorer wants files, in about 0.4 s. Explorer asks for "*" when the location opens (answered with nothing) and pages through results (everything fits in the first page, later pages are empty).
- **Measured on CLIENT1:** the right-click question about the CCTV drawing, scoped to Drawings, 2.4 s on the server; the search box, 0.35-0.46 s per query; Lina's search ends in Explorer's own "No items match your search".
- **What the lab had to change on the PCs, and why.** Explorer's search connector authenticates through Windows' HTTP stack, which sends the Windows sign-in only to the Local intranet zone. The PCs are Windows Server 2025 standing in for Windows 11, and Server's IE Enhanced Security Configuration put every site in the Internet zone no matter what the zone list said (the reason the earlier Site to Zone policy "did not work" for Edge). The installer turns ESC off (what Server Manager's switch does; a Windows 11 PC has no ESC) and assigns fs1 to the intranet zone through the Site to Zone Assignment policy keys. Windows 11 also hides third-party right-click entries under "Show more options" unless the program is packaged and signed; the lab restores the full menu per profile with the usual registry setting.

## Honest limits

- **The GPU box was a shared desktop.** Its 8 GB card also drives Ahmad's screens, so memory is tight.
  - The final numbers come after making the worker load its reranker first. With the wrong load order a rerank costs 1-4 s (runs 1 and 2).
  - A dedicated GPU box was not measured.
  - Neither was more than one person asking at once.
- **CLIENT1 is Windows Server 2025 with the Desktop Experience,** standing in for a Windows 11 PC.
  - **Sign-in wasn't automatic at first.** Edge asked for a password, because on this PC `fs1` maps to the Internet zone: the lab network is classified Public (Network Location Awareness never saw it as the domain network), and the Server has IE Enhanced Security Configuration. A Site to Zone Assignment policy in the registry did not change the zone.
  - **The fix:** Edge's own `AuthServerAllowlist` policy (`fs1,fs1.contoso.test`, what a GPO would push) made sign-in automatic.
  - **Not tested:** a real Windows 11 domain PC on its domain network, which usually treats single-label names as intranet without either.
- **Plain HTTP.** Production needs TLS on both legs (PC to agent, agent to GPU box).
  - The HMAC accepts a request within 5 minutes of its timestamp and keeps no replay cache.
  - NTLM is accepted as the fallback (by IP address). A production agent should require Kerberos.
- **The sign-in is kept per TCP connection,** as IIS does by default. Correct without a proxy; behind a proxy that shares connections between users it would be wrong, so use per-request authentication or a session cookie there.
- **SYSTEM, not a virtual service account.** The agent runs as a scheduled task with a restart loop, not a service. DEPLOY.md's least-privilege target (a virtual service account with read access) was not tried.
- **The index and the snapshot were copied from this PC.**
  - The agent does not crawl: no change journal.
  - The early binding uses the snapshot taken at 19:57. The live check covers what changed since, as the revoke showed.
  - A group change applies when the person's ticket is renewed, as in Windows.
- **One worker, one GPU, one person at a time.** The queue serialises the GPU, but no load test was run.
- **The log is not the audit log.** The agent writes one line per question (who, what, which files were cited or refused) to `C:\fileask\logs\agent.jsonl`, SYSTEM and Administrators only. It has no hash chain or retention.
- **The test traffic was PowerShell on CLIENT1** (HttpWebRequest as the person, through PowerShell Direct), plus Edge at the console for the screenshots. Edge's own timing per question was not measured; the page shows the agent's timings.
- **22 questions show parity with the in-process engine, not quality.** For quality, see the four frozen test sets.
