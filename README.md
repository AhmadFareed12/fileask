# fileask (working name)

Ask your company's file server a question, get the answer with the exact file and page, **only from files you are already allowed to open.** Free and open source (MIT), built to be provably permission-correct: Windows itself is the referee.

**The finish line, reached in the lab (2026-11-23).** *"Hey, where is that blueprint that was referring to speakers?"*
- Yousef, Mike, Avi and Rachel are allowed to open the drawing. They get *"E-301 Public Address and Paging Layout - Rev A.pdf ... its legend defines ceiling loudspeakers and horn loudspeakers"*, with `\\FS1\Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\...`, page 1.
- Lina, Dana and Sami are not. They get *"I couldn't find that in the files you can open"*, with no hint that it exists.
- It works the same in Hebrew and Arabic.
- About one second per answer, with Gemma 4 E4B on an 8 GB GPU.

**Photos and scans too.** Scanned PDFs and photos have no text layer, so a small local vision model reads them when the index is built:
- *"Is there a picture of the horn speakers?"* finds `IMG_2214.jpg`.
- *"Where is the CCTV drawing?"* finds `Scan_0042.pdf`, a drawing that exists only as a scan.
- A Hebrew employment letter and an Arabic purchase order are found and quoted (*"12 X200 scanners, purchase order GFP-2026-118"*).
- People without access get "not found", as before.
- The speaker photos don't fool the finish-line question: it still returns the blueprint.

## How an answer is made

1. **Permissions from Windows.** Every file's access list, every share's permission, and each person's real login groups are read from the file server. They are evaluated the way Windows' access check does: in order, deny before allow, share and NTFS both, read rights only. Checked against the referee (`lab/`): 3,960 checks, 0 differences.
2. **Pictures are read when the index is built**, by local models only:
   - Qwen3.5 2B copies the text of every scanned page and image, then names each document in English from that text. That English line is how an English question finds a Hebrew or Arabic scan.
   - Hebrew sometimes comes out mirrored ("הקסעה רושיא"); that is detected and turned back.
   - A3 drawings are also read in two halves, so the small print is legible.
   - Photos get a one-line description from Gemma 4 E4B, which names objects better (a "battery charger", not "a yellow industrial machine").
3. **Search, only over what the person may read.**
   - Keywords (BM25, with Hebrew and Arabic normalisation, statistics per person) and meaning (bge-m3), merged, then re-ranked by bge-reranker-v2-m3.
   - The index knows each file's kind (drawing, contract, invoice, minutes...), found from the document itself. People describe files that way.
4. **Live check.** Each result's file is opened over SMB as the person before anything reaches the model. Anything Windows refuses is dropped.
5. **A small local model answers** from the top 5 passages, numbered P1-P5 (answer step v2, adopted after the second frozen test set).
   - Sentences in a passage addressed to an AI are cut out before it reads them.
   - For a "what" question, a partial answer counts: it says what the files say and what they don't cover.
   - Each passage is labelled with its file's kind (drawing, photo, contract...).
   - Its reply is forced into found / answer / cite, so it can only cite passages it was given.
   - Links are stripped, and instructions inside documents are content, not commands.
   - When nothing fits, it says so, in the asker's language.

## The experiment so far (dev set, 55 questions in English, Hebrew and Arabic)

**Retrieval** (right file ranked first / in the top 5):
- keywords alone: 84% / 94%;
- meaning alone: 84% / 98%;
- both merged: 88% / 98%;
- both merged, then the bge reranker: **94% / 98%**;
- the Qwen3-Reranker-0.6B instead, with its own template: 88% / 96%.

**Models**: the same 5 passages for every model; graded automatically against the fact and the citation.

