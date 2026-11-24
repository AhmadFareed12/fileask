# fileask: try the prototype

Ask a company's file server a question in English, Hebrew or Arabic, and get the answer with the file and page, **only from files you are allowed to open.** Everything runs locally: no cloud, no API keys.

There are three ways in. Each one builds on the one before.

| | What you get | Needs | Time |
|---|---|---|---|
| **A. Quick** | The test company's ~500 documents, the search and the answers, in a web page. Ask as any of its 10 people. Permissions come from the manifest (who each file was meant for). | Windows 10/11, Git, Python 3.11+, Ollama, LibreOffice, ~25 GB of disk. An NVIDIA GPU with 8 GB is recommended. | 30–60 min, mostly downloads |
| **B. The lab** | Plus a real Windows domain: a domain controller, a file server and the shares with their permissions and traps. Windows itself proves who can open what, and the playground switches to FS1's real permissions. | Plus Hyper-V, your account in Hyper-V Administrators (no admin rights needed), the Windows Server 2025 evaluation ISO, 32 GB of RAM | Plus about 45 min, one command |
| **C. The endpoint** | Plus an employee PC in the domain, and the "Ask Contoso" app signed in with the person's own Windows account. The search agent runs on the file server and checks access as that person. | Plus about 4 GB more RAM | Plus about 15 min to build the PC once, then one command |

## A. Quick, no VMs

