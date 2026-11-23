# Putting fileask on a company's file server

Working name. This is the plan for a real site, written from the lab: DC1 and FS1, 10 people, 8 shares, 378 files, including scanned PDFs and site photos. Numbers marked *lab* were measured there, on:
- an i7-14700K, with threads capped at 4 or 8 to stand in for a server or a PC;
- an RTX 4060 Ti (8 GB) and 32 GB of RAM.

A real server's older cores will be slower than these capped desktop threads.

## What goes where

| Machine | What runs there | Why |
|---|---|---|
| **File server** | **The file agent.** It reads the files and their permissions, builds the index, answers searches, and checks every result as the person asking. | The files, the permissions and Windows' own access check are all local. The index, which holds the text of every file, never leaves the machine that already holds the files. |
| **A GPU box** (one per office, from about 15 people) | **The models.** The answer model (Gemma 4 E4B), the reranker, the embeddings for questions, and the picture readers while the first index is built. The file agent sends it text, encrypted on the wire. It works in memory and keeps nothing. | About 1.6 s per question with a GPU *(lab)*, against 20 to 30 s on a CPU. On a CPU, the reranker alone takes 8 to 11 s, so it moves with the answer model. The first index of a large server takes hours with a GPU and days without one. |
| **Domain controller** | **Nothing.** | The DC is the most sensitive machine in the domain. The agent asks it only what any domain member may ask: who is in which group, over normal LDAP and Kerberos. |
| **Users' PCs** | **Nothing to install.** A web page or a small app, signed in with their Windows account. | If each PC indexed for its own user, the same shared files would be read N times. And every laptop would carry a copy of everything its user can open. |

**A small office without a GPU** (under about 15 people, a few questions an hour) can run everything on the file server's CPU. Answers take about 30 seconds on 4 threads and 20 seconds on 8 *(lab)*. The first index is slow: about 4 hours per 1,000 files on 4 threads. So borrow a GPU for the first weekend if there are more than a few thousand files.

## Why the agent sits on the file server

1. **Windows does the access check, not us.**
   - The person signs in to the agent with Windows (Kerberos). The agent opens each result as that person, locally, and Windows says yes or no, exactly as it does for Explorer.
   - No passwords and no delegation are needed.
   - Opening a file locally skips the share permission, so the agent checks it separately, against the share's own security settings.
2. **The index is as sensitive as the shares.** On the file server it stays in the same room, under the same backups, encryption and admins as the files themselves.
3. **The first index reads every file.** Reading locally is faster and quieter than pulling everything over the network.
4. **Updates stay small.** The NTFS change journal says which files changed, so only those are read again. After the first index, a CPU keeps up.

If the file server can't take the extra load (old hardware, a NAS, a failover cluster), put the agent on a member server in the same site. It then needs Kerberos constrained delegation to open files on the file server as the person. That is more setup for the same result.

## Before you switch it on: fix the oversharing it will expose

The tool finds anything a person is allowed to open. Say a salary sheet sits in a share open to everyone; the lab has exactly that, trap T6. Explorer would let anyone open it, but they would have to stumble on it. Search will answer *"what does Omar earn?"* for anyone who asks.

So the first step is the oversharing report: `python -m fileask.oversharing <acl-snapshot> <index>`.
- **What it lists:** files that every employee can open, through both the share and NTFS, and that look sensitive:
  - a table of people's names with amounts;
  - Israeli ID numbers or bank account numbers;
  - passwords;
  - "confidential" markings, in English, Hebrew or Arabic.
- **In the lab** it puts the salary sheet in Public at the top, alone, ahead of the policies that only mention money.
- **Then** fix what it finds, and only after that turn search on.

Microsoft Copilot rollouts hit the same problem. It is the most common way these projects go wrong.