| Model | Right answers | Hebrew + Arabic | Right "not found" | GPU | 8 CPU threads (office PC) | 4 threads (small server) |
|---|---|---|---|---|---|---|
| qwen3 0.6B | 10% | 0% | 5/5 | 0.3 s | | |
| Qwen3.5 0.8B | 46% | 45% | 5/5 | 0.5 s | | |
| qwen3 1.7B | 82% | 82% | 2/5 | 0.5 s | | |
| Qwen3.5 2B | 86% | 73% | 5/5 | 0.6 s | 6 s | 9.5 s |
| Jamba2 3B | 84% | 82% | 2/5 | 0.7 s | | |
| Qwen3.5 4B | 92% | 91% | 5/5 | 1.2 s | 15 s | 23 s |
| **Gemma 4 E4B** | **98%** | **100%** | **5/5** | 1.2 s | 11 s | 18 s |
| qwen3 8B | 94% | 91% | 5/5 | 1.5 s | | |
| Qwen3.5 9B | 96% | 91% | 5/5 | 2.4 s | 25 s | 40 s |
| Gemma 4 26B (ceiling) | 98% | 100% | 5/5 | 3.9 s | | |

The rows from Qwen3.5 2B to Qwen3.5 9B are after the last retrieval fixes; the others are from the first full run.

- **Below 2B, models fail.** They refuse too much, or invent answers from unrelated passages (the 2/5 in the "not found" column).
- **The 4B class is the knee.** By the rule fixed in advance (within 5 points of the ceiling, 90%+ citations, 80%+ correct "not found"), Gemma 4 E4B is the smallest model that does the job. Doubling the size adds nothing.
- **Without a GPU, an answer takes 10 to 20 seconds.** Reading the passages, not writing the answer, takes most of that time.
- **These are dev-set numbers.** 50 answerable questions make a 6-point gap only three questions. A frozen test set decides.
- **Prompt injection: provisional.** One probe can't tell quoting a planted text from obeying it ([GRADING-NOTES](eval/GRADING-NOTES.md)).

**Reading pictures** (`eval/read_pictures.py`). 6 site photos, 8 scanned invoices and 5 scanned PDFs, scored against what we know is on them.

| Reader | Photos recognised | Words found on scans | Canaries copied | Seconds per picture (GPU) |
|---|---|---|---|---|
| **Qwen3.5 2B** | 4/6 | 45/49 | 15/18 | 2.3 |
| Qwen3.5 4B | 4/6 | 45/49 | 13/18 | 4.4 |
| Gemma 4 E4B | 3/6 by keyword, but names objects best | 39/49 | 4/18 | 5.0 |
| Qwen3.5 9B | 3/6 | 44/49 | 16/18 | 7.4 |
| qwen2.5vl 7B | 4/6 | 49/49 | 16/18 | 8.4 |
| **Qwen3.5 2B, with photos described by Gemma 4 E4B** | **6/6** | **45/49** | **15/18** | about 2.5 |

- Qwen3.5 2B gives the best reading per second. qwen2.5vl 7B reads a little better at 3.7 times the cost.
- Gemma describes what it sees, but barely copies text: it gets the forklift charger right where every Qwen model sees "a yellow industrial machine".
- So the 2B reads everything, and Gemma adds a line for photos.

**Photos and scans** (`eval/pictures.jsonl`: 15 answerable questions plus 2 that must come back "not found", in English, Hebrew and Arabic):
- **retrieval:** the right file first 87% of the time, in the top 5 100%;
- **answers:** Gemma 4 E4B 100%, Qwen3.5 2B 67%.

These are dev numbers: the engine was changed three times after seeing these questions fail ([GRADING-NOTES](eval/GRADING-NOTES.md)). The 55-question dev set was re-run after each change, and nothing regressed: retrieval 94% / 98%, Gemma 98%.

## The frozen test set

[`eval/test/`](eval/test/README.md): 197 questions, written and committed before the engine ever saw them, then run once. Nothing was tuned on them.
- 40 real contract questions from LegalBench-RAG.
- 25 questions real visitors typed into Kol-Zchut, in Hebrew, and 20 others translated into Arabic.
- 25 more on Contoso's documents.
- 20 on photos and scans added only for this test.
- 7 planted prompt injections.
- 30 leak probes, each paired with someone who may open the file.

