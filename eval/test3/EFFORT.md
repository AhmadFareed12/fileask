# Round 3: effort log

Kept as the work went, so the estimate at the end rests on measured time, not memory. All times are local (UTC+2), 2026-11-23.

"Machine time" is time spent waiting on a model, an index build or the lab VMs. "Working time" is reading, writing code, writing questions and writing up. The work was done by one AI agent (Claude), so working time here is agent time; a human engineer would take longer on the writing and less on the waiting, and the estimate section converts accordingly.

## Phase log

| Phase | Start | End | Wall clock | Machine time inside it | Notes |
|---|---|---|---|---|---|
| 0. Reading in | 17:31 | 17:37 | 6 min | 0 | README, DEPLOY, GRADING-NOTES, both test sets' READMEs and RESULTS, answer.py, run_test.py, the test2 builders, the lab generator |
| 1. Engine v3: fix and iterations | 17:37 | 18:22 | 45 min | 23 min (GPU) | Filter design and code (about 18 min of writing). Filter cases and a corpus audit; no model needed, seconds per run. Iteration v3a on dev, pictures and both spent sets: a 21-minute chain on the GPU, with v2 re-run as the baseline. A layer diagnostic (2 min). v3b's 14 extra rules were proved to change no model input, so no re-run. Frozen in commit 83e16dc. |
| (parallel) Blind writer for the planted files | 17:39 | 18:01 | 22 min | 0 | A separate agent wrote the 10 injection files and 5 false-positive files without seeing v3 (17 tool calls, about 250k tokens). Its text was opened only after commit 83e16dc. |
| 2. Building the test set | 17:57 | 18:27 | about 30 min, interleaved with phase 1's waits | 1 min (network) | Six Kol-Zchut pages fetched politely (12 pages, 5 s apart, about 70 s); a hub page swapped out. The sampler, make_test3.py, the generator for the blind files, tables.py, README. 16 English, 5 Arabic and 13 picture questions written; 16 Kol-Zchut questions translated into Arabic. Blind items reviewed. Corpus rebuilt (47 s). |
| 3. Lab refresh, proofs, index rebuild | 18:24 | 18:36 | 12 min | 11 min (VMs 8, index 3, run side by side) | Corpus build (1 min). New-FileLab -From Documents (2 min); Test-Access, 8,600 checks, 58 planned surprises, 0 unexplained (2.5 min); Test-FromHost, 4,300 checks, 0 differences (2 min); Export-AclSnapshot (1.5 min); check_acl.py, 4,300 checks, 0 differences. Index: 430 files, 5,437 chunks, 3 min 12 s (embeddings 130 s). Validation found the leak probes reused a dev no-access file: re-drawn. Committed as e424d03. |
| 4. The runs | 18:36 | 19:04 | 28 min | 28 min (GPU) | v2 with Gemma 4 E4B: 6 min, retrieval for 189 questions included. v3 with E4B: 5 min; v3 with Gemma 4 26B: about 17 min (4 s per answer). The filter-level measurements (filter_items.py, filter_audit.py --with-test3) ran on the CPU alongside. |
