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
    """FILEASK_DEVICE=cpu (and FILEASK_THREADS=n) keeps the embedding model off the GPU, to measure a GPU-less server."""
    import os
    opts = {'num_gpu': 0, **({'num_thread': int(os.environ['FILEASK_THREADS'])} if os.environ.get('FILEASK_THREADS') else {})} \
        if os.environ.get('FILEASK_DEVICE') == 'cpu' else {}
    out = []
    for i in range(0, len(texts), batch):
        body = json.dumps({'model': model, 'input': texts[i:i + batch], 'truncate': True, **({'options': opts} if opts else {}),
                           **({'keep_alive': os.environ['FILEASK_KEEP_ALIVE']} if os.environ.get('FILEASK_KEEP_ALIVE') else {})}).encode()
        req = urllib.request.Request(f'{OLLAMA}/api/embed', data=body, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as r:
            out.extend(json.loads(r.read())['embeddings'])
    v = np.asarray(out, dtype=np.float32)
    v /= (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    return v


def doc_type(name, title, units, description='', scanned=0):
    """What kind of document this is, the way people describe files ("the blueprint", "the invoice", "the minutes").
    From the document itself: a drawing has a title block with a drawing number and a scale; an invoice says so.
    Pictures: the vision reader's description says whether it's a photo or a document; scans are marked as scans."""
    d = description.lower()
    if d.startswith(('photo', 'a photo')) and not any(w in d for w in ('document', 'scan', 'invoice', 'letter', 'form ', 'page', 'drawing', 'text')):
        return 'photo (picture)'
    kind = _kind(name, title, units)
    if scanned:
        return f'{kind}, scanned' if kind else 'scanned document'
    return kind


def _kind(name, title, units):
    first = ' '.join(u.text for u in units[:2])[:4000].lower()
    t = f'{title} {name}'.lower()
    if 'drawing no' in first and 'scale' in first:
        return 'drawing (blueprint, plan, layout)'
    if 'invoice' in t or 'invoice number' in first:          # before orders: an invoice often quotes its order number
        return 'invoice (bill)'
    if 'purchase order' in t or 'أمر شراء' in first[:800] or 'הזמנת רכש' in first[:800]:
        return 'purchase order'
    if 'minutes' in t:
        return 'meeting minutes'
    if 'quotation' in first[:300] or name.startswith('Q-'):
        return 'quote (price offer)'
    if any(w in t for w in ('agreement', 'contract', 'nda', 'הסכם')):
        return 'contract (agreement)'
    if any(w in t for w in ('manual', 'guide', 'quick start')):
        return 'manual (instructions)'
    if any(w in t for w in ('policy', 'procedure', 'handbook', 'נוהל', 'إجراءات')):
        return 'policy (procedure, rules)'
    if 'form' in t.split() or t.endswith(' form') or 'form.' in t:
        return 'form (template to fill in)'
    if t.startswith('cv ') or 'curriculum vitae' in t or 'سيرة ذاتية' in t:
        return 'CV (resume)'
    if 'report' in t or 'accounts' in t:
        return 'report'
    return ''


def build(root, files, out_dir, model='bge-m3', vision=None):
    """files: [{share, path, folder}] from a crawl (or the lab manifest); root holds <folder>\\<path>.
    vision: a vision.Reader for photos and scanned pages (None: pictures are found by their file card only)."""
    t0 = time.time()
    chunks = []
    for f in files:
        e = extract(Path(root) / f['folder'] / f['path'], vision)
        key = f"{f['share']}\\{f['path']}"
        name = f['path'].split('\\')[-1]
        stem = name.rsplit('.', 1)[0]
        title = e.title if e.title.strip().lower() not in ('', stem.lower()) else ''     # scanners title a PDF by its file name
        title = title or e.description or stem
        opening = e.units[0].text[:300] if e.units else ''
        kind = doc_type(name, title, e.units, e.description, e.scanned)
        typed = f' | {kind}' if kind else ''
        chunks.append({'file': key, 'kind': 'card', 'loc': 'file', 'page': 0, 'type': kind,
                       'text': f'{key}\n{path_words(key)}\n{title}\n{kind}\n{e.author}\n{opening}'})
        for u in e.units:
            chunks.append({'file': key, 'kind': 'unit', 'loc': u.loc, 'page': u.page, 'type': kind, 'text': f'{key} | {title}{typed} | {u.loc}\n{u.text}'})
    for c in chunks:
        c['tokens'] = tokens(c['text'])
    t1 = time.time()
    if vision is not None:
        vision.unload()                                   # make room on the GPU for the embedding model
    vectors = embed([c['text'] for c in chunks], model)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'chunks.jsonl', 'w', encoding='utf-8') as fh:
        for c in chunks:
            fh.write(json.dumps(c, ensure_ascii=False) + '\n')
    np.save(out / 'vectors.npy', vectors)
    meta = {'model': model, 'files': len(files), 'chunks': len(chunks), 'cards': sum(c['kind'] == 'card' for c in chunks),
            'extract_s': round(t1 - t0, 1), 'embed_s': round(time.time() - t1, 1), 'dim': int(vectors.shape[1])}
    if vision is not None:
        meta.update(vision.stats())
    (out / 'meta.json').write_text(json.dumps(meta, indent=1), encoding='utf-8')
    return meta
