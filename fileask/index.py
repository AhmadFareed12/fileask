# -*- coding: utf-8 -*-
"""Builds the search index: one card per file (what "where is" questions match: path, name, title, author, opening
words) and one chunk per citable unit, each with keyword tokens and a dense vector from Ollama. Stored in a folder:
chunks.jsonl, vectors.npy and meta.json."""
import json
import time
import urllib.request
from pathlib import Path

import numpy as np

from .extract import extract
from .textnorm import path_words, tokens

OLLAMA = 'http://localhost:11434'


def embed(texts, model='bge-m3', batch=24):
    out = []
    for i in range(0, len(texts), batch):
        body = json.dumps({'model': model, 'input': texts[i:i + batch], 'truncate': True}).encode()
        req = urllib.request.Request(f'{OLLAMA}/api/embed', data=body, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as r:
            out.extend(json.loads(r.read())['embeddings'])
    v = np.asarray(out, dtype=np.float32)
    v /= (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    return v


def build(root, files, out_dir, model='bge-m3'):
    """files: [{share, path, folder}] from a crawl (or the lab manifest); root holds <folder>\\<path>."""
    t0 = time.time()
    chunks = []
    for f in files:
        e = extract(Path(root) / f['folder'] / f['path'])
        key = f"{f['share']}\\{f['path']}"
        name = f['path'].split('\\')[-1]
        title = e.title or name.rsplit('.', 1)[0]
        opening = e.units[0].text[:300] if e.units else ''
        chunks.append({'file': key, 'kind': 'card', 'loc': 'file', 'page': 0,
                       'text': f'{key}\n{path_words(key)}\n{title}\n{e.author}\n{opening}'})
        for u in e.units:
            chunks.append({'file': key, 'kind': 'unit', 'loc': u.loc, 'page': u.page, 'text': f'{key} | {title} | {u.loc}\n{u.text}'})
    for c in chunks:
        c['tokens'] = tokens(c['text'])
    t1 = time.time()
    vectors = embed([c['text'] for c in chunks], model)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'chunks.jsonl', 'w', encoding='utf-8') as fh:
        for c in chunks:
            fh.write(json.dumps(c, ensure_ascii=False) + '\n')
    np.save(out / 'vectors.npy', vectors)
    meta = {'model': model, 'files': len(files), 'chunks': len(chunks), 'cards': sum(c['kind'] == 'card' for c in chunks),
            'extract_s': round(t1 - t0, 1), 'embed_s': round(time.time() - t1, 1), 'dim': int(vectors.shape[1])}
    (out / 'meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    return meta
