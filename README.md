# fileask (working name)

Ask your company's file server a question, get the answer with the exact file and page, **only from files you are already allowed to open.** Free and open source, built to be provably permission-correct: Windows itself is the referee.

**The finish line, reached in the lab (2026-11-23).** *"Hey, where is that blueprint that was referring to speakers?"*
- Yousef, Mike, Avi and Rachel are allowed to open the drawing. They get *"E-301 Public Address and Paging Layout - Rev A.pdf ... its legend defines ceiling loudspeakers and horn loudspeakers"*, with `\\FS1\Projects\PRJ-2052 Haifa Warehouse Fit-Out\Drawings\...`, page 1.
- Lina, Dana and Sami are not. They get *"I couldn't find that in the files you can open"*, with no hint that it exists.
- It works the same in Hebrew and Arabic.
- About one second per answer, with Gemma 4 E4B on an 8 GB GPU.

## How an answer is made

1. **Permissions from Windows.** Every file's access list, every share's permission, and each person's real login groups are read from the file server. They are evaluated the way Windows' access check does: in order, deny before allow, share and NTFS both, read rights only. Checked against the referee (`lab/`): 3,670 checks, 0 differences.
2. **Search, only over what the person may read.**
   - Keywords (BM25, with Hebrew and Arabic normalisation, statistics per person) and meaning (bge-m3), merged, then re-ranked by bge-reranker-v2-m3.
   - The index knows each file's kind (drawing, contract, invoice, minutes...), found from the document itself. People describe files that way.
3. **Live check.** Each result's file is opened over SMB as the person before anything reaches the model. Anything Windows refuses is dropped.
4. **A small local model answers** from the top 5 passages, numbered P1-P5.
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

## Next

- A frozen test set of about 200 questions, with LegalBench-RAG contracts, Kol-Zchut's real Hebrew questions, Arabic questions and unambiguous injection probes.
- The placement runs proper:
  - per user on the endpoint;
  - index and checks on the file server with the model on the endpoint;
  - everything on the file server.
- Revoke timing.
- A human check of the Hebrew and Arabic answers.

[`lab/`](lab/README.md) builds the test company (DC1 + FS1, 10 people, 8 shares, 12 traps, 367 documents) in one command, and the referee proves who can open what. `fileask/` is the engine; `eval/` is the experiment.

Private until Ahmad says otherwise.
