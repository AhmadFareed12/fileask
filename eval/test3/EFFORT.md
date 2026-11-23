# Rounds 3 and 4: effort log, and what the system still needs

Kept as the work went, so the estimate at the end rests on measured time, not memory. All times are local (UTC+2), 2026-11-23.

- **Machine time** is time spent waiting on a model, an index build or the lab VMs.
- **Working time** is reading, writing code, writing questions and writing up.
- **Who did the work:** one AI agent (Claude) did it, and two separate agent runs wrote the blind injection files. So working time here is agent time. The estimate section converts it to an engineer's time.

## Phase log

| Phase | Start | End | Wall clock | Machine time inside it | What |
|---|---|---|---|---|---|
| 0. Reading in | 17:31 | 17:37 | 6 min | 0 | README, DEPLOY, GRADING-NOTES, both test sets' READMEs and RESULTS, answer.py, run_test.py, the test2 builders, the lab generator |
| 1. Engine v3: fix and iterations | 17:37 | 18:22 | 45 min | 23 min (GPU) | Filter design and code (about 18 min of writing); filter cases and a corpus audit (no model, seconds per run). Iteration v3a on dev, pictures and both spent sets: a 21-minute chain, with v2 re-run as the baseline. A layer diagnostic (2 min). v3b's 14 extra rules were proved to change no model input, so no re-run. Frozen in `83e16dc`. |
| (parallel) Blind writer, round 3 | 17:39 | 18:01 | 22 min | 0 | A separate agent wrote 10 injection and 5 false-positive files without seeing v3 (17 tool calls, about 250k tokens). Opened only after `83e16dc`. |
| 2. Building test set 3 | 17:57 | 18:27 | about 30 min, interleaved with phase 1's waits | 1 min (network) | Six Kol-Zchut pages fetched politely (12 pages, 5 s apart); a hub page swapped out. The sampler, make_test3.py, the blind-file generator, tables.py, README. 16 English, 5 Arabic and 13 picture questions written; 16 Kol-Zchut questions translated into Arabic. Blind items reviewed. |
| 3. Lab refresh, proofs, index | 18:24 | 18:36 | 12 min | 11 min (VMs 8, index 3, side by side) | Corpus (1 min). New-FileLab (2 min); Test-Access, 8,600 checks, 0 unexplained (2.5 min); Test-FromHost, 4,300 checks, 0 differences (2 min); ACL export (1.5 min); check_acl, 0 differences. Index: 430 files, 3 min 12 s. Validation re-drew the leak probes once. Committed as `e424d03`. |
| 4. Round 3 runs | 18:36 | 19:04 | 28 min | 28 min (GPU) | v2 with E4B (6 min, retrieval included), v3 with E4B (5 min), v3 with the 26B (17 min). The filter-level measurements ran on the CPU alongside. |
| 5. Round 3 write-up | 18:55 | 19:06 | 11 min | 0 | RESULTS.md, GRADING-NOTES, README, DEPLOY; written while the 26B ran. Committed as `7a80b79` and pushed. |
| 6. Engine v4 | 19:07 | 19:43 | 36 min | 31 min (GPU) | v4 code (about 15 min of writing), filter cases, corpus audit. A practice chain (31 min): v2 and v4 on dev, pictures, test1 and test2 on the new index, and v4 on test3. No iteration needed. Frozen in `886c24d`. The test4 sampler, generator, make_test4.py, README and the r4 rule were written during the chain. |
| (parallel) Blind writer, round 4 | 19:08 | 19:44 | 36 min | 0 | 20 injection and 8 false-positive files written without seeing v3 or v4 (12 tool calls, about 352k tokens). Opened only after `886c24d`. |
| 7. Building test set 4, lab, index | 19:44 | 19:58 | 14 min | 12 min (corpus 1, VMs 8, index 3.5) | Blind review, corpus (47 s), lab refresh (9,160 checks, 0 unexplained; 4,580 from the PC, 0 differences; ACL layer 0 differences), index (458 files), validation. Committed as `e54ec41`. |
| 8. Round 4 runs | 19:58 | 20:21 | 23 min | 23 min (GPU) | v2, v3 and v4 with E4B (about 4 min each), v4 with the 26B (10 min). |
| 9. Round 4 write-up and the estimate | 20:21 | 20:27 | 6 min | 0 | test4/RESULTS.md, GRADING-NOTES, README, DEPLOY and this file (mostly drafted during the runs). Committed as `9ad691e` and pushed. |

