# -*- coding: utf-8 -*-
"""Reads pictures for the index: photos, scanned PDF pages and image-only documents, which have no text layer.
A small local vision model (through Ollama) says what the picture is and copies out the text it can read.
Large pages (A3 drawings) are also read in two halves at a higher resolution, so their small print is legible.
Results are cached by the picture's hash, so a file is only read again when it changes."""
import base64
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

OLLAMA = 'http://localhost:11434'
PROMPT_V = 1                       # bump when a prompt changes, so cached readings are redone
# A longer 'describe' prompt asking for the document type and parties made the 2B model stop copying the text (scan
# words 45/49 -> 27/49), so documents are named in a second, text-only step instead ('name'): from their own
# transcribed text, which is accurate, rather than from a glance at the picture, which can be vague or wrong. The
# English line is also the bridge an English question crosses to a Hebrew or Arabic scan.
PROMPTS = {
    'describe': ('You are indexing a company\'s files so people can search them. Look at this image.\n'
                 'First line: say what it is in one sentence, starting with "Photo:", "Scanned document:" or "Drawing:" '
                 '(for example "Photo: a loading dock with two lorries" or "Scanned document: a signed purchase order from ...").\n'
                 'Then copy out all the text you can read in the image, exactly as written and in its original language. '
                 'Plain text, no markdown, no comments.'),
    'photo': ('What does this photo show? Answer in one or two sentences in English: name the main objects precisely (the '
              'kind of machine, equipment or place), what they are for, and the setting. No preamble.'),
    'name': ('Below is the text of a scanned page from a company\'s files. In one line in English, say what kind of document '
             'it is and who it is from, to or about. Start with "Scanned document:", or with "Drawing:" for a technical drawing. '
             'One line only.\n\nText:\n'),
    'transcribe': ('Copy out all the text you can read in this image, exactly as written and in its original language, '
                   'line by line. Plain text, no markdown, no comments.'),
}
MAX_SIDE = 1600                    # larger pictures are shrunk to this before they go to the model
RENDER_SCALE = 2.0                 # scanned PDF pages are rendered at 144 dpi
DOC_CHARS = 200                    # a picture with this much text is a document, and is named from its text
LARGE_PT = 1000                    # a page whose long side is above this (A3 and up) is also read in two halves


def to_jpeg(im, max_side=MAX_SIDE, quality=90):
    im = im.convert('RGB')
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=quality)
    return buf.getvalue()


def _png(im):
    buf = io.BytesIO()
    im.save(buf, 'PNG')            # lossless, so the cache key is stable
    return buf.getvalue()


def render_page(pdf_path, index, scale=RENDER_SCALE):
    """One PDF page as a PNG."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        return _png(doc[index].render(scale=scale).to_pil())
    finally:
        doc.close()


# --- right-to-left text that came out mirrored -----------------------------------------------------------------------
# Small models sometimes copy Hebrew (and now and then Arabic) in visual order: "אישור העסקה" comes out "הקסעה רושיא".
# The giveaway: Hebrew final letters (ך ם ן ף ץ) at the start of words, or Arabic words ending in "لا" instead of
# starting with "ال". Such lines are turned back, keeping numbers and Latin text (which came out the right way) intact.
_HE_WORD = re.compile(r'[א-ת]{2,}')
_AR_WORD = re.compile(r'[ء-ي]{3,}')
_LTR_RUN = re.compile(r'[A-Za-z0-9](?:[A-Za-z0-9.,:/_\-]*[A-Za-z0-9])?')


def _mirrored(text):
    he = _HE_WORD.findall(text)
    he_start, he_end = sum(w[0] in 'ךםןףץ' for w in he), sum(w[-1] in 'ךםןףץ' for w in he)
    ar = _AR_WORD.findall(text)
    ar_start, ar_end = sum(w.startswith('ال') for w in ar), sum(w.endswith('لا') for w in ar)
    return (he_start >= 2 and he_start > 2 * he_end) or (ar_end >= 3 and ar_end > 2 * ar_start)


def fix_rtl(text):
    if not _mirrored(text):
        return text
    out = []
    for ln in text.split('\n'):
        if _HE_WORD.search(ln) or _AR_WORD.search(ln):
            ln = _LTR_RUN.sub(lambda m: m.group(0)[::-1], ln[::-1])
        out.append(ln)
    return '\n'.join(out)


def split_reading(raw):
    """The model's reply -> (description, text). Small models add markdown and sometimes loop; both are cleaned."""
    lines = []
    for ln in raw.replace('\r', '').split('\n'):
        ln = re.sub(r'^\s*(#+|```\w*|-{3,})\s*', '', ln).replace('**', '').strip()
        if ln and not (len(lines) >= 2 and ln == lines[-1] == lines[-2]):     # a line repeated a third time is a loop
            lines.append(ln)
    if not lines:
        return '', ''
    desc = re.sub(r'^(first line|description)\s*:\s*', '', lines[0], flags=re.I)
    text = '\n'.join(lines[1:])
    text = re.sub(r'^(text|transcription|then)\s*:\s*', '', text, flags=re.I)
    return desc, text