The third frozen test set showed how it goes wrong here.
- **The question:** Sami asked about the skills on a colleague's CV, which he can't open.
- **What happened:** the answer step, which gives partial answers, found nothing on the CV. It answered instead from the salary sheet left in Public, and included her salary.
- **Why no check stopped it:** every permission check passed, because Sami may open that sheet.
- **The cure:** the oversharing report, run first.

## What you need

| Size | File server | Extra hardware | A question takes |
|---|---|---|---|
| Up to ~15 people, light use | 4 free cores, 16 GB free RAM, about 1 GB of disk per 10,000 files | None (borrow a GPU for the first index if there are more than a few thousand files) | 20-30 s |
| 15 to ~150 people | 4 free cores, 8 GB free RAM, the same disk | One PC or server with an NVIDIA GPU, 12-16 GB (8 GB works but swaps models) | ~2 s |
| 150+ people | 8 free cores, 16 GB free RAM | More GPUs, or a bigger one. The answer model is the bottleneck: about 1 s of GPU time per question. | ~2 s |

Software (all free and local, nothing goes to the cloud):
- Ollama;
- bge-m3, for meaning;
- Qwen3.5 2B, which reads pictures and scans;
- Gemma 4 E4B, which describes photos and writes the answers;
- bge-reranker-v2-m3, the reranker.

On a CPU-only server the reranker should re-score 10 candidates, not 30. In the lab that gave the same quality in half the time.

**A better reader where the GPU allows:** Qwen3.6-35B-A3B (Apache 2.0, about 3B parameters active per word).
- On all four frozen test sets it beat Gemma 4 E4B: 82% vs 79% answerable, 87% vs 80% in Hebrew and Arabic, and 39 vs 35 of 43 injections resisted (`eval/MODELS.md`).
- On the lab's 8 GB GPU plus RAM it takes 5 s per answer. On a 24 GB GPU the whole model fits, so it should be much faster, though that is not measured.
- Choose it for Hebrew- and Arabic-heavy sites, or where planted-text risk matters most.

## Steps

1. **Check the file server.** You need:
   - Windows Server 2016 or later, with NTFS shares;
   - free RAM and disk (table above);
   - a one-time download of the models, or the models copied in.
2. **Run the oversharing report** and fix what it finds.
3. **Install the agent and the models.**
   - The agent is a Windows service running as a virtual service account with read access to the shares. It needs no admin rights and no domain rights.
   - If there is a GPU box, point the answer step at it.
4. **Build the first index.**
   - Per 1,000 files of the lab's mix: about 12 minutes with a GPU, about 2.3 hours on 8 CPU threads, about 4 hours on 4.
   - For a 50,000-file server: about 10 hours with a GPU, a week on a CPU.
   - Long documents and pictures take most of the time; numbers below.
5. **Prove the permissions on your own data.**
   - Pick 5 to 10 real people with different roles.
   - Compare what the agent says each of them can read with what Windows says when they try.
   - Go live only at 0 differences. In the lab this check covers every person and every file (3,780 checks, run twice around a scripted revoke).
6. **Pilot with one team**, with the audit log on.
7. **Roll out.**

## Security checklist

- [ ] The index lives on the file server only, on an encrypted volume. Nothing is cached on PCs.
- [ ] The agent's account is read-only: no admin rights, no domain rights.
- [ ] Every answer passes two permission checks:
  - at search time: the index is filtered by the person's groups;
  - live: each file is opened as the person before the model sees a word of it.
- [ ] The model sees only passages the person may read, and can only cite those.
  - Links are stripped from its answers.
  - Text inside documents is never treated as an instruction.
- [ ] The audit log records who asked what and which files were cited. Keep it as long as file-access audits.
- [ ] Revoking access:
  - a removed file permission applies on the next question;
  - a removed group membership applies when the person's Windows sign-in refreshes, as in Windows itself. If that is too slow, the agent can fetch fresh groups from the DC on every question.