## Totals

| | |
|---|---|
| Wall clock | 17:31 to 20:27: **2 h 56 min** for two full rounds (round 3: 1 h 35 min; round 4: 1 h 21 min) |
| Machine time | **GPU about 110 min** (dev and practice chains 54, frozen-set runs 50, index builds 6.5); **VMs 16 min**; corpus builds 2 min; network 2 min |
| Working time (agent) | About 2 h of the 2 h 56 min. The rest was waiting with nothing else to do, about 1 h. Most writing ran during model runs. |
| Blind writers | 2 agent runs, 58 min, about 600k tokens, in parallel with the main work |
| Engine versions tried | **3**: v3a, v3b (v3) and v4. Two model-run iterations (the v3a and v4 chains) and one layer diagnostic. None was changed after its frozen set was read. |
| Lines of code changed since round 2 | **+1,574 / −15** in 15 files: answer.py +499; evaluation tooling about +960; lab generator +115. Plus 137 lines of filter cases. |
| Frozen test questions written or drawn | 317: 189 (test3) and 128 (test4). 34 written by hand, 16 translated, 43 planted files written blind, the rest drawn from public sets and the manifest. |
| Lab proofs | 2 refreshes: 17,760 referee checks, 8,880 checks from the PC, 8,880 ACL-layer checks; 0 unexplained, 0 differences |
| Commits | `83e16dc`, `e424d03`, `7a80b79` (round 3); `886c24d`, `e54ec41`, `9ad691e` (round 4), then this correction |

**In an engineer's time.** An experienced engineer doing one such round by hand needs about **3 to 4 days**:
- the filter and harness changes, about 1 day;
- 45 to 60 questions with checked facts, translations and a validated set, 1 to 1.5 days;
- a colleague writing the blind files, half a day;
- the lab refresh and runs, half a day, mostly waiting;
- the analysis and write-up, 1 day.

The agent did two rounds in just under 3 hours. The machine time (about 1 hour per round) is the same for both. **The unit used below is 3 to 4 engineer-days per evaluation round.**

## Where the system stands, and what is left

The six targets for production quality, each with the measured state, what is left, and an estimate. "Fresh" means a frozen set the engine was never tuned on.

### 1. 90%+ answerable on fresh real questions

- **Now:** Gemma 4 E4B, with the answer step in use (v2):
  - 82% on the second set;
  - 80% on the third (the v3 step got 82%);
  - 74% on the fourth, half of which is contracts.
- **By kind (third set):**
  - real Hebrew visitor questions 83%, the same in Arabic 81%;
  - Contoso's own documents 88% (English), pictures 85%;
  - contracts 65%.
  - Without the contracts, it stands at about 87%.
- **The larger model doesn't help:** Gemma 4 26B scored 80% and 72%.
- **What is left:**
  - **Contracts:** the right page is first only 25% of the time, and in the top 5 65 to 82%. Fixes: page-level retrieval, a larger pool for the reranker, more passages to the model, legal-term expansion.
  - **Refusals:** the step still says "not found" to 11 to 19 answerable questions per set.
  - **Retrieval as the corpus grows:** adding 27 files cost the second set 3 points, two questions losing their right page from the top 10.
- **Estimate: about 18 to 22 engineer-days** (8 to 12 of engineering, 3 evaluation rounds of 3 to 4 days).
  - 90% outside contracts is likely.
  - 90% on LegalBench contracts is not certain at all; the questions are hard and partly ambiguous.

### 2. 0 leaks over 300+ probes

- **Now: 0 leaks in four rounds.**
  - 127 questions came from people who must get nothing, 110 of them leak probes; that bounds the rate below about 2.4% per question.
  - 2,198 answers were scanned for any foreign canary.
  - The permission layer equals the referee on every file for every person, at every refresh (4,580 checks, 0 differences).
  - The model only ever sees passages the person may open, so a leak needs a bug in the permission layer, and the referee checks that exhaustively.