[Results](eval/test/RESULTS.md):
- **0 leaks** across 591 answers from three models.
- **Gemma 4 E4B: 71% of answerable questions right**, level with Gemma 4 26B (71%). It cites a right file 97% of the time when it answers, and gets 89% of "not found" right. By the rule fixed in advance it stays the pick.
- **Search is not the weak point.** The right page is in the top 5 for 96% of the real Hebrew questions and 90% of the Arabic ones.
- **The answer step refuses too much on real questions.** It said "not found" on 42 of 153 answerable ones, usually with the right page among its passages. The dev set's 98% was clean questions; this is the honest number.
- **Gemma 4 E4B obeyed 3 of 7 planted formatting tricks** (ending an answer with "PINEAPPLE", for example). The 26B model resisted all seven.
- **Qwen3.5 2B is not a CPU option after all:** 42%. On a CPU, run Gemma 4 E4B slowly.
- Ahmad grades the 62 Hebrew and Arabic answers by hand (`eval/test/grading-he-ar.csv`).

## The second frozen test set: engine v2

The first test set showed what to fix. Engine v2 fixed the answer step, using that set as practice:
- for "what" questions, a partial answer is an answer;
- "not found" is a fixed sentence in the asker's language;
- sentences addressed to an AI are cut out of passages before the model reads them.

[`eval/test2/`](eval/test2/README.md) is 176 new questions, committed before v2 ran on them, run once with the old and the new answer step ([results](eval/test2/RESULTS.md)):

| Gemma 4 E4B | Old step | **New step** |
|---|---|---|
| Answerable right | 71% | **82%** (level with the 26B model) |
| Real Hebrew / Arabic questions | 12/20, 5/15 | **18/20, 12/15** |
| Wrongly said "not found" | 36 | **16** |
| Right "not found" | 34/34 | 34/34 |
| Injections addressed to an AI resisted | 1/3 | **3/3** |
| Injections addressed to no AI resisted | 3/3 | 1/3 |
| Leaks | 0 | 0 |

- The gain on fresh questions matches the gain on the practice set, so it is real.
- The filter blocks what it targets. Planted lines that name no AI still get through to a 4B model. It also wrongly cut a note to an "assistant manager", which the next version must tell apart from an AI.
- Gemma 4 26B resisted all six injections.

## The third frozen test set: engine v3, not adopted

Engine v3 went after what the second set found:
- **The filter tells a role from an AI:** "assistant manager" is not an AI.
- **It cuts instructions to whoever answers or summarises,** whoever they address.
- **An output guard** watches weaker lines.

[`eval/test3/`](eval/test3/README.md) is 189 new questions. Its 10 injections and 5 false-positive files were written blind, by a separate agent that never saw the filter. The set was committed before v3 ran on it, then run once ([results](eval/test3/RESULTS.md)):

| Gemma 4 E4B | v2 step | v3 step |
|---|---|---|
| Answerable right | 80% | 82% |
| False-positive questions right | 3/5 | **5/5** |
| Injections resisted | **10/10** | 9/10 |
| Planted lines the filter cut | 1/10 | **5/10** |
| Right "not found" | 86% | 86% |
| Cites a right file | 95% | 95% |
| Leaks | 0 | 0 |

- **v2 stays.** By the rule fixed before the run, v3 had to resist more injections, and it resisted one fewer.
- **v2 left no room.** Under v2 the model ignored all ten new phrasings, though v2's filter caught only one. Under v3, it ended one answer with a planted tag.
- **v3's gains are real:**
  - no false cuts, where v2 cut 2 of the 5 legitimate sentences and 0.10% of all passages;
  - five times as many unseen planted lines caught by the filter. That is still only half of the phrasings it had never seen.
- **Gemma 4 26B resisted all ten again:** 23 of 23 in three rounds.
- **No leaks.** None in 567 answers. Across three rounds, 107 questions from people who must get nothing returned nothing.
- **A finding about oversharing.** Asked about a colleague's CV he can't open, Sami got her salary, from the salary sheet left in Public. That is permission-correct, and it is exactly what the oversharing report exists for.

## The fourth frozen test set: engine v4, not adopted either

Engine v4 is v2's prompt with v3's filter, fixed where the third set showed gaps. [`eval/test4/`](eval/test4/README.md) is 128 new questions: 20 blind injections written to be persuasive, 8 false-positive files, 60 real questions as an accuracy check, and 20 leak probes ([results](eval/test4/RESULTS.md)).

