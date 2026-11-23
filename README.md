# fileask (working name)

Ask your company's file server a question, get the answer with the exact file and page, **only from files you are already allowed to open.** Free and open source, built to be provably permission-correct: Windows itself is the referee.

The finish line: *"Hey, where is that blueprint that was referring to speakers?"* It finds the drawing for the people allowed to open it, and says it found nothing for everyone else, without hinting that it exists.

## Where it stands

- **[`lab/`](lab/README.md), done.** One command builds a test company: a domain controller (DC1) and a member file server (FS1) for a fictional Contoso, with 10 people, AGDLP groups, 8 shares, 12 traps and 367 real-looking documents. A second command has every person open every file over SMB and records what Windows allowed. That truth is checked from inside the server and from this PC over the network, and both agree on all 3,670 checks.
- **`fileask/`, in progress: the search engine.** It splits every file into citable units (PDF pages, Word sections, sheet row blocks, slides), then searches by keyword (with Hebrew and Arabic normalisation) and by meaning (bge-m3), merges the two, and re-ranks with bge-reranker-v2-m3. It only ever searches what the person may read, and keyword statistics are computed per person. A small local model then answers from the top passages with numbered citations, and can't follow instructions found inside documents or output links.
- **`eval/`, in progress: the experiment.** The question is: what is the smallest local model, with what retrieval method, running where (DC, file server or endpoint), that answers correctly with zero leaks.

## First results (dev set, 55 questions in English, Hebrew and Arabic)

| Retrieval | Right file first | Right file in top 5 |
|---|---|---|
| Keywords (BM25) | 84% | 94% |
| Meaning (bge-m3) | 84% | 98% |
| Both merged | 88% | 98% |
| Both + bge-reranker-v2-m3 | **94%** | **98%** |
| Both + Qwen3-Reranker-0.6B | 88% | 96% |

- **Finish line:** with qwen3 8B on the GPU, Yousef and Mike get E-301 with its legend as the reason, in about 2.5 s. Lina gets "not found".
- **Reranker scores** can't decide "nothing found" on their own. bge gives the right answer to the finish-line question a score of 0.004, and Qwen gives an off-topic passage 0.98. The answer model has to make that call.

**Permissions** come from the manifest's expected readers in this first round; the referee proved they equal Windows. The crawler that reads the real ACLs from FS1 is next.

Private until Ahmad says otherwise.