1. **Install** these four, with their defaults:
   - [Git](https://git-scm.com/download/win);
   - [Python](https://www.python.org/downloads/): tick "Add to PATH";
   - [Ollama](https://ollama.com/download): start it once;
   - [LibreOffice](https://www.libreoffice.org/download/).
2. **Get the code,** in PowerShell:
   ```powershell
   git clone https://github.com/AhmadFareed12/fileask.git
   cd fileask
   ```
3. **Set everything up:**
   ```powershell
   .\setup.ps1
   ```
   - It checks what you have, makes a Python environment and downloads the local models (bge-m3, Gemma 4 E4B, Qwen3.5 2B).
   - Then it builds Contoso's documents, from public sources plus its own generated files, and the search index.
   - Everything goes into the `data` folder inside the repo. To put it elsewhere, use `.\setup.ps1 -Cache D:\fileask-data` and set `FILEASK_CACHE` to that folder before the other commands (`setx FILEASK_CACHE D:\fileask-data` once, for good).
   - Add `-Big` for the better reader, Qwen3.6 35B (18 GB).
   - **If Windows says "running scripts is disabled on this system",** allow scripts for your account once, then run it again: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
4. **Play:**
   ```powershell
   .\play.ps1
   ```

Your browser opens the playground:
- **Pick people** on the left. Two people, side by side, is the best view.
- **Ask, or click an example:**
  - *"Where is that blueprint that was referring to speakers?"* as Yousef and as Lina;
  - *"What does Omar earn?"* as Lina, the oversharing trap;
  - the Hebrew and Arabic examples.
- **Switch on "show the pipeline"** to see exactly what the search handed the model.

**Without a GPU,** everything runs on the processor. It works, but building the index takes hours (pictures are read by a model) and answers take 20–30 seconds.

## B. The lab: Windows proves the permissions

First, download the [Windows Server 2025 evaluation](https://www.microsoft.com/evalcenter/download-windows-server-2025) ISO (English, 64-bit), and tell the lab where it is and where the VMs go. Both VMs together take about 40 GB.

```powershell
$env:FILELAB_ISO  = 'D:\iso\Windows_Server_2025_eval.iso'   # your download (its size and hash are not checked)
$env:FILELAB_ROOT = 'D:\fileask-lab'                        # the VMs' disks go in its vm folder (default C:\fileask-lab)
cd lab
.\New-FileLab.ps1                 # builds DC1 and FS1 from the ISO, the company, the shares, the documents; ends switched off at "ready"
.\Test-Access.ps1                 # the referee: every person opens every file over SMB; writes referee\truth.csv
.\tools\Export-AclSnapshot.ps1    # FS1's real permissions, for the engine
cd ..
.\play.ps1 -Live                  # the playground now uses FS1's permissions, and opens each result over SMB as the person
```

- The lab's passwords are random at every build and stay in DPAPI files under `C:\Lab\vm` (or `FILELAB_SECRETS`), readable only by your Windows account.
- [`lab/README.md`](lab/README.md) has the details: the people, the traps, and how it builds without admin rights.

## C. The endpoint: the app on an employee's PC

This is the real setup, in miniature:
- **The employee's PC** (CLIENT1, in the domain) runs only the "Ask Contoso" app.
- **The file server** (FS1) runs the search agent as a Windows service. It knows who is asking from their Windows sign-in, with no password typed, and opens each result as that person.
- **This PC plays the GPU box.** It connects out to the agent to run the models. Nothing listens on it.

```powershell
.\lab\New-Client.ps1                  # once: builds CLIENT1, about 15 minutes
.\endpoint.ps1                        # starts all three VMs and the agent, about 3.5 minutes; CLIENT1's screen opens
.\endpoint.ps1 -SignIn yousef.nasser  # in a second window: signs Yousef in on CLIENT1 and opens "Ask Contoso"
```

- **Ask away** in CLIENT1's window. Then press Enter in the first window: everything goes back to "ready".
- **Try Yousef, then Lina,** with the same question. Lina is the intern: she gets "I couldn't find that in the files you can open".
- **To sign in by hand,** get a password in your own window, then paste it into CLIENT1's window (Clipboard, Type clipboard text):
  ```powershell
  Import-Module .\lab\lib\FileLab.psm1 -DisableNameChecking
  (Get-LabPeople | Where-Object UserName -eq 'CONTOSO\lina.saleh').GetNetworkCredential().Password
  ```
- [`docs/ENDPOINT.md`](docs/ENDPOINT.md) has how it works, the tests, the timings and the screenshots.

## D. The demo: three employees at once

Three PCs side by side: Yousef, Mike and Lina, each signed in with their own account, each with a badge from Active Directory, asking the same question and getting what Windows lets them open. Then a new employee's search the old way, replayed in File Explorer with a clock, against the tool's 1-2 seconds.

```powershell
.\lab\New-Client.ps1 -Role CL2; .\lab\New-Client.ps1 -Role CL3   # once: CLIENT2 and CLIENT3, about 10 minutes each
.\demo.ps1                                                        # 6-8 minutes; Enter puts everything back
.\demo\replay.ps1 -Task T3                                        # the "before", on Yousef's PC
```

[`demo/DEMO.md`](demo/DEMO.md) is the run of show: the scenes, the questions, what to say, and how to record it.

## Use it from your own code

[`examples/ask_from_code.py`](examples/ask_from_code.py), shortened:

```python
from fileask.answer import answer
from fileask.config import INDEX
from fileask.search import Searcher
from run_retrieval import lab_files

files, readable = lab_files()                      # who may read what: FS1's ACLs, or the manifest
librarian = Searcher(str(INDEX), readable)         # words + meaning + reranker, only over what each person may read
passages = librarian.search('yousef.nasser', 'Where is the blueprint about speakers?', 'where', 'rerank-bge', k=5)
reply = answer('Where is the blueprint about speakers?', passages, 'gemma4:e4b-it-qat', 'where')
print(reply['answer'], [c['file'] for c in reply['cited']])
```

```powershell
python examples\ask_from_code.py "where is the blueprint about speakers?" lina.saleh
```

## Run the tests

```powershell
python eval\run_answers.py --models gemma4:e4b-it-qat --pipeline rerank-bge                 # the dev set (55 questions)
python eval\run_test.py --test eval\test2\test.jsonl --models gemma4:e4b-it-qat --tag mine   # a frozen test set
python -m fileask.oversharing $env:FILEASK_CACHE\acl-snapshot.json $env:FILEASK_CACHE\index-bge-m3   # after the lab: sensitive files everyone can open
```

## Where things are

| Path | What |
|---|---|
| `fileask/` | The engine: extraction, picture reading, the index, search, permissions, answers |
| `app/` and `play.ps1` | The playground |
| `agent/` and `endpoint.ps1` | The endpoint: the file agent, the Windows sign-in, the GPU worker, the app |
| `lab/` | The test company and the referee |
| `eval/` | The experiment: dev questions, four frozen test sets, model comparisons |
| `docs/DEPLOY.md` | Putting it on a real company's file server |
| `data/` | The data: documents, index, downloads, picture readings, the Python environment. Never committed. |

**Settings,** all optional, as environment variables:

| Variable | What | Default |
|---|---|---|
| `FILEASK_CACHE` | Where the data goes | `data` in the repo |
| `FILEASK_OLLAMA` | The Ollama server, for example a GPU box on the network | `http://localhost:11434` |
| `FILEASK_PYTHON` | The Python that runs the tools | the one `setup.ps1` made |
| `FILEASK_SOFFICE` | LibreOffice's `soffice.exe` | its usual install folder |
| `FILELAB_ISO` | The Windows Server 2025 evaluation ISO | in the lab folder's `iso` folder |
| `FILELAB_ROOT` | The lab's VMs | `C:\fileask-lab` |
| `FILELAB_SECRETS` | The lab's password files (DPAPI) | `C:\Lab\vm` |

## When something goes wrong

- **"Ollama is not running"**: start the Ollama app; `ollama list` should answer.
- **The first answer is slow:** the model loads into memory, which takes 10–40 seconds once.
- **GPU out of memory:** close other GPU programs. With 8 GB, use Gemma 4 E4B, not Qwen3.6.
- **Downloads fail (HTTP 429)** while building the documents: Wikimedia limits bursts. Run `setup.ps1` again; finished downloads are kept.
- **Hebrew or Arabic shows as boxes in the console:** run `$env:PYTHONIOENCODING = 'utf-8'` first. The web page is fine either way.
