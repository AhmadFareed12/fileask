# -*- coding: utf-8 -*-
"""Quick probe: can the small local models read images well enough to index them? Renders a few pages to pictures
(a blueprint, a Hebrew page, an Arabic page) plus a scanned invoice, asks each model to describe the image and copy out
its text, and counts how many of the words we know are on it come back.
python eval/vision_probe.py gemma4:e4b-it-qat,qwen3.5:4b-q4_K_M,..."""
import base64
import io
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pypdfium2 as pdfium
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from fileask.config import CACHE, ROOT  # noqa: E402

CORPUS = Path(rf'{CACHE}\corpus')
OUT = Path(rf'{CACHE}\vision')
OUT.mkdir(parents=True, exist_ok=True)
PROMPT = ('You are indexing company files for search. First, in one or two sentences, say what this image is (for example '
          '"a building drawing of ..." or "a photo of ..."). Then copy out all the text you can read in the image, exactly as '
          'written and in its original language. Plain text, no markdown.')


def render(pdf, page=0, scale=2.0):
    doc = pdfium.PdfDocument(str(pdf))
    img = doc[page].render(scale=scale).to_pil().convert('RGB')
    buf = io.BytesIO()
    img.save(buf, 'JPEG', quality=90)
    return buf.getvalue(), img.size


CASES = [
    ('blueprint E-301', render(CORPUS / 'Projects' / 'PRJ-2052 Haifa Warehouse Fit-Out' / 'Drawings' / 'E-301 Public Address and Paging Layout - Rev A.pdf', 0, 2.0),
     ['loudspeaker', 'amplifier', 'paging', 'FP200', 'E-301', 'horn', 'comms room']),
    ('Hebrew policy', render(CORPUS / 'Public' / 'Policies' / 'נוהל עבודה מהבית.pdf', 0, 2.0), ['עבודה מהבית', 'יומיים', 'מחלקת המחשוב', '100']),
    ('Arabic procedure', render(CORPUS / 'Public' / 'حقوق العاملين' / 'إجراءات السلامة في المخزن.pdf', 0, 2.0), ['الرافعة الشوكية', 'رخصة', 'السلامة', 'البطاريات']),
]
inv = next((CORPUS / 'Finance' / 'Invoices' / 'Scans').glob('*.jpg'))
CASES.append(('scanned invoice', (inv.read_bytes(), None), ['RECEIVED', 'CONTOSO AP', 'canary-FINANCE']))


def shrink(jpeg, max_side=1600):
    from PIL import Image
    im = Image.open(io.BytesIO(jpeg)).convert('RGB')
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=90)
    return buf.getvalue()


def ask(model, jpeg):
    jpeg = shrink(jpeg)
    body = {'model': model, 'stream': False, 'think': False, 'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': 1200},
            'messages': [{'role': 'user', 'content': PROMPT, 'images': [base64.b64encode(jpeg).decode()]}]}
    req = urllib.request.Request('http://localhost:11434/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            j = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return f'ERROR {e.code}: {e.read().decode(errors="replace")[:200]}', time.time() - t0
    return j['message']['content'], time.time() - t0


for model in sys.argv[1].split(','):
    ask(model, CASES[-1][1][0])                       # warm-up
    for name, (jpeg, size), words in CASES:
        text, secs = ask(model, jpeg)
        hits = [w for w in words if w.lower() in text.lower()]
        (OUT / f"{model.replace(':', '_').replace('/', '_')}-{name.replace(' ', '_')}.txt").write_text(text, encoding='utf-8')
        print(f"{model:<20} {name:<17} {secs:5.1f}s  words found {len(hits)}/{len(words)}  {', '.join(hits)}  | {' '.join(text.split())[:110]}", flush=True)
    body = json.dumps({'model': model, 'keep_alive': 0}).encode()
    urllib.request.urlopen(urllib.request.Request('http://localhost:11434/api/generate', data=body, headers={'Content-Type': 'application/json'}), timeout=120).read()
