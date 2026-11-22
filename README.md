# fileask (working name)

Ask your company's file server a question, get the answer with the exact file and page, **only from files you are already allowed to open.** Free and open source, built to be provably permission-correct: Windows itself is the referee.

Status: **session 1 of 4 done: the test company and the referee.** No search tool yet.

- [`lab/`](lab/README.md): one command builds a Windows Server 2025 domain controller and file server for a fictional company (Contoso), with ten people, AGDLP groups, eight shares, ten permission traps and a few hundred real-looking documents. A second command makes every person open every file over SMB and writes down what Windows allowed: the truth the tool will be graded against.

Next: the tool (an indexer under a read-only account, permission-aware retrieval with a live Windows access check on the server), then the numbers (leaks, misses, revoke delay, Hebrew and Arabic), then the write-up.

Private until Ahmad says otherwise.
