# The demo: three employees, three PCs, one file server

Three people sit at three PCs in the same company. Each has "Ask Contoso" on the desktop, signed in with their own Windows account, and the file server answers each of them only from what Windows lets them open. A badge on every screen says who is asking: name, title, department and office, read from Active Directory, the PC, and how many files that person can open.

Then the before and after. An AI agent played a new employee searching the old way, with File Explorer only ([`newcomer/RESULTS.md`](newcomer/RESULTS.md)). Its search is replayed in the real Explorer on the person's PC, with a clock, and then the same question goes to Ask Contoso.

## Before you start (once)

- **The lab and the three PCs:**
  - `lab\New-FileLab.ps1`;
  - then `lab\New-Client.ps1`, `lab\New-Client.ps1 -Role CL2` and `-Role CL3`, about 10 minutes each.
- **The GPU is the demo's:** close the playground (`play.ps1`) and anything else using the graphics card.
- **The screen:**
  - The three PCs open side by side at half size. On a 2048×1152 screen, each is about 680 pixels wide.
  - The app on each PC is drawn 1.5 times larger, so the names and the answers stay readable.
  - On a bigger screen, use `-Zoom 75`. `.\demo.ps1 -Tile` lays the windows out again.
- **Recording:**
  - [OBS Studio](https://obsproject.com/) (free), with a Display Capture source, records the whole screen.
  - Xbox Game Bar (Win+Alt+R) records one window: one PC, full size.
  - Record at normal speed and speed up the long parts when editing.

## Run it

```powershell
.\demo.ps1          # 6-8 minutes; then Enter puts everything back at "ready"
```

It does the following:
- starts DC1 and FS1, and installs the file agent on FS1 (it runs there as SYSTEM);
- starts the GPU worker on this PC, which connects out to the agent;
- starts the three PCs;
- signs in Yousef at CLIENT1, Mike at CLIENT2 and Lina at CLIENT3, typed through Hyper-V's virtual keyboard (the passwords never leave memory);
- opens Ask Contoso on each.

Other people: `.\demo.ps1 -People yousef.nasser, hana.rosen, lina.saleh`.

## Inside Windows: the right-click, the hotkey, the search box

Ask Contoso is a Windows program on each PC (`client\AskContoso.exe`, WPF on the .NET Framework that is part of Windows, built by `client\build.ps1` with Windows' own C# compiler: no browser, no runtime to install). `lab\tools\Install-ClientApp.ps1` puts it on the PCs; `demo.ps1` runs it at every start.

- **The right-click.** In Explorer, on any folder, share, drive or file on the file server: **Ask Contoso about this folder** (or *this file*), at the top of the menu, with its own icon. The window opens scoped to that place: "In this folder: Drawings · 9 files · you may open 9", and the question is searched there only. **Open** opens the cited file, **Show in folder** selects it in Explorer.
- **Ctrl+Alt+A** anywhere: the app opens scoped to the folder of the Explorer window in front (none: the whole server).
- **The search box.** The "Ask Contoso" location (a search-connector file, `Ask Contoso.searchConnector-ms`, with a shortcut in each profile's Links folder; Windows 11's navigation pane no longer lists Links) is a Windows search connector (the OpenSearch kind Windows has had since 7): type in Explorer's own search box and the matching files appear in Explorer's own list, by meaning, from the files the person may open, with their real icons; double-click opens them. Lina's search for the CCTV drawing ends in Explorer's own "No items match your search."
- **Signed in with Windows, both ways.** The app sends the person's Kerberos ticket (`HttpClient` with the default credentials); Explorer's search connector does the same through Windows' HTTP stack, which only does so for the Local intranet zone, so the installer assigns fs1 to that zone the way a Group Policy would.
- **Two things the lab does that a company would do differently:**
  - Windows 11 shows third-party entries under "Show more options" unless the program is packaged and signed; the lab puts the full menu back (the registry setting many companies deploy), for every profile.
  - The PCs are Windows Server standing in for Windows 11, and Server's IE Enhanced Security Configuration forces every site into the Internet zone; the installer turns it off, as Server Manager's switch does. A Windows 11 PC has no such thing.

## The scenes

**1. Who is asking.** Hold on the three badges:

| PC | Badge | Can open |
|---|---|---|
| CLIENT1 | **Yousef Nasser**, Project Manager, Projects | 213 of 503 files |
| CLIENT2 | **Mike Turner**, Site Engineer (contractor) | 209 |
| CLIENT3 | **Lina Saleh**, Marketing Intern | 146 |

Each badge has its own colour.

**2. The same question, three answers.** Type on all three: *Hey, where is that blueprint that was referring to speakers?*
- **Yousef and Mike:** FOUND, *E-301 Public Address and Paging Layout*, with its path and page 1. Its name never says "speaker".
- **Lina:** NOT FOUND, *"I couldn't find that in the files you can open."*
- The tool doesn't tell her whether such a file exists.

**3. The wall.** *What minimum margin did the board approve for the Ashdod bid?*
- **Yousef:** 28%, from the confidential *Bid Approval Memo*.
- **Mike and Lina:** NOT FOUND. Windows denies contractors that folder, and the tool follows Windows.

**4. Pictures and scans:**
- **Mike:** *Is there a picture of the horn speakers?* gets the photo IMG_2214.jpg.
- **Yousef:** *Where is the drawing of the CCTV camera layout?* gets Scan_0042.pdf, a scanned drawing with no text in it. A local model read the picture.

**5. One question, three languages.** The travel policy is written in English. On all three PCs at once:
- Yousef asks *When is business class allowed?*
- Mike asks *מתי מותר לטוס במחלקת עסקים?*
- Lina asks *متى يُسمح بالسفر على درجة رجال الأعمال؟*
- All three get the same file and page, each answer in the asker's language. The embeddings hold meaning, not words.
- The PCs have Hebrew and Arabic keyboards (Alt+Shift) for typing it live. In `film.ps1`, `type-guest.ps1` types it inside each PC, because Hyper-V's virtual keyboard types ASCII only.
- Another one in Hebrew, for Yousef: *לאיזה תאריך נדחתה העלייה לאוויר של מחסן חיפה?* gets 5-6 בדצמבר, from the site meeting minutes.

**6. Before and after:**
- **Yousef:** `.\demo\replay.ps1 -Task T3`, on CLIENT1:
  - His CCTV hunt, the old way, in the real File Explorer, at a person's pace.
  - Name searches for "CCTV", "camera" and "security" find nothing; then he opens the unnamed scans one by one. About one minute.
  - Then ask Ask Contoso the same question: about 1.5 seconds.
- **Lina:** `.\demo\replay.ps1 -Task T6 -Speed 4`, on CLIENT3:
  - Seven minutes of "Windows cannot access" and empty searches, shown four times faster. She gives up.
  - Ask Contoso tells her in about 1.2 seconds that nothing she can open has it.

**7. A permission changes while you watch:**
- `.\demo.ps1 -Revoke yousef.nasser`: an explicit deny on the speaker drawing, on FS1.
  - Yousef asks the speaker question again. The index still lists the drawing, but Windows, asked at that moment as Yousef, refuses it, so it never reaches the model.
  - His answer moves to the nearest drawing he can still open: F-401, the fire alarm layout, with its sounder-beacons.
  - His badge still says 213 files. That count comes from the permission snapshot; the live check is what refuses the file.
- `.\demo.ps1 -Unrevoke yousef.nasser`: the drawing is back.

## Honest lines for the voice-over

- **The old-way times:**
  - They are a person's time, estimated from the agent's clicks with a standard model: the Keystroke-Level Model plus fixed reading times.
  - On this small, tidy file server they are a floor, not an average. The replay's clock shows that estimate.
- **The photo search is not used as "before" footage.** The agent saw file names only, and Explorer shows photos as thumbnails, so a person would likely have done better (RESULTS.md, correction 3).
- **One GPU answers everyone:** questions asked in the same second come back one after another, about 1.5 seconds each.
- **The PCs** are Windows Server 2025 with the desktop, from the lab's evaluation ISO, standing in for Windows 11. In a company, a Group Policy would put Ask Contoso on every desktop. Here the build script does.
- **Contoso, its people and its documents are made up.** The public documents come from open sources (`lab/manifest/sources.csv`).

## Film it: the video, made by the PCs themselves

```powershell
.\demo.ps1 -Start -NoConsole      # the demo, without screen windows on this PC
.\demo\film.ps1                   # about 10 minutes: the scenes play by themselves while each PC records its own screen
python .\demo\edit.py             # about 5 minutes: the cut, the clips, the stills, the captions
```

- **What gets recorded:** each PC records its own screen with ffmpeg, inside the PC, in the signed-in person's session. Nothing on this PC's desktop is recorded.
- **How the scenes play:** the questions are typed word by word on all three PCs at once, through Hyper-V's virtual keyboard. The before scenes are the replays.
- **How the editor syncs the three PCs:** by the moment typing starts on each screen, not just by their clocks.
- **What the editor makes:**
  - three-screen shots, each person in their badge's colour;
  - close-ups with a side panel saying what's happening;
  - title cards and the numbers card;
  - "How it works": one real question in a minute, from `journey.py` (it needs the traced question: `journey-capture.ps1`);
  - the animated explainers from `explainer.py`: "And it's code", "What is RAG?";
  - a caption file.
- **Changed one explainer?** `python demo\edit.py --reuse --redo journey` cuts only that segment again (the names: `journey`, `code`, `rag`). `python demo\journey.py preview` and `python demo\explainer.py preview` give stills first.
- **Where it all goes:** `demo/media/`. The videos are not in git; run `edit.py` again to remake them.
- **What to post:** `content/POST.md` is the LinkedIn post, `content/ARTICLE.md` the longer write-up, and `content/SCRIPT.md` the shot list with voice-over lines.

## The inside-Windows film

```powershell
.\demo.ps1 -Start -NoConsole
.\demo\film-explorer.ps1          # about 2 minutes: CLIENT1 and CLIENT3 film their own screens while a driver in each PC clicks and types
python .\demo\edit-explorer.py    # explorer-showcase.mp4 (61 s, 1080p) and linkedin-explorer-30s.mp4 (33 s, square)
```

- **What is filmed** (the search-bar version, Ahmad's call: the app and the right-click entry stay out of the film): Explorer's own search for "CCTV camera layout" in the Drawings folder finding nothing; the same words in the Ask Contoso location finding the scan, as a file; the scan opened; Lina's search ending in "No items match your search"; Lina finding her travel policy. The search scenes run in maximized windows, and the editor zooms in on the search box while the words go in, since Explorer won't let anyone widen it.
- **How:** `demo\explorer-guest.ps1` runs inside each PC in the person's session and follows a list of steps (open a folder, the right-click menu, type, search), logging each with the PC's own clock, so the editor finds every moment in that PC's recording. `demo\Recorder.psm1` holds the recorder and the driver's installation. A question on CLIENT2, unfilmed, runs just before each filmed one, so the shared graphics card has every model loaded.
- **The times on screen** are the file server's own log for those questions, fetched at the end of the take, not read off the pictures.
- **Found while filming:** a tap of Alt (the old trick to let a background process bring a window forward) puts Explorer in its menu mode, and the next Shift+F10 opens the wrong menu, so the driver taps Ctrl instead; the connector's window opens with nothing focused and drops F3 until something is; five taps of Shift across takes bring up Windows' Sticky Keys offer, which takes the focus, so the driver turns that shortcut off; and the full right-click menu reaches a brand-new profile only through an Active Setup entry, since the setting lives in the profile's Classes hive, which Windows creates at first sign-in.

## The journey films: one real question, step by step

Diagrams of one question's trip from the PC to the models and back, drawn from a trace the file agent records:
- how the request is held open on FS1 while the GPU worker's own waiting request carries the jobs;
- the real headers, token, rankings, prompt and JSON.

```powershell
.\demo.ps1 -Start -NoConsole
.\demo\journey-capture.ps1        # about 4 minutes: Yousef's and Lina's questions, traced
.\demo.ps1 -Stop
python .\demo\journey.py preview  # one still per scene: demo\media\journey-preview
python .\demo\journey.py render   # the films: demo\media\journey*.mp4, social*.mp4, indexing.mp4, reader.mp4
```

**The trace switch.**
- It is off unless `C:\fileask\logs\trace-on` exists on FS1. The capture creates it and takes it away again.
- A traced question writes `trace-<time>-<person>.json` next to the agent's log, after the reply has gone out.
- **What it holds:**
  - the sign-in steps, with the Kerberos token cut short;
  - the person's groups;
  - the search's two rankings;
  - the reranker's scores;
  - the live check;
  - the prompt the worker built and the model's raw JSON;
  - every GPU job's timestamps.
- **Getting a fresh connection:** the capture restarts the agent first, so Yousef's question arrives on a new connection and the trace shows the whole sign-in: the 401, then the ticket.
- **Avoiding a slow moment on the card:** two warm-up questions on CLIENT2 bring every model back onto the shared graphics card. If the traced question still took over 2.2 s on the server, it is asked again.

## Screenshots from the test run (2026-11-24)

The PCs' own screens, at 1280×1024. Mike's answers were taken before contractors got their own colour.

| Scene | Yousef (CLIENT1) | Mike (CLIENT2) | Lina (CLIENT3) |
|---|---|---|---|
| 1. Who is asking | ![](../docs/img/demo-1-yousef-badge.png) | ![](../docs/img/demo-1-mike-badge.png) | ![](../docs/img/demo-1-lina-badge.png) |
| 2. The speaker drawing | (as Mike) | ![](../docs/img/demo-2-mike-found.png) | ![](../docs/img/demo-2-lina-not-found.png) |
| 3. The Ashdod margin | ![](../docs/img/demo-3-yousef-margin.png) | ![](../docs/img/demo-3-mike-wall.png) | (not found) |
| 7. Access revoked, live | ![](../docs/img/demo-7-yousef-revoked.png) | | |

Inside Windows (2026-11-26), on CLIENT1 and CLIENT3:

| The right-click | The app it opens, scoped to Drawings | Explorer's search box | Lina's search |
|---|---|---|---|
| ![](../docs/img/explorer-1-right-click.png) | ![](../docs/img/explorer-2-app-answer.png) | ![](../docs/img/explorer-3-search-box.png) | ![](../docs/img/explorer-4-search-lina.png) |

## Stop

Press Enter in the demo window, or run `.\demo.ps1 -Stop`. The worker stops and DC1, FS1 and the three PCs go back to "ready".
