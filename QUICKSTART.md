# fileask: try the prototype

Ask a company's file server a question in English, Hebrew or Arabic, and get the answer with the file and page, **only from files you are allowed to open.** Everything runs locally: no cloud, no API keys.

There are three ways in. Each one builds on the one before.

| | What you get | Needs | Time |
|---|---|---|---|
| **A. Quick** | The test company's ~500 documents, the search and the answers, in a web page. Ask as any of its 10 people. Permissions come from the manifest (who each file was meant for). | Windows 10/11, Python 3.11+, Ollama, LibreOffice, ~20 GB of disk. An NVIDIA GPU with 8 GB is recommended. | 30–60 min, mostly downloads |
| **B. The lab** | Plus a real Windows domain: a domain controller, a file server and the shares with their permissions and traps. Windows itself proves who can open what, and the playground switches to FS1's real permissions. | Plus Hyper-V, your account in Hyper-V Administrators (no admin rights needed), the Windows Server 2025 evaluation ISO, 32 GB of RAM | Plus about 45 min, one command |
| **C. The endpoint** | Plus an employee PC in the domain, and the "Ask Contoso" app signed in with the person's own Windows account. The search agent runs on the file server and checks access as that person. | Plus about 4 GB more RAM | See `docs/ENDPOINT.md` |

## A. Quick, no VMs

1. **Install** these three, with their defaults:
   - [Python](https://www.python.org/downloads/): tick "Add to PATH";
   - [Ollama](https://ollama.com/download): start it once;
   - [LibreOffice](https://www.libreoffice.org/download/).
2. **Get the code:**
   ```powershell
   git clone https://github.com/AhmadFareed12/fileask.git
   cd fileask
   ```
3. **Set everything up:**
   ```powershell
   .\setup.ps1 -Cache D:\fileask-data
   ```
   It checks what you have. Then it makes a Python environment, downloads the local models (bge-m3, Gemma 4 E4B, Qwen3.5 2B), builds Contoso's documents from public sources and its own generated files, and builds the search index. Add `-Big` for the better reader, Qwen3.6 35B (18 GB).
4. **Play:**
   ```powershell
   $env:FILEASK_CACHE = 'D:\fileask-data'      # or once, for good: setx FILEASK_CACHE D:\fileask-data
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

```powershell
cd lab
.\New-FileLab.ps1                 # builds DC1 and FS1 from the ISO, the company, the shares, the documents; ends switched off at "ready"
.\Test-Access.ps1                 # the referee: every person opens every file over SMB; writes referee\truth.csv
.\tools\Export-AclSnapshot.ps1    # FS1's real permissions, for the engine
cd ..
.\play.ps1 -Live                  # the playground now uses FS1's permissions, and opens each result over SMB as the person
```

[`lab/README.md`](lab/README.md) has the details: the ISO path, the traps, and how it builds without admin rights.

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
| `lab/` | The test company and the referee |
| `eval/` | The experiment: dev questions, four frozen test sets, model comparisons |
| `docs/DEPLOY.md` | Putting it on a real company's file server |
| `FILEASK_CACHE` | The data: documents, index, downloads, picture readings, the Python environment |

## When something goes wrong

- **"Ollama is not running"**: start the Ollama app; `ollama list` should answer.
- **The first answer is slow:** the model loads into memory, which takes 10–40 seconds once.
- **GPU out of memory:** close other GPU programs. With 8 GB, use Gemma 4 E4B, not Qwen3.6.
- **Downloads fail (HTTP 429)** while building the documents: Wikimedia limits bursts. Run `setup.ps1` again; finished downloads are kept.
- **Hebrew or Arabic shows as boxes in the console:** run `$env:PYTHONIOENCODING = 'utf-8'` first. The web page is fine either way.