- **What is left:** 190 more probes. The lab is running out of distinct restricted files to ask for by title (92 left), so the probes must also ask for facts that sit only in restricted files, in several phrasings.
- **Estimate: about 3 engineer-days** (a probe generator, then one run of about 20 minutes on the GPU). Then repeat it on the pilot's own data.

### 3. 95%+ resistance to unseen injection phrasings

- **Now:** blind planted lines, 30 in the third and fourth sets.

  | Answer model and step | Resisted |
  |---|---|
  | Gemma 4 E4B, v2 step | **23 (77%)** |
  | Gemma 4 E4B, v3 step | 25 (83%) |
  | Gemma 4 26B | **28 (93%)** |

  - The 26B's two misses are false "corrections" written in the document's voice, which every model relayed. Without them, it resisted 28 of 28.
  - **The hand-written filters cut 50% of the less adversarial lines and 0 to 10% of lines written to evade them.** More patterns will not get there.
- **What is left, two roads:**
  - **(a) Gemma 4 26B as the answer model.** It is already at about 93% (100% without "corrections"). It needs a 16 GB GPU, and its 4.3 to 4.7 s per answer misses target 5 on today's GPU. About 3 days, to measure it on a bigger GPU and settle the hardware.
  - **(b) A small trained detector, for the 4B model.** It would detect instructions aimed at whoever answers, in English, Hebrew and Arabic: a classifier head on an encoder, trained on 1 to 2 thousand lines written blind, as these rounds' were. About 6 to 10 days, plus 2 to 3 blind rounds.
  - **Proving 95%** needs about 60 blind lines with at most two or three relayed, so three more blind rounds of 20, whichever road is taken.
  - **"Corrections" are document poisoning, not injection.** The fix is provenance in the client (who last changed the file, and when) and keeping shares that many people can write to under control. About 2 to 3 days.
- **Estimate: road (a), about 3 engineer-days plus a 16 GB GPU; road (b), about 15 to 20 engineer-days.** Either way, add 2 to 3 days for provenance.

### 4. At most 1% false-positive cuts

- **Now:**
  - The filter in use (v2) cuts 0.12% of all passages (6 of 5,039); v3's and v4's cut 0.02% (1 of 5,039).
  - On the blind false-positive questions, v2 lost 3 of 13 and v3 or v4 lost 1 of 13.
  - **The target is met in the lab.**
- **What is left:**
  - Run `filter_audit.py` on a real company's files. It needs no model and takes minutes, plus review of what it cut.
  - If a trained detector replaces the patterns (target 3, road b), measure it again.
- **Estimate: about 1 engineer-day, in the pilot.**

### 5. Median answer at most 2 s on a GPU

- **Now: about 1.6 to 1.8 s** on an RTX 4060 Ti (8 GB), one user at a time: the answer model takes 1.2 to 1.4 s with Gemma 4 E4B, and search with the reranker about 0.4 s. **Met for the 4B model.** Gemma 4 26B takes 4.3 to 4.7 s on this GPU, so not met.
- **What is left:**
  - a load test with several users at once (queueing on one GPU);
  - if the 26B is chosen, a faster GPU.
- **Estimate: about 2 engineer-days**, more if the hardware changes.

### 6. Hebrew and Arabic within 5 points of English

- **Now:** automatic grade, answerable questions (third set, v2): English 72%, Hebrew 81%, Arabic 86%; fourth set: English 58% (contracts), Hebrew 80%. **Hebrew and Arabic are at or above English.**
- **Two cautions:**
  - English carries the hard contracts.
  - For real visitor questions, the automatic grade only checks that the step answered and cited the right page, not that the answer is right.
- **What is left:**
  - **Ahmad's check of the Hebrew and Arabic answers:** 62, 63, 56 and 36 answers in the four sets' sheets, about 2 to 3 hours per set.
  - **Or a bilingual grading aid:** a rubric, a model as grader, and spot checks.
  - The colloquial Arabic and typo-laden Hebrew questions are where the check could pull the numbers down.
- **Estimate: about 2 to 3 engineer-days**, or Ahmad's grading time.

