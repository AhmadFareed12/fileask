# -*- coding: utf-8 -*-
"""Where fileask keeps its data, in one place.

Everything defaults to the lab PC's layout. To run it anywhere, set FILEASK_CACHE to a folder of your own (setup.ps1
does it for you):
    FILEASK_CACHE    the documents, the index, the downloads, the picture readings, the Python environment
    FILEASK_OLLAMA   the Ollama server (default http://localhost:11434), e.g. a GPU box on the network
    FILEASK_PYTHON   the Python to run the tools with (default: the venv inside FILEASK_CACHE)"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get('FILEASK_CACHE', r'G:\Lab\cache\fileask'))
CORPUS = CACHE / 'corpus'
INDEX = CACHE / 'index-bge-m3'
ACL_SNAPSHOT = CACHE / 'acl-snapshot.json'
VISION_CACHE = CACHE / 'vision-cache'
SOURCES = CACHE / 'sources'
OLLAMA = os.environ.get('FILEASK_OLLAMA', 'http://localhost:11434').rstrip('/')
PYTHON = Path(os.environ.get('FILEASK_PYTHON', str(CACHE / 'venv' / 'Scripts' / 'python.exe')))
