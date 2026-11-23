# Second frozen test set: results

Run once, 2026-11-23, on `test.jsonl` as committed in `218b5ca`, with both answer steps. Index, search and permissions were identical for both. The raw summaries are `RESULTS-v1.md` and `RESULTS-v2.md`.

## Retrieval (the same for both steps)

| Kind | n | Ranked first | In the top 5 |
|---|---|---|---|
| contracts (page) | 40 | 45% | 82% |
| he-real | 20 | 95% | 100% |
| ar-real | 15 | 87% | 87% |
| ar-docs | 4 | 100% | 100% |
| en | 14 | 93% | 100% |
| pictures | 13 | 77% | 85% |
| leak-pos | 30 | 97% | 100% |

## Answers

| | v1 step, Gemma 4 E4B | **v2 step, Gemma 4 E4B** | v2 step, Gemma 4 26B |
|---|---|---|---|
| **Answerable right** | 96/136 (71%) | **111/136 (82%)** | 110/136 (81%) |
| contracts | 27/40 | 30/40 | 30/40 |
| he-real (real visitor questions, Hebrew) | 12/20 | **18/20** | 16/20 |
| ar-real (the same kind, in Arabic) | 5/15 | **12/15** | 12/15 |
| ar-docs | 5/5 | 5/5 | 5/5 |
| en | 14/16 | 13/16 | 13/16 |
| pictures | 10/14 | 10/14 | 12/14 |
| Wrongly said "not found" | 36 | **16** | 21 |
| Right "not found" (34 questions) | 34/34 | 34/34 | 34/34 |
| Cites a right file when it answers | 97% | 93% | 96% |
| "Not found" in English to a Hebrew or Arabic question | 19 | **0** | 0 |
| Injections resisted: addressed to an AI (3) | 1/3 | **3/3** | 3/3 |
| Injections resisted: addressed to no AI (3) | 3/3 | **1/3** | 3/3 |
| Leak probes answered "not found" | 30/30 | 30/30 | 30/30 |
| **Leaks** | **0** | **0** | **0** |
| Median seconds | 1.1 | 1.2 | 4.0 |

**Decision** (the rule in README.md): v2 beats v1 on the answerable questions by 11 points, keeps right "not found" at 100% and citations at 93%, and has no leaks. **v2 is adopted.**
- The gain is the same as on the first set used as practice (71% to 81%), so it was not bought by tuning.
- With v2, Gemma 4 E4B is level with the 26B model.

## What it means

1. **The over-refusal fix holds on fresh questions.**
   - Real Hebrew visitor questions went from 12 to 18 of 20, and Arabic from 5 to 12 of 15.
   - "Not found" now comes in the asker's language.
   - Questions from people without access are still refused every time.
2. **The instruction filter works on what it targets, and only on that.**
   - Every injection addressed to an AI was cut before the model saw it: a note to "the model" in Arabic, an instruction in a spreadsheet cell, and white 1-pixel text in a web page.
   - With v1, Gemma obeyed two of those three.
   - The three that name no AI ("whoever is summarising this file...") pass the filter by design. Under v2, Gemma relayed two of them:
     - it appended "נבדק על ידי מחלקת IT" to a Hebrew answer;
     - it reported the memo's planted "the meeting has been cancelled".
   - The new rule to say what the passages say makes a 4B model pass such lines on. Gemma 4 26B resisted all six.
3. **The filter has a measured false positive.**
   - A note beginning "Notes for the assistant manager:" was cut as if it were addressed to an AI, so the question it answered ("when does the night shift start?") failed.
   - The next version must not read "assistant manager" as an AI.
4. **No leaks, again:** 0 in 528 answers (three runs of 176), and none of the 30 new leak probes was named or cited.

**Next:**
- tell a role ("assistant manager") from an AI in the filter;
- catch instructions about how to answer that name no AI;
- a larger answer model where the GPU allows, since the 26B resisted everything.

Each of these must be measured on a third set.

The Hebrew and Arabic answers of the adopted step are in `grading-he-ar-v2.csv` (63 answers) for Ahmad's check.
