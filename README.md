# fileask (working name)

Ask your company's file server a question, get the answer with the exact file and page, **only from files you are already allowed to open.** Free and open source, built to be provably permission-correct: Windows itself is the referee.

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

1. **Permissions from Windows.** Every file's access list, every share's permission, and each person's real login groups are read from the file server. They are evaluated the way Windows' access check does: in order, deny before allow, share and NTFS both, read rights only. Checked against the referee (`lab/`): 3,670 checks, 0 differences.
2. **Pictures are read when the index is built**, by local models only:
   - Qwen3.5 2B copies the text of every scanned page and image, then names each document in English from that text. That English line is how an English question finds a Hebrew or Arabic scan.
   - Hebrew sometimes comes out mirrored ("הקסעה רושיא"); that is detected and turned back.
   - A3 drawings are also read in two halves, so the small print is legible.
   - Photos get a one-line description from Gemma 4 E4B, which names objects better (a "battery charger", not "a yellow industrial machine").
3. **Search, only over what the person may read.**
   - Keywords (BM25, with Hebrew and Arabic normalisation, statistics per person) and meaning (bge-m3), merged, then re-ranked by bge-reranker-v2-m3.
   - The index knows each file's kind (drawing, contract, invoice, minutes...), found from the document itself. People describe files that way.
4. **Live check.** Each result's file is opened over SMB as the person before anything reaches the model. Anything Windows refuses is dropped.
5. **A small local model answers** from the top 5 passages, numbered P1-P5.
   - Each passage is labelled with its file's kind (drawing, photo, contract...).
   - Its reply is forced into found / answer / cite, so it can only cite passages it was given.
   - Links are stripped, and instructions inside documents are content, not commands.
   - When nothing fits, it says so.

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

## Where it runs

[`docs/DEPLOY.md`](docs/DEPLOY.md) is the guide for a company's existing file server:
- **the file server:** the file agent (index, permission checks, search);
- **a GPU box on the network:** the answer model, or the file server's own CPU in a small office, with slower answers;
- **the domain controller:** nothing;
- **users' PCs:** nothing to install.

It starts with the oversharing report, `python -m fileask.oversharing <acl-snapshot> <index>`: files every employee can open that look sensitive. In the lab it puts the salary sheet someone left in Public (trap T6) at the top, alone.

## Next

- A frozen test set of about 200 questions, with LegalBench-RAG contracts, Kol-Zchut's real Hebrew questions, Arabic questions, pictures the engine has never seen and unambiguous injection probes.
- The placement runs proper. The guide's recommendation rests on reasoning and on per-part timings taken on this PC; the next step measures it inside FS1:
  - per user on the endpoint;
  - index and checks on the file server with the model on the endpoint;
  - everything on the file server.
- Revoke timing.
- A human check of the Hebrew and Arabic answers.
- The production pieces the guide lists as not built: the crawler (change journal), the live check by impersonation instead of the lab's test passwords, the client, and the audit log.

[`lab/`](lab/README.md) builds the test company (DC1 + FS1, 10 people, 8 shares, 12 traps, 378 documents including photos and scans) in one command, and the referee proves who can open what. `fileask/` is the engine; `eval/` is the experiment.

Private until Ahmad says otherwise.
