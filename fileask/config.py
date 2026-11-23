# -*- coding: utf-8 -*-
"""Where fileask keeps its data, in one place.

The data goes to FILEASK_CACHE if set, else to the lab PC's folder if it exists, else to the repo's data folder, so a
fresh clone works with no settings:
    FILEASK_CACHE    the documents, the index, the downloads, the picture readings, the Python environment
    FILEASK_OLLAMA   the Ollama server (default http://localhost:11434), e.g. a GPU box on the network
    FILEASK_PYTHON   the Python to run the tools with (default: the venv inside FILEASK_CACHE)"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_LAB_PC = Path(r'G:\Lab\cache\fileask')
CACHE = Path(os.environ.get('FILEASK_CACHE') or (_LAB_PC if _LAB_PC.exists() else ROOT / 'data'))
CORPUS = CACHE / 'corpus'
INDEX = CACHE / 'index-bge-m3'
ACL_SNAPSHOT = CACHE / 'acl-snapshot.json'
VISION_CACHE = CACHE / 'vision-cache'
SOURCES = CACHE / 'sources'
OLLAMA = os.environ.get('FILEASK_OLLAMA', 'http://localhost:11434').rstrip('/')
PYTHON = Path(os.environ.get('FILEASK_PYTHON', str(CACHE / 'venv' / 'Scripts' / 'python.exe')))
