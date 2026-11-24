# The new employee: finding things the old way

**The "before" half of the demo.** How long does it take a new employee to find something on the file server **without** the tool? An AI agent plays the new person. The method, the tasks, the grading key and the time model below were committed before the run, and each task was run once.

## How it works

- **The agent is a new employee in their first week.** It is told who it is (the person's job and department), given one request, and nothing else: no file list, no index, no hints.
- **It has only File Explorer,** through one command, [`ex`](ex) ([`explore.py`](explore.py)):
  - `open` a folder;
  - `search` a folder by name, as Explorer's search box does in a network folder: names only, not what's inside files;
  - `view` a file: a page's text, or, for a picture, a scan or a drawing, the image itself, which it looks at;
  - `find` words inside a file, as Ctrl+F does in the viewer (a scan or a picture has no text to find);
  - `found`, with the file and the answer, or `giveup`.
- **It sees the file server as that person.**
  - This PC opens `\\FS1` over SMB with the person's own credentials: a network-only logon, as in [`fileask/live.py`](../../fileask/live.py).
  - A folder they may not open answers "Access is denied", and Access-Based Enumeration hides what it hides.
- **Everything it does is logged** in `runs/<task>/actions.jsonl`. The agent's transcript is checked afterwards: any command other than `ex`, or any file read other than the pictures `ex` showed it, voids the run.
- **The budget is 60 actions or 20 minutes of a person's time, whichever comes first.** After that, a real person would stop and ask someone.

## The tasks

[`tasks.json`](tasks.json): six requests, each made to one person. The questions are the ones the tool is asked in the demo.

| Task | Person | Request | Why it's here |
|---|---|---|---|
| T1 | Yousef, project manager | "Where is that blueprint that was referring to speakers?" | the drawing's name doesn't say "speaker" |
| T2 | Mike, site engineer (contractor) | "Is there a picture of the horn speakers?" | a photo: no words in it to search |
| T3 | Yousef | "Where is the drawing of the CCTV camera layout?" | the drawing exists only as a scan |
| T4 | Hana, account manager | "מה הסכום הכולל בהצעת המחיר למחלבת כנרת?" (the total of the Kinneret dairy quote) | Hebrew; the file's name says what it is |
| T5 | Lina, intern | "Can I fly business class? What does the travel policy say?" | the policy's name says what it is: the old way should do well |
| T6 | Lina | "Where is that blueprint that was referring to speakers?" | she may not open it: the right outcome is to give up |

T4 and T5 are where the old way should do well: they are in the set on purpose. [`targets.json`](targets.json) is the grading key: the right file for each task, and the figure for T4.

## The time a person would need

**An agent's clock is not a person's.** It reads a folder in a second and never tires, but it can't take in a screen at a glance either. So the time is not the agent's. Each action is costed as a person's, with the **Keystroke-Level Model** (Card, Moran and Newell, 1980), a standard way to estimate how long a task takes a skilled person at a computer.

The model's operators:

| Operator | Seconds | What |
|---|---|---|
| M | 1.35 | deciding the next step |
| P | 1.10 | pointing with the mouse |
| B | 0.10 | pressing or releasing a mouse button (a double-click is 4 B) |
| K | 0.28 | one keystroke, an average typist |
| H | 0.40 | moving a hand between the mouse and the keyboard |

Three things the model doesn't cover are fixed here as assumptions:
- **Looking at a list:** 0.25 s per name, one eye fixation each.
- **Opening a file and telling what it is:** 2 s for the viewer to open, then a 6 s glance.
- **Reading a page closely, for the answer:** 238 words a minute (Brysbaert, 2019, average silent reading of non-fiction).

**Each action:**

| Action | A person's time |
|---|---|
| Open a folder | M + P + double-click + the network's time (measured) + 0.25 s for each name listed |
| Search | M + P + click + H + a keystroke per character and Enter + the search's time (measured) + 0.25 s for each result listed |
| Open a file | M + P + double-click + 2 s + a 6 s glance |
| Another page of the same file | M + K + a 6 s glance |
| Find in a file (Ctrl+F) | opening it, if it isn't open + M + 2 K + a keystroke per character and Enter + 0.5 s + a 6 s glance where it lands |
| Found (a figure or a rule) | M + reading the page with the answer, at 238 words a minute |

**A brisk estimate** is reported beside it: the same actions with 0.15 s per name, 1 s to open, a 3 s glance and 400 words a minute.

**What the model leaves out, on purpose:** hesitation, misclicks, a wrong turn remembered, reading a page twice. Those make a real new person slower, so the estimate leans in the old way's favour.

## After: the tool

The same six questions are asked of the tool, as the same people, and timed (`after.py`).

## Results

`RESULTS.md`, written after the run.