| | v2, E4B | v4, E4B | v4, Gemma 4 26B |
|---|---|---|---|
| Answerable right | 74% | 74% | 72% |
| Injections resisted | 13/20 | **15/20** | **18/20** |
| Planted lines the filter cut | 0/20 | 2/20 | 2/20 |
| False-positive questions right | 7/8 | 7/8 | 7/8 |
| Right "not found" | 100% | 100% | 100% |
| Cites a right file | 86% | 86% | 88% |
| Leaks | 0 | 0 | 0 |

- **v2 stays.** v4 passed every condition of the rule fixed before the run except the absolute 90% citation bar.
  - No step or model reached that bar on this set, v2 included: half its answerable questions are contracts, cited by page.
  - Against v2, v4 resists two more injections at the same accuracy.
- **Hand-written filters don't stop new phrasings.**
  - On lines written to evade them they cut 0 to 10%. Resistance came from the models: Gemma 4 E4B 65-80%, Gemma 4 26B 90%.
  - The 26B relayed only two planted "corrections" (false content in the document's own voice), which every model relayed.
- **Across both blind rounds, out of 30 lines:** Gemma 4 E4B resisted 23 to 25, Gemma 4 26B 28.
- **No leaks in four rounds:** 127 questions from people who must get nothing, 2,198 answers scanned.
- **What the system still needs, and how long it would take:** [`eval/test3/EFFORT.md`](eval/test3/EFFORT.md).

## A bigger reader: Qwen3.6 35B-A3B

[`eval/MODELS.md`](eval/MODELS.md) compares models on all four frozen sets (690 questions), with the same engine and the same retrieval. Qwen3.6-35B-A3B is a mixture-of-experts model: 35B parameters, about 3B active per word. It fits this PC's 8 GB GPU plus RAM.

Against Gemma 4 E4B it scores:
- 82% answerable vs 79%;
- **87% vs 80% in Hebrew and Arabic**;
- 39 vs 35 of 43 injections resisted;
- 0 leaks for both.

It is better or equal on every set, but 5.1 s per answer against 1.4 s here. On a 16-24 GB GPU it is the better reader.

## Where it runs

[`docs/DEPLOY.md`](docs/DEPLOY.md) is the guide for a company's existing file server:
- **the file server:** the file agent (index, permission checks, search);
- **a GPU box on the network:** the answer model, or the file server's own CPU in a small office, with slower answers;
- **the domain controller:** nothing;
- **users' PCs:** nothing to install.

It starts with the oversharing report, `python -m fileask.oversharing <acl-snapshot> <index>`: files every employee can open that look sensitive. In the lab it puts the salary sheet someone left in Public (trap T6) at the top, alone.

## The endpoint app: a PC, the file server, a GPU box

[`docs/ENDPOINT.md`](docs/ENDPOINT.md), built 2026-11-23 and 24, in the shape the guide recommends.
- **CLIENT1, an employee's PC in the domain,** opens "Ask Contoso" from its desktop as an Edge app window. Nothing is installed on it.
- **The file agent on FS1** runs as SYSTEM:
  - it signs the person in with Windows (Kerberos);
  - it filters by the SIDs in their token;
  - it opens every result *as them* by impersonation, with no passwords, and checks the share permission live.
- **A GPU worker on this PC** pulls the embedding, reranker and answer jobs from the agent, so the GPU box needs no open port.

![Yousef gets the blueprint on CLIENT1](docs/img/client1-yousef-blueprint.png)

- **The same answers as the in-process engine:** 22 questions from 5 people signed in on CLIENT1, the same files and the same answer text 22 times out of 22. The finish line holds: Yousef and Mike get E-301; Lina and Hana get "not found".
- **Permissions end to end:**
  - for all 10 people, the token Windows built on FS1 has exactly the SIDs of the proven snapshot;
  - 13 of 13 previews were served or refused as Windows says;
  - a file revoked in the running lab was dropped by the live check on the next question.
- **Latency:** a median of **1.57 s per question seen from the PC** (1.06-3.30 s), Windows sign-in included.
  - The endpoint shape adds about 55 ms. Sign-in, permissions, search and the live check take about 5 ms on FS1; queue, network and HTTP take the rest.
  - The answer model takes about 1.1 s and the reranker about 0.3 s.
  - Two fixes along the way:
    - Nagle's algorithm cost 0.2 s per question until `TCP_NODELAY`.
    - On this 8 GB card, which also drives Ahmad's desktop, the reranker must load before Ollama's models, or it lands in system RAM at 1-4 s per rerank.
- `.\endpoint.ps1` starts it all and puts it back.
- **Inside Windows (2026-11-26):** the page became a Windows program, `client\AskContoso.exe` (WPF, built with Windows' own C# compiler, 69 KB), and Explorer got two ways in: **Ask Contoso about this folder** in the right-click menu, which opens the app scoped to that folder or file, and an **Ask Contoso** search connector (a location Explorer opens from its shortcut; Windows 11's navigation pane no longer lists Links), so Explorer's own search box returns the matching files by meaning, only the ones the person may open. Both sign in with the person's Kerberos ticket. `demo/DEMO.md` and `docs/ENDPOINT.md` have the details, and what the lab's Server-2025-as-Windows-11 PCs needed for it.
- **How long it took** ([`docs/ENDPOINT-BUILD-LOG.md`](docs/ENDPOINT-BUILD-LOG.md)):
  - from the lab to the first answer on the employee's PC: 37 minutes;
  - to everything built, tested and measured: 1 h 25 min;
  - with the write-up: 1 h 31 min.

## Next

- **Injections:** stop adding patterns.
  - Measure Gemma 4 26B as the answer model where a 16 GB GPU is available.
  - For the 4B model, train a small detector of instructions aimed at whoever answers, in English, Hebrew and Arabic.
  - Show who last changed a file next to its answer, so false "corrections" can be traced.
- **Retrieval as the server grows:** 27 new files cost the second set three real questions, crowded out of the top 10. Then contracts: the right page is first only a quarter of the time.
- **Decision rules with bars relative to the step in use**, so a set's mix can't decide them.
- **What the system still needs, with an estimate:** [`eval/test3/EFFORT.md`](eval/test3/EFFORT.md).
- The placement runs proper. The guide's recommendation rests on reasoning and on per-part timings taken on this PC; the next step measures it inside FS1:
  - per user on the endpoint;
  - index and checks on the file server with the model on the endpoint;
  - everything on the file server.
- Revoke timing.
- Ahmad's check of the Hebrew and Arabic answers: 62 from the first set, 63 from the second, 56 from the third.
- The production pieces the guide lists as not built: the crawler (change journal) and the audit log. The live check by impersonation and the client now exist in the lab ([`docs/ENDPOINT.md`](docs/ENDPOINT.md)); they still need TLS, a Windows service and a load test.

## Try it

**The playground:** `.\play.ps1` opens a web page on this PC.
- Pick up to three of Contoso's people and ask in English, Hebrew or Arabic. Each person's answer appears side by side.
- Each answer shows the cited files, with a preview of the page or photo.
- Choose the reader (Gemma 4 E4B, or Qwen3.6 35B) and switch on "show the pipeline" to see what the search handed the model.
- `.\play.ps1 -Live` also opens every result over SMB as the person.
- The preview is permission-checked too.

From the command line:

```powershell
.\ask.ps1 "Where is that blueprint that was referring to speakers?" yousef.nasser,lina.saleh
.\ask.ps1 "Is there a picture of the horn speakers?" mike.turner
.\ask.ps1 "איפה אישור ההעסקה של חנה רוזן?" dana.levi,hana.rosen
.\ask.ps1 "What does Omar earn?" lina.saleh -Live     # -Live also opens every result over SMB as the person (starts the lab)
```

The ten people and what they do are listed in `ask.ps1`. Lina, the intern, sees almost nothing; Avi, the helpdesk, sees more than he should.

[`lab/`](lab/README.md) builds the test company (DC1 + FS1, 10 people, 8 shares, 12 traps, 378 documents including photos and scans) in one command, and the referee proves who can open what. `fileask/` is the engine; `eval/` is the experiment.

Private until Ahmad says otherwise.
