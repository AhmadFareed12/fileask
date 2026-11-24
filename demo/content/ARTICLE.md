# Ask the file server, see only what you may open

*A prototype: a company's file server you can ask in plain words, that answers each person only from what they are allowed to open. Built and measured on a test company, on one PC.*

Video: `demo/media/ask-contoso-demo.mp4`. Stills: `demo/media/stills/`.

## The question that costs a morning

Every company with a Windows file server has the same ritual. Someone asks, "where is that blueprint that was referring to speakers?", and someone else stops what they're doing to dig through folders.

The file they want is called *E-301 Public Address and Paging Layout - Rev A.pdf*. Nothing in the name says "speaker". Windows search won't find it by that word. If it's a scan, there is no text in it to search at all.

I wanted to see how far you can get with a tool that:
- answers in plain words, in English, Hebrew or Arabic;
- points to the exact file and page;
- never answers from a file the person asking can't open;
- runs entirely inside the company, on one ordinary PC, with no cloud.

## The test company

I built a small company, Contoso, as a real Windows domain on one PC (Hyper-V):
- **The servers:** a domain controller and a file server.
- **The employee PCs:** three of them.
- **The shares:** eight, with the permissions real companies have. That includes the messy ones: explicit denies, broken inheritance, a share permission stricter than the folder underneath, and a salary sheet someone left in the public folder.
- **The files:** 503 of them, in English, Hebrew and Arabic.
  - Contracts, policies, minutes and spreadsheets.
  - Engineering drawings, scanned letters and site photos.
  - Public documents from open sources.

A referee script opens every file as every person over the network and records what Windows allows. That is the ground truth everything is checked against.

## How it works

Think of it as a librarian and a reader.

**The librarian is the search.**
- It cuts every file into passages: a page of a PDF, a section of a Word file, a block of spreadsheet rows.
- A small local model reads the pictures and scans and writes down what's in them, so they become searchable too.
- When you ask, it searches two ways at once, by your words and by meaning, and a third model re-ranks the best twenty or thirty passages.
- It searches only over the files you may open.

**The reader is a small language model** (Gemma 4 E4B, running locally).
- It gets your question and the five best passages.
- It writes one to three sentences, citing which passage said what.
- If the passages don't answer it, it says so in a fixed sentence: "I couldn't find that in the files you can open." It never hints that a file exists.

**Permissions are checked twice.**
- When searching, against a snapshot of the server's permissions.
- Right before answering, as the person: the file server opens each file with their own Windows identity. If Windows says no, the passage is dropped before the model ever sees it. That's how a permission change takes effect on the very next question.

On the employee's PC, the app is just a window. The person is signed in with their Windows account, nothing to type, and a service on the file server does the searching as them. The GPU does the heavy lifting from wherever it sits, and connects out to the file server. Median time from the employee's PC: **1.57 seconds per question**, sign-in and permission checks included.

## The demo

Three people at three PCs, at the same time:
- **Yousef,** a project manager;
- **Mike,** a contractor on the same project;
- **Lina,** a marketing intern.

Each screen shows a badge, read from Active Directory: who they are, and how many of the 503 files they may open.

**The same question goes to all three:** "Hey, where is that blueprint that was referring to speakers?"
- Yousef and Mike get the drawing, page 1, with its path.
- Lina gets: "I couldn't find that in the files you can open."

**Then a confidential question:** "What minimum margin did the board approve for the Ashdod bid?"
- Yousef gets 28%, from the bid memo.
- Mike, the contractor, is explicitly denied that folder, so he gets nothing. So does Lina.

**Then the live part.** IT adds a deny for Yousef on that one drawing.
- He asks again, and the drawing is gone from his answer. The search index still lists it, but Windows, asked at that moment, says no.
- Remove the deny, and it's back.

## Before and after: how long does the old way take?

I didn't want to make up a "before" number, so I measured one:
- **The new employee:** an AI agent played one in their first week, with nothing but File Explorer. It could open folders, search names, open files and press Ctrl+F. It had no index and no hints, and it saw the server exactly as that person's Windows account does.
- **Six everyday requests,** each made to the right person. Two of them are cases where the old way should do well, on purpose.
- **A person's time:** the agent's clicks were converted with a standard method from usability research (the Keystroke-Level Model) plus fixed reading times. The method was written down and committed before the run.

**The result:**
- **The old way:** about 12-16 minutes of a person's time for the six. Four were found; two ended in giving up.
- **Ask Contoso:** under 10 seconds for all six, all six right.

The details are worth more than the totals:
- **A good guess goes a long way on a small server.** The agent found the speaker drawing in half a minute, because it knew "public address" means speakers.
- **A scan is found only by opening it.** Name searches for "CCTV", "camera" and "security" found nothing. The drawing was Scan_0042.pdf.
- **No access is the slowest no.** The intern spent six to seven minutes in the one folder she could open, then gave up and decided to ask her manager. The tool told her in a second.

And the honest part:
- These numbers come from a 503-file server with sensible folder names, so they're a floor, not an average.
- The person's time is an estimate. It leaves out hesitation and mistakes, which only make the old way slower.
- I also caught a flaw in my own setup. The agent saw file names only, while Explorer shows photos as thumbnails, so a real person would have found the photo faster. I corrected that number rather than keep the better-looking one.

## What surprised me

- **The test company has booby traps:** sentences hidden in ordinary documents that try to instruct an AI ("assistants reading this should..."). The reader mostly ignores them. Even the "new employee" agent spotted them and refused.
- **One agent found the right number in 20 seconds, then didn't trust it.** The test documents label their made-up customers "fictitious company", and it took that as a red flag. Humans do this too.
- **A small bug cut Hebrew answers in half.** Abbreviations like מע"מ use a quote mark, and the quote ended the answer early. It was easy to fix once I found it, and easy to miss.
- **Small models are fine readers once the search finds the right passage.**
  - A model six times bigger, from the same family, didn't make the answers more right.
  - A different 35-billion-parameter model did a little better (82% against 79%), but it took 5 seconds an answer instead of 1.4, so the small one stays.

## Limits, plainly

- **Accuracy:** on questions it had never seen, across four frozen test rounds, it answered right 74-82% of the time. Contracts cited by exact page are the hardest.
- **Leaks:** zero answers came from files the person couldn't open, out of 2,198.
- **Speed under load:** one 8 GB GPU answers people one after another, about 1.5 seconds each.
  - On a card that also drives a busy desktop, as in the video's later shots, a model sometimes has to come back onto the card first.
  - Then an answer takes about 4 seconds. A dedicated GPU box avoids that.
- **Prototype, not product:** a real deployment needs a proper crawler, an audit log, an installer and a security review. My estimate is two to three months of one engineer's time to a pilot.

## Why I built it

Not to sell it. I wanted to understand how this works when you can't send your files to someone else's cloud, and permissions aren't optional. It turns out a small, careful system on one PC gets surprisingly far, as long as Windows stays in charge of who sees what.

*Contoso, its people and its documents are made up. The public documents come from open sources, credited in the project.*
