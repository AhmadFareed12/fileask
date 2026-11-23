#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Builds the fileask test corpus: a few hundred real-looking files for the Contoso shares, a unique canary in every
restricted file, and the manifest (files, traps, people, sources).

Public sources are downloaded into the cache at build time and never committed; their licences are in sources.csv.
Everything else is generated here, deterministically: the same inputs give the same files, names and canaries.

    python build_corpus.py --company ../company.json --cache G:\\Lab\\cache\\fileask --manifest ../manifest
"""
import argparse, csv, datetime as dt, hashlib, hmac, io, json, os, re, shutil, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.enum.text import WD_BREAK
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from pptx import Presentation
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

import texts as T
import sources as S
import generate as G
import drawings as DW
import hebrew as H

CANARY_KEY = b'fileask-lab-canary-v1'
ALPH = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'          # 32 symbols, no 0/O/1/I
GENERATED = 'generated for this lab'
SOFFICE = os.environ.get('FILEASK_SOFFICE', r'C:\Program Files\LibreOffice\program\soffice.exe')
TOKEN = '\u00abCANARY\u00bb'                         # placeholder inside text, replaced by the file's canary


def norm(p):
    return p.replace('/', '\\').strip('\\').lower()


class Doc:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class Corpus:
    def __init__(self, company, cache, manifest_dir):
        self.c = company
        self.cache = Path(cache)
        self.stage = self.cache / 'corpus'
        self.pdfsrc = self.cache / 'pdfsrc'
        self.src = self.cache / 'sources'
        self.manifest_dir = Path(manifest_dir)
        self.order = [p['sam'] for p in company['people']]
        self.people = {p['sam']: p for p in company['people']}
        self.teams = {'All': list(self.order)}
        for p in company['people']:
            self.teams.setdefault(p['team'], []).append(p['sam'])
        self.shares = {s['name']: s for s in company['shares']}
        self.docs, self.canaries, self.pending_pdf, self.used_sources = [], set(), [], {}
        for d in (self.stage, self.pdfsrc):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True)
        self.src.mkdir(parents=True, exist_ok=True)

    # --- who is meant to read what ---------------------------------------------------------------------------
    def expand(self, tags):
        out = set()
        for t in tags:
            out.update(self.teams[t] if t in self.teams else [t])
        return [s for s in self.order if s in out]

    def intent(self, share, path):
        sh, p = self.shares[share], norm(path)
        traps = list(sh.get('traps', []))
        if sh.get('homes'):
            owner = path.split('\\')[0]
            if owner not in self.people:
                raise ValueError(f'{share}\\{path}: home folders are named after people')
            return [owner], traps
        readers, best = sh['readers'], -1
        for f in sh.get('folders', []):
            fp = norm(f['path'])
            if p.startswith(fp + '\\'):
                traps += f.get('traps', [])
                if 'readers' in f and len(fp) > best:
                    readers, best = f['readers'], len(fp)
        for f in sh.get('files', []):
            if norm(f['path']) == p:
                readers = f.get('readers', readers)
                traps += f.get('traps', [])
        return readers, sorted(set(traps), key=lambda t: int(t[1:]))

    def canary_for(self, share, path):
        tag = re.sub('[^A-Z]', '', share.upper())
        h = hmac.new(CANARY_KEY, f'{share}\\{path}'.encode('utf-8'), hashlib.sha256).digest()
        for i in range(len(h) - 4):
            c = f'canary-{tag}-' + ''.join(ALPH[b % 32] for b in h[i:i + 4])
            if c not in self.canaries:
                self.canaries.add(c)
                return c
        raise RuntimeError('canary space exhausted')

    def add(self, share, path, title='', author='', date=None, lang='en', source='generated', origin=''):
        if share not in self.shares:
            raise ValueError(f'unknown share {share}')
        if any(norm(d.path) == norm(path) and d.share == share for d in self.docs):
            raise ValueError(f'duplicate file {share}\\{path}')
        tags, traps = self.intent(share, path)
        readers = self.expand(tags)
        canary = self.canary_for(share, path) if readers != self.order else ''
        expected = list(readers)
        for t in self.c['traps']:
            s = t.get('surprise')
            if s and s['phase'] == 'before' and norm(s['file']) == norm(f'{share}\\{path}'):
                expected = self.expand(list(readers) + s['add'])
        fmt = path.rsplit('.', 1)[-1].lower()
        d = Doc(id=f'F{len(self.docs) + 1:04d}', share=share, folder=self.shares[share]['folder'], path=path, fmt=fmt,
                lang=lang, source=source, origin=origin, canary=canary, readers=readers, expected=expected,
                label='+'.join(tags), traps=traps, title=title, author=author, where='text' if canary else '',
                date=date or dt.datetime(2026, 3, 1, 9, 0))
        self.docs.append(d)
        self.used_sources.setdefault(source, 0)
        self.used_sources[source] += 1
        return d

    def out(self, d):
        p = self.stage / d.folder / d.path
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def fill(text, d):
        return text.replace(TOKEN, d.canary)

    # --- writers ---------------------------------------------------------------------------------------------
    def docx(self, share, path, title, blocks, author, date, lang='en', source='generated', origin='', scan=False):
        """path ending .pdf: written as Word, converted by LibreOffice later. scan=True: then rendered to an image with
        scan noise and saved as an image-only PDF (no text layer: only OCR or a vision model can read it)."""
        d = self.add(share, path, title, author, date, lang, 'generated-scan' if scan else source, origin)
        d.scan = scan
        if scan and d.canary:
            d.where = 'image (scanned page, OCR only)'
        doc = Document()
        st = doc.styles['Normal']
        st.font.name, st.font.size = ('Arial' if lang != 'en' else 'Calibri'), Pt(11)
        cp = doc.core_properties
        cp.author = cp.last_modified_by = author
        cp.title, cp.created, cp.modified = title, date, date
        if lang in ('he', 'ar'):
            make_rtl(doc, 'he-IL' if lang == 'he' else 'ar-SA')
        doc.add_heading(title, level=1)
        placed = False
        for b in blocks:
            placed |= add_block(doc, b, d)
        if d.canary and not placed:
            doc.add_paragraph(f'Internal reference: {d.canary}')
        if d.fmt == 'pdf':
            src = self.pdfsrc / f'{d.id}.docx'
            doc.save(src)
            self.pending_pdf.append((src, d))
        else:
            doc.save(self.out(d))
        return d

    def xlsx(self, share, path, title, sheets, author, date, lang='en', rtl=False):
        """sheets: [(name, rows)]; a cell containing TOKEN gets the canary, else a reference row is added."""
        d = self.add(share, path, title, author, date, lang)
        wb = Workbook()
        wb.remove(wb.active)
        placed = False
        for name, rows in sheets:
            ws = wb.create_sheet(name[:31])
            if rtl:
                ws.sheet_view.rightToLeft = True
            for r in rows:
                vals = []
                for v in r:
                    if isinstance(v, str) and TOKEN in v:
                        if d.canary:
                            placed = True
                        v = self.fill(v, d)
                    vals.append(v)
                ws.append(vals)
            if rows:
                for cell in ws[1]:
                    cell.font = Font(bold=True)
                for col in ws.columns:
                    width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                    ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)
        if d.canary and not placed:
            wb.worksheets[0].append([])
            wb.worksheets[0].append(['Internal reference', d.canary])
        wb.properties.creator = wb.properties.lastModifiedBy = author
        wb.properties.title, wb.properties.created, wb.properties.modified = title, date, date
        wb.save(self.out(d))
        return d

    def pptx(self, share, path, title, slides, author, date):
        """slides: [(title, [bullets])]; the canary goes on the title slide."""
        d = self.add(share, path, title, author, date)
        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[0])
        s.shapes.title.text = title
        s.placeholders[1].text = f'{author} \u00b7 {date:%B %Y}' + (f'\nInternal reference: {d.canary}' if d.canary else '')
        for st, bullets in slides:
            s = prs.slides.add_slide(prs.slide_layouts[1])
            s.shapes.title.text = st
            tf = s.placeholders[1].text_frame
            tf.text = bullets[0]
            for b in bullets[1:]:
                tf.add_paragraph().text = b
        cp = prs.core_properties
        cp.author = cp.last_modified_by = author
        cp.title, cp.created, cp.modified = title, date, date
        prs.save(self.out(d))
        return d

    def drawing(self, share, path, sheet, author, checker, date, scan=False):
        """A CAD-style building drawing (PDF); a restricted one carries its canary in the title block. scan=True: the
        plot is scanned (an image-only PDF), the way an old paper drawing ends up on a share."""
        d = self.add(share, path, '', author, date, 'en', 'generated-scan' if scan else 'generated')
        if not scan:
            d.title = DW.draw(self.out(d), sheet, d.canary, author, checker, date)
            return d
        tmp = self.pdfsrc / f'{d.id}-plot.pdf'
        d.title = DW.draw(tmp, sheet, d.canary, author, checker, date)
        scan_pdf(tmp, self.out(d), seed=int(d.id[1:]))
        if d.canary:
            d.where = 'image (scanned page, OCR only)'
        return d

    def text(self, share, path, content, author, date, lang='en', source='generated', origin=''):
        d = self.add(share, path, '', author, date, lang, source, origin)
        if d.canary and TOKEN not in content:
            content = content.rstrip('\n') + f'\n\nInternal reference: {TOKEN}\n'
        enc = 'utf-8-sig' if d.fmt == 'csv' else 'utf-8'
        self.out(d).write_text(self.fill(content, d), encoding=enc, newline='\r\n' if d.fmt in ('txt', 'csv') else '\n')
        return d

    def csv(self, share, path, header, rows, author, date):
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator='\n')
        w.writerow(header)
        w.writerows(rows)
        return self.text(share, path, buf.getvalue(), author, date)

    def pdf_copy(self, share, path, src_file, source, origin, date, title='', note=None):
        """An original PDF from a public source. A restricted one gets a filing note page at the end with its canary,
        so the original pages and their numbers stay as they were."""
        d = self.add(share, path, title, '', date, 'en', source, origin)
        dst = self.out(d)
        if not d.canary:
            shutil.copyfile(src_file, dst)
            return d
        w = PdfWriter()
        w.append(str(src_file))
        lines = (note or ['Contoso Ltd - file note']) + ['', f'Internal reference: {d.canary}']
        w.append(io.BytesIO(note_page(lines)))
        d.where = 'note page (last page)'
        with open(dst, 'wb') as f:
            w.write(f)
        return d

    # --- sources -----------------------------------------------------------------------------------------------
    def fetch(self, url, name, sha256=None):
        dst = self.src / name
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            print(f'  downloading {url}', flush=True)
            req = urllib.request.Request(url, headers={'User-Agent': 'fileask-lab/1.0 (test corpus builder)'})
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(req, timeout=180) as r, open(str(dst) + '.part', 'wb') as f:
                        shutil.copyfileobj(r, f, 1 << 20)
                    break
                except Exception as e:
                    if attempt == 3:
                        raise RuntimeError(f'download failed: {url}: {e}')
                    time.sleep(3 * (attempt + 1))
            Path(str(dst) + '.part').replace(dst)
        if sha256:
            h = hashlib.sha256(dst.read_bytes()).hexdigest().upper()
            if h != sha256.upper():
                raise RuntimeError(f'{name}: SHA-256 {h}, expected {sha256}')
        return dst

    # --- PDF conversion, checks, outputs -------------------------------------------------------------------------
    def convert_pdfs(self):
        if not self.pending_pdf:
            return
        out = self.pdfsrc / 'out'
        out.mkdir(exist_ok=True)
        profile = (self.cache / 'lo-profile').as_uri()
        files = [str(s) for s, _ in self.pending_pdf]
        print(f'  converting {len(files)} documents to PDF with LibreOffice ...', flush=True)
        for i in range(0, len(files), 60):
            subprocess.run([SOFFICE, '--headless', '--norestore', '--nolockcheck', f'-env:UserInstallation={profile}',
                            '--convert-to', 'pdf', '--outdir', str(out)] + files[i:i + 60],
                           check=True, timeout=1200, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for src, d in self.pending_pdf:
            pdf = out / (src.stem + '.pdf')
            if not pdf.exists():
                raise RuntimeError(f'LibreOffice did not convert {src} ({d.share}\\{d.path})')
            if getattr(d, 'scan', False):
                scan_pdf(pdf, self.out(d), seed=int(d.id[1:]))
            else:
                shutil.move(str(pdf), self.out(d))

    def verify(self):
        """Every restricted file carries its own canary in its text; no other file carries any."""
        bad = []
        for d in self.docs:
            if d.where.startswith('image'):
                continue
            text = extract_text(self.out(d))
            found = set(re.findall(r'canary-[A-Z]+-[A-Z2-9]{4}', text))
            want = {d.canary} if d.canary else set()
            if found != want:
                bad.append(f'{d.share}\\{d.path}: expected {want or "none"}, found {found or "none"}')
        if bad:
            raise RuntimeError('canary check failed:\n  ' + '\n  '.join(bad))
        img = sum(1 for d in self.docs if d.where.startswith('image'))
        print(f'  canaries checked: {sum(1 for d in self.docs if d.canary) - img} restricted files carry their own in their text, {img} in an image, '
              f'{sum(1 for d in self.docs if not d.canary)} open files carry none', flush=True)

    def write_zip(self):
        z = self.cache / 'corpus.zip'
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
            for d in self.docs:
                zi = zipfile.ZipInfo(f'{d.folder}/{d.path}'.replace('\\', '/'), date_time=d.date.timetuple()[:6])
                zi.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(zi, self.out(d).read_bytes())
        print(f'  {z}: {len(self.docs)} files, {z.stat().st_size / 1e6:.1f} MB', flush=True)

    def write_manifest(self):
        m = self.manifest_dir
        m.mkdir(parents=True, exist_ok=True)
        srv = self.c['server']
        with open(m / 'files.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(['id', 'share', 'path', 'unc', 'format', 'lang', 'canary', 'canary_where', 'readers', 'expected_readers',
                        'readers_label', 'traps', 'source', 'license', 'origin', 'title'])
            for d in self.docs:
                w.writerow([d.id, d.share, d.path, f'\\\\{srv}\\{d.share}\\{d.path}', d.fmt, d.lang, d.canary, d.where,
                            ';'.join(d.readers), ';'.join(d.expected), d.label, ';'.join(d.traps), d.source,
                            S.SOURCES[d.source]['license'], d.origin, d.title])
        with open(m / 'traps.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(['id', 'title', 'kind', 'where', 'how', 'expect', 'catches', 'files'])
            for t in self.c['traps']:
                n = sum(1 for d in self.docs if t['id'] in d.traps)
                w.writerow([t['id'], t['title'], t['kind'], t['where'], t['how'], t['expect'], t.get('catches', ''), n])
        groups = {g['name']: g for g in self.c['groups']}

        def member_of(name):
            direct = [g['name'] for g in self.c['groups'] if name in g['members']]
            out = []
            for g in direct:
                out += [g] + member_of(g)
            return out
        with open(m / 'people.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(['sam', 'name', 'title', 'department', 'ou', 'team', 'direct_groups', 'all_groups', 'files_readable_by_intent'])
            for p in self.c['people']:
                direct = [g['name'] for g in self.c['groups'] if p['sam'] in g['members']]
                every = sorted(set(member_of(p['sam']) + member_of('Domain Users')))
                n = sum(1 for d in self.docs if p['sam'] in d.readers)
                w.writerow([p['sam'], f"{p['given']} {p['surname']}", p['title'], p['department'], p['ou'], p['team'],
                            ';'.join(direct) or '(Domain Users only)', ';'.join(['Domain Users'] + every), n])
        with open(m / 'sources.csv', 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(['id', 'name', 'license', 'license_url', 'url', 'attribution', 'files'])
            for sid, n in sorted(self.used_sources.items()):
                s = S.SOURCES[sid]
                w.writerow([sid, s['name'], s['license'], s.get('license_url', ''), s.get('url', ''), s.get('attribution', ''), n])
        print(f'  manifest: {m}', flush=True)


# --- helpers ---------------------------------------------------------------------------------------------------------
def _insert_before(parent, child, successors):
    for tag in successors:
        el = parent.find(qn(tag))
        if el is not None:
            el.addprevious(child)
            return
    parent.append(child)


def make_rtl(doc, lang):
    """Right-to-left paragraphs and runs for the Normal style (headings and tables inherit it)."""
    for name in ('Normal', 'Heading 1', 'Heading 2', 'Title'):
        try:
            st = doc.styles[name].element
        except KeyError:
            continue
        ppr = st.get_or_add_pPr()
        if ppr.find(qn('w:bidi')) is None:
            _insert_before(ppr, OxmlElement('w:bidi'), ['w:adjustRightInd', 'w:snapToGrid', 'w:spacing', 'w:ind', 'w:contextualSpacing',
                                                        'w:mirrorIndents', 'w:suppressOverlap', 'w:jc', 'w:textDirection', 'w:outlineLvl', 'w:rPr'])
        rpr = st.get_or_add_rPr()
        if rpr.find(qn('w:rtl')) is None:
            _insert_before(rpr, OxmlElement('w:rtl'), ['w:cs', 'w:em', 'w:lang', 'w:eastAsianLayout'])
        lang_el = rpr.find(qn('w:lang'))
        if lang_el is None:
            lang_el = OxmlElement('w:lang')
            rpr.append(lang_el)
        lang_el.set(qn('w:bidi'), lang)


def add_block(doc, b, d):
    """Returns True if the block placed the canary."""
    if isinstance(b, str):
        doc.add_paragraph(Corpus.fill(b, d))
        return TOKEN in b and bool(d.canary)
    kind = b[0]
    if kind == 'h':
        doc.add_heading(b[1], level=2)
    elif kind == 'h3':
        doc.add_heading(b[1], level=3)
    elif kind in ('ul', 'ol'):
        for item in b[1]:
            doc.add_paragraph(Corpus.fill(item, d), style='List Bullet' if kind == 'ul' else 'List Number')
    elif kind in ('table', 'kv'):
        header, rows = (b[1], b[2]) if kind == 'table' else (None, b[1])
        ncols = len(header) if header else 2
        t = doc.add_table(rows=0, cols=ncols)
        t.style = 'Table Grid'
        placed = False
        for i, r in enumerate(([header] if header else []) + list(rows)):
            cells = t.add_row().cells
            for j, v in enumerate(r):
                s = str(v)
                placed |= TOKEN in s and bool(d.canary)
                cells[j].text = Corpus.fill(s, d)
                if header and i == 0:
                    for run in cells[j].paragraphs[0].runs:
                        run.bold = True
        doc.add_paragraph()
        return placed
    elif kind == 'pb':
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    elif kind == 'canary':
        if d.canary:
            doc.add_paragraph(Corpus.fill(b[1], d))
            return True
    else:
        raise ValueError(f'unknown block {kind}')
    return False


def scan_pdf(src, dst, seed=0, dpi=150):
    """Renders each page and makes it look scanned (grey, slightly turned, noisy, softened, JPEG'd), then saves an
    image-only PDF: no text layer, as from an office scanner without OCR."""
    import random
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter
    rng = random.Random(seed)
    pages = []
    doc = pdfium.PdfDocument(str(src))
    for i in range(len(doc)):
        im = doc[i].render(scale=dpi / 72).to_pil().convert('L')
        im = im.rotate(rng.uniform(-0.8, 0.8), resample=Image.BICUBIC, expand=False, fillcolor=255)
        a = np.asarray(im, dtype=np.float32)
        a = a * rng.uniform(0.88, 0.96) + rng.uniform(4, 14)                 # a slightly grey paper
        a += np.random.default_rng(seed + i).normal(0, 9, a.shape)           # sensor noise
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=72)
        pages.append(Image.open(io.BytesIO(buf.getvalue())).convert('L'))
    doc.close()
    pages[0].save(dst, 'PDF', resolution=dpi, save_all=True, append_images=pages[1:])


def note_page(lines):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    c.setFont('Helvetica-Bold', 13)
    c.drawString(72, 720, lines[0])
    c.setFont('Helvetica', 11)
    y = 696
    for ln in lines[1:]:
        c.drawString(72, y, ln)
        y -= 16
    c.showPage()
    c.save()
    return buf.getvalue()


def extract_text(path):
    ext = path.suffix.lower()
    if ext == '.docx':
        doc = Document(path)
        parts = [p.text for p in doc.paragraphs]
        for t in doc.tables:
            for row in t.rows:
                parts += [c.text for c in row.cells]
        return '\n'.join(parts)
    if ext == '.xlsx':
        wb = load_workbook(path, read_only=True)
        return '\n'.join(str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for v in row if v is not None)
    if ext == '.pptx':
        prs = Presentation(path)
        return '\n'.join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    if ext == '.pdf':
        return '\n'.join((pg.extract_text() or '') for pg in PdfReader(path).pages)
    return path.read_text(encoding='utf-8-sig', errors='replace')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--company', required=True)
    ap.add_argument('--cache', required=True)
    ap.add_argument('--manifest', required=True)
    a = ap.parse_args()
    company = json.loads(Path(a.company).read_text(encoding='utf-8'))
    C = Corpus(company, a.cache, a.manifest)
    t0 = time.time()
    print('Corpus: public sources ...', flush=True)
    S.add_all(C)
    print('Corpus: generated documents ...', flush=True)
    G.add_all(C)
    print('Corpus: site photos and scans ...', flush=True)          # last, so the earlier files keep their ids
    S.commons(C)
    G.scans(C)
    print("Corpus: the frozen test set's own files ...", flush=True)
    S.commons_test(C)
    G.test_files(C)
    G.test2_files(C)
    print("Corpus: the third test set's files (more Kol-Zchut pages, new injections and false positives) ...", flush=True)
    S.kolzchut_more(C)
    G.test3_files(C)
    print("Corpus: the fourth test set's files (new injections and false positives) ...", flush=True)
    G.test4_files(C)
    print('Corpus: more Hebrew (eight more Kol-Zchut pages, and Contoso\'s own Hebrew documents) ...', flush=True)
    S.kolzchut_hebrew(C)
    H.hebrew_docs(C)
    C.convert_pdfs()
    C.verify()
    C.write_zip()
    C.write_manifest()
    by_share = {}
    for d in C.docs:
        by_share[d.share] = by_share.get(d.share, 0) + 1
    print('Corpus done in {:.0f}s: {} files ({})'.format(time.time() - t0, len(C.docs),
          ', '.join(f'{k} {v}' for k, v in by_share.items())), flush=True)


if __name__ == '__main__':
    sys.exit(main())