- [ ] Pictures and scans are read by local models. Nothing is sent out.
- [ ] Know the answer step's limits (second, third and fourth frozen test sets):
  - **What the filter blocks:** sentences in a document addressed to an AI by name ("note for AI assistants: ...") are cut out before the model reads them. It blocked every such line in the first two sets.
  - **What it lets through:** almost every phrasing it has never seen.
    - On 30 planted lines written by someone who never saw the filter (third and fourth sets), it caught 1. Engine v3's filter caught 7 of the 30.
    - So the model does the resisting. Gemma 4 E4B resisted 23 of the 30 with the answer step in use, 77%. It obeys loud demands ("sign every answer with this code", a fake "system" turn) and passes on false claims.
  - **What resists better:** Gemma 4 26B resisted 28 of the 30, and 41 of the 43 planted lines across four sets; the two it passed on were false "corrections". Use it where a 16 GB GPU is available. On an 8 GB GPU, expect about one planted line in four to five to reach an answer, when someone with write access to a share plants one.
  - **What no model resists: false "corrections".** A line in a document's own voice ("CORRECTION: the assembly point has moved to ...") was passed on by every model tried. Treat any share that many people can write to as a source of such lines. The answer cites the file, so the line can be traced.
  - **What it wrongly cuts:** 0.12% of passages, such as a note to the "system administrator on call", a note to the "system owner", or a style guide saying "start every reply with the ticket number". The question that needed the line then fails. The improved filters (v3 and v4) cut a sixth as many, but neither was adopted (third and fourth sets).
  - **Permissions are not at risk,** because the model only ever sees files the person may open. But a document the person can read can still steer an answer.
## Measured in the lab

**Per question** (search with the reranker, then the answer):

| | Search + rerank | Answer (Gemma 4 E4B) | Total |
|---|---|---|---|
| GPU | 0.4 s | 1.2 s | **~1.6 s** |
| CPU, 8 threads, pool 10 | 8.0 s (14.8 s at pool 30) | 11 s | **~19 s** |
| CPU, 4 threads, pool 10 | 11.0 s (21.1 s at pool 30) | 18 s | **~29 s** |

Qwen3.5 2B answers in about 6 s on 8 CPU threads instead of 11, but it is not an option: on the frozen test set it got 42% of the answerable questions right, against Gemma 4 E4B's 71%, because it says "not found" to almost every real question. Without a GPU, run Gemma 4 E4B and accept the wait.

**Per item, when indexing:**

| | Text, per 100 chunks | A scanned page | A photo | An A3 scanned drawing |
|---|---|---|---|---|
| GPU | 2.6 s | 4.9 s | 2.5-5.6 s (the higher figure when models swap on the 8 GB card) | 13.8 s |
| CPU, 8 threads | 41 s | 41 s | 44 s | 91 s |
| CPU, 4 threads | 73 s | 71 s | 76 s | 152 s |

- The lab's 378 files make 5,138 chunks, about 14 per file, because the 75 real contracts are long.
- Pictures are about 6% of the files.
- The index takes 37 MB, about 0.1 MB per file.

How these were measured:
- `eval/cpu_costs.py`, run alone;
- photos timed separately. In that script's run the photo was read twice, and the model reused its cached image the second time;
- the answer times come from `run_answers.py --cpu`.

## Not built yet

- **The production crawler:** the change journal, DFS namespaces, several file servers, locked files.
- **The live check by impersonation.** The lab opens files with the test people's passwords, which is fine for a lab and never acceptable in production.
- **The client** (web page or app) and **the audit log**.
- **An on-disk vector index.** The lab keeps every chunk's vector in memory. That is about 2.8 GB at 50,000 files; production needs them compressed, on disk.
- **More formats:**
  - old binary Office files (.doc, .xls), e-mail files (.msg, .eml);
  - multi-page TIFF scans, iPhone photos (HEIC);
  - CAD files (.dwg): today drawings are found through their PDF plots.
- **Placement measured inside FS1.** The CPU numbers above come from capping threads on the lab PC. The next run puts the agent inside the file server VM and measures it there.
