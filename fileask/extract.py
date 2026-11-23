# -*- coding: utf-8 -*-
"""Turns a file into citable units: PDF pages, Word sections, spreadsheet row blocks, slides, text passages.
Each unit keeps where it came from (page, section, sheet and rows, slide), so an answer can cite it."""
import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader

MAX_CHARS = 1800          # a unit longer than this is split into passages that keep their page


@dataclass
class Unit:
    loc: str              # "page 6", "section Obligations", "sheet Payroll rows 1-30", "slide 2", "part 1"
    page: int             # page number for PDFs (1-based), 0 when the format has no pages
    text: str


@dataclass
class Extracted:
    title: str = ''
    author: str = ''
    units: list = field(default_factory=list)


def _split(text, loc, page):
    text = re.sub(r'[ \t]+', ' ', text).strip()
    if len(text) <= MAX_CHARS:
        return [Unit(loc, page, text)] if text else []
    out, start, k = [], 0, 1
    while start < len(text):
        end = min(len(text), start + MAX_CHARS)
        if end < len(text):
            cut = max(text.rfind('\n', start, end), text.rfind('. ', start, end))
            if cut > start + MAX_CHARS // 2:
                end = cut + 1
        out.append(Unit(f'{loc}, part {k}', page, text[start:end].strip()))
        start, k = end, k + 1
    return out


def _pdf(path):
    r = PdfReader(str(path))
    meta = r.metadata or {}
    e = Extracted(title=str(meta.get('/Title') or ''), author=str(meta.get('/Author') or ''))
    for i, pg in enumerate(r.pages, 1):
        e.units += _split(pg.extract_text() or '', f'page {i}', i)
    return e


def _docx(path):
    d = Document(str(path))
    e = Extracted(title=d.core_properties.title or '', author=d.core_properties.author or '')
    section, buf = '', []

    def flush():
        if buf:
            e.units.extend(_split('\n'.join(buf), f'section {section}' if section else 'start', 0))
        buf.clear()
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        if p.style is not None and p.style.name.startswith('Heading'):
            flush()
            section = t[:80]
        buf.append(t)
    flush()
    for t in d.tables:
        rows = [' | '.join(c.text.strip() for c in row.cells) for row in t.rows]
        e.units.extend(_split('\n'.join(rows), 'table', 0))
    return e


def _xlsx(path):
    wb = load_workbook(str(path), read_only=True, data_only=True)
    e = Extracted(title=wb.properties.title or '', author=wb.properties.creator or '')
    for ws in wb.worksheets:
        rows = [[('' if v is None else str(v)) for v in row] for row in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(r)]
        if not rows:
            continue
        header = ' | '.join(rows[0])
        for a in range(0, len(rows), 30):
            block = rows[a:a + 30]
            text = '\n'.join([header] + [' | '.join(r) for r in block if r is not rows[0]])
            e.units.append(Unit(f'sheet {ws.title} rows {a + 1}-{a + len(block)}', 0, text))
    return e


def _pptx(path):
    prs = Presentation(str(path))
    e = Extracted(title=prs.core_properties.title or '', author=prs.core_properties.author or '')
    for i, s in enumerate(prs.slides, 1):
        parts = [sh.text_frame.text for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        if s.has_notes_slide and s.notes_slide.notes_text_frame is not None:
            parts.append(s.notes_slide.notes_text_frame.text)
        e.units += _split('\n'.join(parts), f'slide {i}', i)
    return e


def _text(path):
    raw = path.read_text(encoding='utf-8-sig', errors='replace')
    e = Extracted()
    if path.suffix.lower() in ('.html', '.htm'):
        m = re.search(r'<title>(.*?)</title>', raw, re.S | re.I)
        e.title = html.unescape(m.group(1).strip()) if m else ''
        raw = re.sub(r'<(script|style)[^>]*>.*?</\1>', ' ', raw, flags=re.S | re.I)
        raw = html.unescape(re.sub(r'<[^>]+>', '\n', raw))
    paras, k, buf = [p.strip() for p in re.split(r'\n\s*\n', raw) if p.strip()], 1, ''
    for p in paras:
        if buf and len(buf) + len(p) > MAX_CHARS:
            e.units += _split(buf, f'part {k}', 0)
            k, buf = k + 1, ''
        buf = (buf + '\n\n' + p) if buf else p
    if buf:
        e.units += _split(buf, f'part {k}', 0)
    return e


READERS = {'.pdf': _pdf, '.docx': _docx, '.xlsx': _xlsx, '.pptx': _pptx, '.txt': _text, '.md': _text, '.csv': _text, '.html': _text, '.htm': _text}


def extract(path):
    path = Path(path)
    fn = READERS.get(path.suffix.lower())
    if not fn:
        return Extracted()            # images and unknown formats: found by their file card only (no OCR yet)
    try:
        return fn(path)
    except Exception as ex:           # one broken file must not stop the crawl
        return Extracted(title=f'(could not read: {type(ex).__name__})')