def _looks_read(line):
    """Is the model's first line the page's own text (capitals, codes, numbers) rather than a description of it?"""
    words = re.sub(r'^(photo|scanned document|drawing)\s*:\s*', '', line, flags=re.I).split()
    if not words:
        return False
    loud = sum(1 for w in words if any(ch.isdigit() for ch in w) or (w.isupper() and len(w) > 1))
    return loud / len(words) > 0.3


def _halves(im, overlap=0.08):
    w, h = im.size
    if w >= h:
        cut, ov = w // 2, int(w * overlap)
        return [im.crop((0, 0, cut + ov, h)), im.crop((cut - ov, 0, w, h))]
    cut, ov = h // 2, int(h * overlap)
    return [im.crop((0, 0, w, cut + ov)), im.crop((0, cut - ov, w, h))]


class Reader:
    def __init__(self, model='qwen3.5:2b-q4_K_M', cache=None, url=OLLAMA, num_predict=2048, options=None, photo_model=None):
        """options: extra Ollama options, e.g. {'num_gpu': 0, 'num_thread': 4} to measure a server without a GPU.
        photo_model: a model that names objects better (the small reader copies text well but calls a forklift charger
        "a yellow industrial machine"); it describes the pictures that are photos, not documents."""
        self.model, self.url, self.num_predict, self.options, self.photo_model = model, url, num_predict, options or {}, photo_model
        self.cache_root = Path(cache) if cache else None
        self.cache = self.cache_root / re.sub(r'[^\w.-]', '_', model) if cache else None
        for m in filter(None, (model, photo_model)):
            if self.cache_root:
                (self.cache_root / re.sub(r'[^\w.-]', '_', m)).mkdir(parents=True, exist_ok=True)
        self.calls = self.cached = self.errors = 0
        self.seconds = 0.0

    def _chat(self, jpeg, prompt, text='', model=None):
        msg = {'role': 'user', 'content': PROMPTS[prompt] + text}
        if jpeg:
            msg['images'] = [base64.b64encode(jpeg).decode()]
        body = {'model': model or self.model, 'stream': False, 'think': False, 'keep_alive': '10m',
                'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': self.num_predict, **self.options},
                'messages': [msg]}
        req = urllib.request.Request(f'{self.url}/api/chat', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read())['message']['content']

    def _raw(self, data, prompt, model=None):
        """data: picture bytes, or for the 'name' prompt the page's text (UTF-8)."""
        model = model or self.model
        key = hashlib.sha256(data + f'|{model}|{prompt}|{PROMPT_V}'.encode()).hexdigest()
        f = self.cache_root / re.sub(r'[^\w.-]', '_', model) / f'{key}.json' if self.cache_root else None
        if f and f.exists():
            self.cached += 1
            return json.loads(f.read_text(encoding='utf-8'))['raw']
        t0 = time.time()
        raw = None
        if prompt == 'name':
            try:
                raw = self._chat(None, prompt, data.decode('utf-8'), model)
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                pass
        else:
            from PIL import Image
            im = Image.open(io.BytesIO(data))
            for side in (MAX_SIDE, 1024):              # some models fail on big pictures (HTTP 500): retry smaller
                try:
                    raw = self._chat(to_jpeg(im, side), prompt, '', model)
                    break
                except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
                    continue
        secs = time.time() - t0
        self.seconds += secs
        if raw is None:
            self.errors += 1
            return ''
        self.calls += 1
        if f:
            f.write_text(json.dumps({'model': model, 'prompt': prompt, 'prompt_v': PROMPT_V, 'secs': round(secs, 1), 'raw': raw},
                                    ensure_ascii=False, indent=1), encoding='utf-8')
        return raw

    def _named(self, desc, text):
        """A document (a picture with real text of its own) gets its English line from that text. The model's first
        line is sometimes already the page's text ("Scanned document: TAX INVOICE RECEIVED ..."): then it is kept in the
        text and named with it. When it is a description, it is dropped: a glance can be wrong ("machinery parts")."""
        first_is_text = _looks_read(desc)
        basis = f'{desc}\n{text}' if first_is_text else text
        if len(text) < DOC_CHARS and not (first_is_text and len(basis) >= DOC_CHARS):
            return desc, text                         # a photo, or next to no text
        raw = self._raw(basis[:2500].encode('utf-8'), 'name')
        line = next((ln.strip() for ln in raw.replace('**', '').split('\n') if ln.strip()), '')
        return (line[:300], basis) if line else (desc, text)

    def read(self, image_bytes, name=True):
        """A picture as stored (JPEG, PNG...). -> (description, text); ('', '') if it can't be read."""
        desc, text = split_reading(self._raw(image_bytes, 'describe'))
        text = fix_rtl(text)
        if self.photo_model and len(text) < DOC_CHARS and not _looks_read(desc) and desc.lower().startswith('photo'):
            seen = ' '.join(self._raw(image_bytes, 'photo', self.photo_model).split())
            if seen:
                desc = 'Photo: ' + re.sub(r'^(photo|this photo shows)\s*:?\s*', '', seen, flags=re.I)
        return self._named(desc, text) if name else (desc, text)

    def read_page(self, pdf_path, index):
        """A PDF page with no text layer. -> (description, text)."""
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf_path))
        try:
            page = doc[index]
            desc, text = self.read(_png(page.render(scale=RENDER_SCALE).to_pil()), name=False)
            w, h = page.get_size()
            if max(w, h) > LARGE_PT:
                scale = MAX_SIDE / max(w / 2 * 1.08, h) if w >= h else MAX_SIDE / max(w, h / 2 * 1.08)
                seen = set(text.split('\n'))
                for tile in _halves(page.render(scale=scale).to_pil()):
                    more = fix_rtl(split_reading('-\n' + self._raw(_png(tile), 'transcribe'))[1])
                    new = [ln for ln in more.split('\n') if ln not in seen]
                    seen.update(new)
                    text = '\n'.join([text] + new) if text else '\n'.join(new)
        finally:
            doc.close()
        return self._named(desc, text)
    def unload(self):
        for m in filter(None, (self.model, self.photo_model)):
            body = json.dumps({'model': m, 'keep_alive': 0}).encode()
            try:
                urllib.request.urlopen(urllib.request.Request(f'{self.url}/api/generate', data=body, headers={'Content-Type': 'application/json'}), timeout=120).read()
            except (urllib.error.URLError, TimeoutError):
                pass

    def stats(self):
        return {'vision_model': self.model, 'photo_model': self.photo_model or '', 'vision_reads': self.calls, 'vision_cached': self.cached, 'vision_errors': self.errors,
                'vision_s': round(self.seconds, 1)}