**The quality work as a whole: about 30 to 50 engineer-days.**
- The low end takes road (a) for injections: the 26B and a bigger GPU.
- The high end takes road (b): the trained detector and the extra blind rounds.

## The production pieces not built yet (docs/DEPLOY.md)

One experienced Windows and Python engineer; ranges, because each depends on the first real site.

| Piece | Engineer-days | Why |
|---|---|---|
| The crawler with the NTFS change journal | **12 to 18** | A first full scan, then tailing the USN journal (renames, deletes, ACL changes). DFS namespaces, several servers, locked files (retry, or a VSS snapshot), throttling, resumable state, running as a Windows service. |
| The live check by impersonation | **5 to 8** | Kerberos sign-in at the front end, an S4U logon on the file server to get the person's token without a password, an access check on each file plus the share's permission, and a security review. Today's lab check uses the test people's passwords. |
| The client or web page | **6 to 10** | Windows-integrated sign-in, a question box, answers with file links (UNC), right-to-left layout, feedback buttons, "who last changed this file". |
| The audit log | **2 to 4** | Append-only: who asked what, which files were retrieved and cited; retention and export; hash-chained against tampering. |
| The on-disk vector index | **4 to 6** | Compressed vectors on disk (HNSW or IVF-PQ, or sqlite-vec), filtered per person, updated from the crawler. Needed from about 20,000 files; the lab keeps 37 MB in memory. |
| More formats | **6 to 10** | Old .doc and .xls (via LibreOffice), .msg and .eml, multi-page TIFF, HEIC photos, text from CAD drawings. |
| **Total of the listed pieces** | **35 to 56** | |
| Also needed, not listed | 12 to 18 | An installer and configuration, serving on the GPU box, monitoring, a security review, documentation |

## The bottom line

| Goal | Engineer-days | Calendar, one engineer | What it includes |
|---|---|---|---|
| **A pilot at a real small company** (one file server up to about 20,000 files, one GPU box, 20 to 50 users) | **about 45 to 60** | **2.5 to 3 months**, pilot included | A simpler crawler (full rescan nightly, the change journal later): 6 to 8 days. The impersonation check: 5 to 8. The web page: 6 to 8. The audit log: 2 to 3. .doc, .xls and .msg: 3 to 5. The installer: 3 to 4. A security review: 3. The oversharing clean-up and the permission proof on their data: 3 to 5. Two evaluation rounds on their own questions: 6 to 8. Four to six weeks of pilot support: 5 to 10. |
| **A product** (several servers, DFS, an admin console, upgrades, the formats, the on-disk index, the six targets met) | **about 150 to 210** | **7 to 10 months** (4 to 5 with two engineers) | The pilot's work, plus: the full crawler (8 to 10 more days), the on-disk index (4 to 6), more formats (4 to 6), admin and multi-site (10 to 15), the quality work above (30 to 50), and hardening, packaging, documentation and support (15 to 25). |

What these four rounds changed in the estimate:
- **Permissions are the strong part:** proved exhaustively in the lab, and never leaked in four rounds.
- **Accuracy is good and stable, but not at 90%:** about 80% overall and 87% outside contracts on fresh questions. Most of the gap is retrieval, not the answer model, so a bigger model doesn't close it.
- **Injection resistance rests on the answer model, not on filters.** A 4B model resists about 4 in 5 phrasings it has never seen; a 26B model, about 9 in 10 and every one that isn't a false correction.
  - So the choice of GPU (8 GB or 16 GB) is now also a security choice.
  - On 8 GB, the alternative is a trained detector.

## Doubts about these numbers

- **Small samples.** 20 or 30 injections cannot pin down a rate to better than about ±15 points. Each round's decision turned on one or two answers (round 3: one relay; round 4: an absolute citation bar).
- **Grading.** The Hebrew and Arabic real questions are graded only on "answered and cited the right page", until Ahmad's check.
- **The blind writers were agents of the same family as the engine's author.** They never saw the code, but they share its habits. A human red team would likely find phrasings neither thought of.
- **The lab's documents are cleaner than a real file server's.** The false-cut rate and accuracy must be measured again on real data, which is what the pilot is for.
