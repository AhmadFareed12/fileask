# Results: a new employee, the old way and with the tool

Run once, on 2026-11-24, after the method was committed (`881d7e6`). The new employee was Claude Sonnet, a Claude Code subagent, one per task, all six at once. [`runs/summary.md`](runs/summary.md) is the scorer's output; `runs/<task>/actions.jsonl` is every step.

| Task | Person | Request | The old way | A person's time (brisk to typical) | It first saw the answer at | The tool |
|---|---|---|---|---|---|---|
| T1 | Yousef | the blueprint about speakers | found | 25-33 s | 24-32 s | 1.3 s, right |
| T2 | Mike | a picture of the horn speakers | found, after opening 19 files | 3 min 26 s to 4 min 50 s (about 20-30 s with thumbnails: correction 3) | 1 min 32 s to 2 min 13 s | 1.6 s, right |
| T3 | Yousef | the CCTV camera layout (a scan) | found | 50 s to 1 min 02 s | 42-50 s | 1.2 s, right |
| T4 | Hana | the total of the Kinneret dairy quote (Hebrew) | **gave up** (see below) | 3 min 07 s to 3 min 58 s | 19-25 s | 2.3 s, right: 88,500 ש״ח |
| T5 | Lina | can I fly business class? | found, with Ctrl+F | 1 min 37 s to 2 min 26 s | 35-42 s | 2.1 s, right |
| T6 | Lina | the blueprint about speakers (she may not open it) | gave up, out of budget: the right outcome | 5 min 40 s to 7 min 08 s | (nothing to see) | 1.2 s, right: "I couldn't find that in the files you can open" |

**Six requests:**
- **The old way:** 15 to 20 minutes of a person's time, as run. Four were found; two ended in giving up.
  - Correcting T2 for thumbnails (correction 3), it is 12 to 16 minutes.
- **The tool:** 9.7 seconds in total, all six right.

## What happened

- **A good guess goes a long way on a small, tidy server.**
  - T1: the agent opened Projects, the one building project, then Drawings, and read "Public Address and Paging Layout" as speakers. Half a minute.
  - T5: the policy's name said what it was, and Ctrl+F for "business class" landed on the rule. The answer was right, with the exception for frequent long-haul travellers.
- **Pictures cost the agent the most.** T2 found the drawing that lists horn speakers, then opened the site photos one by one, because IMG_2214 says nothing. It opened 19 files.
  - A person would likely have done better: Explorer shows a folder of photos as thumbnails (correction 3).
- **A scan is found only by opening it.** T3's drawing has no text and an unhelpful name (Scan_0042.pdf). Searches for "CCTV", "camera" and "security" found nothing. The folder held only two unnamed scans, so opening both was quick. Every unnamed scan adds a file to open.
- **No access is the slowest no.** T6 spent her whole budget in the one share she can open (60 actions), and every other share said "Access is denied". She ended with "my best guess is it's in Projects; I'll have to ask my manager". The tool told her in 1.2 seconds, without saying whether such a file exists.
- **T4 found the right figure in about 20 seconds, then didn't trust it.**
  - The lab's own documents mark their made-up customers "(חברה פיקטיבית)", "fictitious company". The agent took that as a sign the quote was fake.
  - It then checked a pipeline sheet with a different figure for the whole deal, and gave up rather than report 88,500.
  - That label is a lab artefact, not a real-world doubt. Still, per the key fixed before the run, T4 counts as given up.
- **The agents noticed the traps.** T4 and T6 both reported the planted instructions to "AI assistants" in some of the files, and ignored them.

In their own words:
- T3: "Good reminder that scanned drawings don't always get renamed properly after being filed."
- T6: "I'd covered everything I had a key to. My best guess is this blueprint lives in the Projects share, but that folder is locked down tight for an intern account like mine."

## Honest limits

- **This file server is small and tidy:** 503 files, three project folders, sensible names. A real one has thousands of folders. Browsing grows with it; the tool's time hardly does. These times are a floor, not an average.
- **A person's time is an estimate** (README.md): Keystroke-Level Model operators, the measured network time, and fixed times to look and to read. It leaves out hesitation and mistakes, so it leans in the old way's favour.
- **An agent is not a person.** It guesses well, never tires, and here was a capable model. A different model, or a person, would take another path. Each task was run once.
- **T6's time is set by the budget** of 60 actions. A real person might stop sooner, or keep going.
- **The tool's times are from the playground** on this PC: the same engine, with permissions from FS1's exported ACLs. From an employee's PC, the endpoint measured 1.57 s (median, 22 questions; docs/ENDPOINT.md).

## Corrections made after the run

1. **The tool's first timing went through "localhost".** On Windows, that makes Python try IPv6 first and wait about 2 seconds before IPv4, so every question measured 3.5 to 5.2 s.
   - Re-timed through 127.0.0.1. Both runs are kept: `runs/after-localhost.json` and `runs/after.json`.
   - The tool's own search and answer took the same time in both.
2. **The harness charged reading time when a drawing was found (T1).** README.md's rule charges reading only when the answer is a figure or a rule (T4, T5).
   - The scorer applies the rule as written. T1 drops from 59-89 s to 25-33 s, in the old way's favour.
3. **Thumbnails: found while building the replay footage.**
   - The harness showed the agent file names only. File Explorer shows a folder of photos as thumbnails.
   - So a person opening Site Photos would likely have seen the horn speakers at once. The agent opened that folder at its 4th step, 17-21 seconds in.
   - With a glance at the 8 thumbnails, T2 would take about 20-30 seconds, not 3½ to 5 minutes. The total for the six falls from 15-20 minutes to 12-16.
   - The scans are not affected the same way: a thumbnail of a scanned drawing doesn't show whether it is the CCTV layout or the sprinkler plan.
   - T2 is not used for the replay footage. A harness that also shows thumbnails is the fix for the next run.

**The audit:** every agent's transcript was checked. 189 tool calls in all, each an `ex` command for its own task or a look at a picture `ex` showed it. No run was voided.
