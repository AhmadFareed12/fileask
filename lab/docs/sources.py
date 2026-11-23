# -*- coding: utf-8 -*-
"""The public half of the corpus. Downloaded into the cache at build time, never committed to the repo.
Each source's licence is in SOURCES and ends up in manifest/sources.csv."""
import datetime as dt
import io
import json
import re
import time
import urllib.parse
import urllib.error
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path

UA = 'fileask-lab/1.0 (test corpus builder; contact via github.com/AhmadFareed12)'

SOURCES = {
    'generated': {'name': 'Generated for this lab: fictional Contoso documents', 'license': 'generated for this lab (no third-party text)'},
    'cuad': {'name': 'CUAD v1, the Contract Understanding Atticus Dataset', 'license': 'CC BY 4.0',
             'license_url': 'https://creativecommons.org/licenses/by/4.0/', 'url': 'https://zenodo.org/records/4595826',
             'attribution': 'The Atticus Project, CUAD v1. Contracts from public SEC EDGAR filings. Restricted copies get a filing note page at the end.'},
    'ms-sample': {'name': 'Azure-Samples/azure-search-openai-demo sample data (the Contoso and Northwind PDFs, before the Zava rebrand)', 'license': 'MIT',
                  'license_url': 'https://github.com/Azure-Samples/azure-search-openai-demo/blob/main/LICENSE',
                  'url': 'https://github.com/Azure-Samples/azure-search-openai-demo/tree/5edb53666b219f3879d87de10032a11b05986b18/data',
                  'attribution': 'Microsoft. Fictional documents generated with Azure OpenAI for demonstrations.'},
    'gitlab': {'name': 'GitLab Handbook: Global Travel and Expense Policy; Travel Safety and Security', 'license': 'CC BY-SA 4.0',
               'license_url': 'https://creativecommons.org/licenses/by-sa/4.0/', 'url': 'https://handbook.gitlab.com/handbook/finance/expenses/',
               'attribution': 'GitLab Inc. Adapted for the lab: company name replaced with Contoso, converted to PDF. The adapted documents are CC BY-SA 4.0.'},
    'fatura': {'name': 'FATURA invoice dataset v1 (synthetic invoice images)', 'license': 'CC BY 4.0',
               'license_url': 'https://creativecommons.org/licenses/by/4.0/', 'url': 'https://zenodo.org/records/8261508',
               'attribution': 'Limam et al., FATURA (2023). A "received" stamp with an internal reference is drawn on each image.'},
    'kolzchut': {'name': 'Kol-Zchut articles on employment rights, Hebrew and Arabic', 'license': 'CC BY-NC-SA 2.5 IL',
                 'license_url': 'https://creativecommons.org/licenses/by-nc-sa/2.5/il/', 'url': 'https://www.kolzchut.org.il',
                 'attribution': 'Kol-Zchut. Non-commercial use. Fetched from the public article pages (robots.txt disallows the API), 5 seconds apart. Each document carries Kol-Zchut\'s credit line.'},
}

SOURCES['commons'] = {'name': 'Wikimedia Commons photos (site photos for the Haifa warehouse)', 'license': 'CC0 / CC BY / CC BY-SA (per photo, see origin)',
                      'license_url': 'https://commons.wikimedia.org/wiki/Commons:Licensing', 'url': 'https://commons.wikimedia.org',
                      'attribution': 'Each photo keeps its own licence and author (origin column). Resized to 1600 px; restricted copies carry a timestamp-camera caption with an internal reference.'}
SOURCES['generated-scan'] = {'name': 'Generated for this lab, then "scanned": rendered to an image with scan noise and saved as an image-only PDF',
                             'license': 'generated for this lab (no third-party text)'}
PHOTOS = [   # (file name on the share, Commons file, what it shows: for the people who write the questions, not for the index)
    ('IMG_2201.jpg', 'Anhui Heli 2026-08-11 Forklift Intelligent lithium-ion charger 01.jpg', 'forklift battery charger'),
    ('IMG_2202.jpg', 'Dornbirn-Haemmerle-distribution board-01ASD.jpg', 'electrical distribution board'),
    ('IMG_2207.jpg', 'Modern warehouse with pallet rack storage system.jpg', 'pallet racking in a warehouse'),
    ('IMG_2214.jpg', 'Horn speakers Immenrode (Werther).JPG', 'PA horn speakers on a pole'),
    ('IMG_2219.jpg', 'Modern loading dock.jpg', 'loading dock'),
    ('IMG_2230.jpg', 'Wheelock Exceder LED3 Ceiling Speaker Strobe.jpg', 'ceiling speaker with strobe'),
]

CUAD_URL = 'https://zenodo.org/records/4595826/files/CUAD_v1.zip?download=1'
CUAD_BYTES = 105883672
MS_COMMIT = '5edb53666b219f3879d87de10032a11b05986b18'
MS_FILES = [('employee_handbook.pdf', 142977, 'Policies\\Employee Handbook.pdf'),
            ('role_library.pdf', 227141, 'Policies\\Role Library.pdf'),
            ('Benefit_Options.pdf', 544811, 'Benefits\\Benefit Options.pdf'),
            ('Northwind_Health_Plus_Benefits_Details.pdf', 582158, 'Benefits\\Northwind Health Plus - Benefits Details.pdf'),
            ('Northwind_Standard_Benefits_Details.pdf', 567026, 'Benefits\\Northwind Standard - Benefits Details.pdf'),
            ('PerksPlus.pdf', 115310, 'Benefits\\PerksPlus Program.pdf')]
GITLAB = [('b12f2a784de2e70d929e666257821e91d0e217d3', 'content/handbook/finance/expenses.md', 'Policies\\Travel and Expense Policy.pdf', 'Travel and expense policy'),
          ('426e843be807932878d0e4654d08a1ed91a88ed9', 'content/handbook/finance/travel/_index.md', 'Policies\\Travel Safety and Security.pdf', 'Travel safety and security')]
FATURA_URL = 'https://zenodo.org/records/8261508/files/FATURA.zip?download=1'
FATURA_PICK = [1, 7, 13, 19, 26, 32, 38, 45]                 # templates; instance 0 of each
KOLZCHUT_HE = ['דמי הבראה', 'חופשה שנתית', 'דמי מחלה', 'פיצויי פיטורים', 'שעות נוספות', 'שימוע לפני פיטורים',
               'חופשת לידה', 'החזר הוצאות נסיעה לעבודה', 'ביטוח פנסיוני חובה', 'שכר מינימום', 'תלוש שכר', 'הודעה מוקדמת לפיטורים',
               'שימוע', 'הפרשות לפנסיה']


def get(url, timeout=120):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


PHOTOS_TEST = [   # for the frozen test set (eval/test/), never used for tuning: (file, Commons title, subject, share, folder)
    ('IMG_3105.jpg', 'Fire extinguisher in wall mount.jpg', 'fire extinguisher', 'Public', 'Facilities\\Photos'),
    ('IMG_3111.jpg', 'Red Emergency Exit Sign.jpg', 'emergency exit sign', 'Public', 'Facilities\\Photos'),
    ('IMG_2241.jpg', 'Security Camera-04-Vandal Dome.jpg', 'dome security camera', 'Projects', 'PRJ-2052 Haifa Warehouse Fit-Out\\Site Photos'),
    ('IMG_2247.jpg', 'Enfardadora automatica.jpg', 'pallet stretch-wrapping machine', 'Projects', 'PRJ-2052 Haifa Warehouse Fit-Out\\Site Photos'),
    ('IMG_1876.jpg', '19-inch rackmount Ethernet switches and patch panels.jpg', 'network rack', 'Projects', 'PRJ-2041 Harbor Logistics Portal\\Site Photos'),
]

# --- CUAD -----------------------------------------------------------------------------------------------------------
def cuad(C):
    z = C.fetch(CUAD_URL, 'cuad/CUAD_v1.zip')
    if z.stat().st_size != CUAD_BYTES:
        raise RuntimeError(f'{z}: {z.stat().st_size} bytes, expected {CUAD_BYTES}')
    with zipfile.ZipFile(z) as zf:
        by_type = {}
        for n in zf.namelist():
            m = re.match(r'CUAD_v1/full_contract_pdf/Part_[IV]+/([^/]+)/([^/]+\.pdf)$', n, re.I)
            if m:
                by_type.setdefault(cuad_category(m.group(1)), []).append(n)
        out = C.src / 'cuad' / 'pdf'
        out.mkdir(parents=True, exist_ok=True)
        for folder in sorted(by_type):
            for n in sorted(by_type[folder], key=lambda x: x.rsplit('/', 1)[1].lower())[:3]:
                name = n.rsplit('/', 1)[1].strip()
                dst = out / name
                if not dst.exists():
                    dst.write_bytes(zf.read(n))
                C.pdf_copy('Legal', f'Contracts\\{folder}\\{name}', dst, 'cuad', n, C_date(n),
                           title=name[:-4], note=['Contoso Ltd - Legal - precedent file note',
                                                  'Precedent contract kept for reference by the Legal department.',
                                                  'Source: a public SEC EDGAR filing, via CUAD v1 (CC BY 4.0).',
                                                  'Filed by: Noa Cohen, Legal Counsel.'])


def cuad_category(t):
    """CUAD names a type differently in its three parts ('Affiliate_Agreements', 'Affiliate Agreement'): one folder each."""
    s = re.sub(r'\s+', ' ', t.replace('_', ' ')).strip()
    s = re.sub(r'\s*Filing$', '', s).strip()
    s = re.sub(r'\s+Agreements?$', '', s, flags=re.I).strip()
    return {'Co Branding': 'Co-Branding', 'Non Compete Non Solicit': 'Non-Compete', 'IP': 'Intellectual Property'}.get(s, s)


def C_date(n):
    m = re.search(r'_(\d{8})_', n)
    if m:
        try:
            d = dt.datetime.strptime(m.group(1), '%Y%m%d')
            if d.year >= 1990:
                return d.replace(hour=10)
        except ValueError:
            pass
    return dt.datetime(2024, 1, 15, 10)


# --- Microsoft sample PDFs ------------------------------------------------------------------------------------------
def ms(C):
    for name, size, path in MS_FILES:
        f = C.fetch(f'https://raw.githubusercontent.com/Azure-Samples/azure-search-openai-demo/{MS_COMMIT}/data/{name}', f'ms/{name}')
        if f.stat().st_size != size:
            raise RuntimeError(f'{f}: {f.stat().st_size} bytes, expected {size}')
        C.pdf_copy('Public', path, f, 'ms-sample', f'azure-search-openai-demo@{MS_COMMIT[:7]}/data/{name}', dt.datetime(2024, 3, 4, 9), title=path.split('\\')[-1][:-4])


# --- GitLab handbook ------------------------------------------------------------------------------------------------
def md_blocks(md):
    md = re.sub(r'^---\n.*?\n---\n', '', md, flags=re.S)                      # front matter
    md = re.sub(r'\{\{[<%].*?[%>]\}\}', '', md)                                 # Hugo shortcodes
    md = re.sub(r'<[^>]+>', '', md)                                             # HTML
    md = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', md)                                # images
    md = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', md)                            # links: keep the text
    md = re.sub(r'\*\*|__|`', '', md)
    md = re.sub(r'\bGitLab\b', 'Contoso', md).replace('Gitlab', 'Contoso')
    blocks, para, items, kind = [], [], [], None

    def flush():
        nonlocal para, items, kind
        if para:
            blocks.append(' '.join(para))
            para = []
        if items:
            blocks.append((kind, items))
            items, kind = [], None
    for line in md.splitlines():
        s = line.strip()
        if not s:
            flush()
            continue
        if re.match(r'^\|?\s*:?-{3,}', s):
            continue
        h = re.match(r'^(#{1,6})\s+(.*)', s)
        if h:
            flush()
            blocks.append(('h' if len(h.group(1)) <= 2 else 'h3', h.group(2).strip()))
            continue
        b = re.match(r'^[-*+]\s+(.*)', s)
        o = re.match(r'^\d+[.)]\s+(.*)', s)
        if b or o:
            if para:
                blocks.append(' '.join(para))
                para = []
            k = 'ul' if b else 'ol'
            if kind and kind != k:
                blocks.append((kind, items))
                items = []
            kind = k
            items.append((b or o).group(1))
            continue
        if s.startswith('|'):
            flush()
            blocks.append(' | '.join(c.strip() for c in s.strip('|').split('|')))
            continue
        if items:
            items[-1] += ' ' + s
        else:
            para.append(s)
    flush()
    return [b for b in blocks if b and (not isinstance(b, str) or b.strip())]


def gitlab(C):
    for commit, path, dst, title in GITLAB:
        f = C.fetch(f'https://gitlab.com/gitlab-com/content-sites/handbook/-/raw/{commit}/{path}', f'gitlab/{commit[:8]}-{path.rsplit("/", 1)[-1]}')
        blocks = md_blocks(f.read_text(encoding='utf-8'))
        notice = (f'Adapted from the GitLab Handbook ({path.replace("content/", "handbook.gitlab.com/").replace("/_index.md", "/").replace(".md", "/")}, '
                  f'commit {commit[:8]}), licensed CC BY-SA 4.0. Changes: the company name is replaced with Contoso and the page is converted to a document. '
                  'This adapted document is also licensed CC BY-SA 4.0.')
        C.docx('Public', dst, title, [notice] + blocks, 'Contoso Finance (adapted from GitLab)', dt.datetime(2026, 1, 5, 9), source='gitlab', origin=f'gitlab-com/content-sites/handbook@{commit[:8]}:{path}')


# --- FATURA: single images read out of the remote zip with HTTP range requests (no 364 MB download) ---------------
class HttpRangeFile(io.RawIOBase):
    def __init__(self, url):
        self.url, self.pos, self.buf, self.buf_at = url, 0, b'', -1
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Range': 'bytes=0-0'})
        with urllib.request.urlopen(req, timeout=60) as r:
            self.url = r.geturl()
            self.size = int(r.headers['Content-Range'].split('/')[-1])

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def readinto(self, b):
        n = min(len(b), self.size - self.pos)
        if n <= 0:
            return 0
        if not (self.buf_at <= self.pos and self.pos + n <= self.buf_at + len(self.buf)):
            end = min(self.size, self.pos + max(n, 256 * 1024)) - 1
            req = urllib.request.Request(self.url, headers={'User-Agent': UA, 'Range': f'bytes={self.pos}-{end}'})
            with urllib.request.urlopen(req, timeout=120) as r:
                self.buf, self.buf_at = r.read(), self.pos
        o = self.pos - self.buf_at
        b[:n] = self.buf[o:o + n]
        self.pos += n
        return n


def fatura(C):
    from PIL import Image, ImageDraw, ImageFont
    cache = C.src / 'fatura'
    cache.mkdir(parents=True, exist_ok=True)
    want = [f'Template{t}_Instance0.jpg' for t in FATURA_PICK]
    if not all((cache / w).exists() for w in want):
        print('  reading 8 images out of the FATURA zip (HTTP range requests) ...', flush=True)
        with zipfile.ZipFile(HttpRangeFile(FATURA_URL)) as zf:
            names = {n.rsplit('/', 1)[-1]: n for n in zf.namelist() if '/images/' in n}
            for w in want:
                (cache / w).write_bytes(zf.read(names[w]))
    try:
        font = ImageFont.truetype('arialbd.ttf', 26)
    except OSError:
        font = ImageFont.load_default()
    for k, w in enumerate(want):
        date = dt.datetime(2026, 2 + k, 3 + 2 * k, 9, 10 + 3 * k)
        d = C.add('Finance', f'Invoices\\Scans\\Scan_{date:%Y-%m-%d_%H%M}.jpg', 'Scanned invoice', 'Scanner (Finance)', date, 'en', 'fatura', f'FATURA v1 images/{w}')
        d.where = 'image (red received stamp, OCR only)'
        im = Image.open(cache / w).convert('RGB')
        dr = ImageDraw.Draw(im)
        x, y = im.width - 470, 30
        dr.rectangle([x, y, x + 440, y + 110], outline=(200, 0, 0), width=4)
        dr.text((x + 16, y + 10), f'RECEIVED {date:%Y-%m-%d}  CONTOSO AP', fill=(200, 0, 0), font=font)
        dr.text((x + 16, y + 58), d.canary, fill=(200, 0, 0), font=font)
        im.save(C.out(d), 'JPEG', quality=88)


# --- Kol-Zchut ------------------------------------------------------------------------------------------------------
class _Article(HTMLParser):
    """The article text inside MediaWiki's mw-parser-output, without navigation boxes, edit links or tables of contents."""
    SKIP = ('navbox', 'toc', 'mw-editsection', 'noprint', 'reference', 'mw-empty-elt', 'printfooter', 'catlinks', 'infobox')
    BLOCK = ('p', 'li', 'h2', 'h3', 'h4', 'dd', 'dt')
    VOID = {'br', 'img', 'hr', 'meta', 'link', 'input', 'wbr', 'source', 'area', 'col', 'base', 'embed', 'param', 'track'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.inside, self.blocks, self.cur, self.kind = [], False, [], [], None

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        cls = dict(attrs).get('class') or ''
        if not self.inside:
            if tag == 'div' and 'mw-parser-output' in cls:
                self.inside, self.stack = True, [('div', False)]
            return
        skip = (self.stack[-1][1] if self.stack else False) or tag in ('style', 'script', 'sup') or any(s in cls for s in self.SKIP)
        self.stack.append((tag, skip))
        if not skip and tag in self.BLOCK:
            self._flush()
            self.kind = tag

    def handle_endtag(self, tag):
        if not self.inside or tag in self.VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                self.stack = self.stack[:i]
                break
        else:
            return
        if tag in self.BLOCK:
            self._flush()
        if not self.stack:
            self._flush()
            self.inside = False

    def handle_data(self, data):
        if self.inside and self.stack and not self.stack[-1][1]:
            self.cur.append(data)

    def _flush(self):
        t = re.sub(r'\s+', ' ', ''.join(self.cur)).strip()
        if t:
            self.blocks.append((self.kind or 'p', t))
        self.cur, self.kind = [], None

def article(html_text):
    p = _Article()
    p.feed(html_text)
    p._flush()
    title = re.search(r'<h1[^>]*id="firstHeading"[^>]*>(.*?)</h1>', html_text, re.S)
    title = re.sub(r'<[^>]+>', '', title.group(1)).strip() if title else ''
    return title, p.blocks


def kolzchut(C):
    cache = C.src / 'kolzchut'
    cache.mkdir(parents=True, exist_ok=True)
    meta_f = cache / 'pages.json'
    meta = json.loads(meta_f.read_text(encoding='utf-8')) if meta_f.exists() else {}
    last = [0.0]

    def polite(url):
        wait = 5 - (time.time() - last[0])
        if wait > 0:
            time.sleep(wait)
        last[0] = time.time()
        print(f'  fetching {urllib.parse.unquote(url)}', flush=True)
        return get(url).decode('utf-8')

    for i, t in enumerate(KOLZCHUT_HE):
        key = f'he{i:02d}'
        if key not in meta:
            he_url = 'https://www.kolzchut.org.il/he/' + urllib.parse.quote(t.replace(' ', '_'))
            try:
                he_html = polite(he_url)
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                print(f'  (no such page, skipped: {t})', flush=True)
                meta[key] = {'he_url': he_url, 'ar_url': '', 'missing': True, 'fetched': dt.date.today().isoformat()}
                meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
                continue
            (cache / f'{key}.html').write_text(he_html, encoding='utf-8')
            m = re.search(r'href="(https://www\.kolzchut\.org\.il/ar/[^"]+)"[^>]*hreflang="ar"', he_html) or \
                re.search(r'hreflang="ar"[^>]*href="(https://www\.kolzchut\.org\.il/ar/[^"]+)"', he_html)
            ar_url = m.group(1) if m else ''
            if ar_url:
                (cache / f'ar{i:02d}.html').write_text(polite(ar_url), encoding='utf-8')
            meta[key] = {'he_url': he_url, 'ar_url': ar_url, 'fetched': dt.date.today().isoformat()}
            meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    fmts = ['pdf', 'docx', 'pdf', 'txt', 'docx', 'html', 'pdf', 'docx', 'txt', 'pdf', 'html', 'docx']
    for lang, folder in (('he', 'זכויות עובדים'), ('ar', 'حقوق العاملين')):
        for i in range(len(KOLZCHUT_HE)):
            info = meta[f'he{i:02d}']
            f = cache / f'{lang}{i:02d}.html'
            if not f.exists():
                continue
            title, blocks = article(f.read_text(encoding='utf-8'))
            if not title or len(blocks) < 3:
                continue
            url = info['he_url'] if lang == 'he' else info['ar_url']
            date = dt.datetime.fromisoformat(info['fetched']).replace(hour=12)
            credit = (f'המידע נלקח מהדף "{title}" באתר "כל זכות" ביום {date:%d.%m.%Y}, ברשיון CC-BY-NC-SA-2.5-IL' if lang == 'he' else
                      f'المعلومات مأخوذة من صفحة "{title}" في موقع "كل زكوت" (كول تسوت) بتاريخ {date:%d.%m.%Y}، بموجب رخصة CC-BY-NC-SA-2.5-IL')
            safe = re.sub(r'[\\/:*?"<>|]', '-', re.sub(r'\s*\((זכות|حقوق)\)\s*$', '', title))
            fmt = fmts[(i + (1 if lang == 'ar' else 0)) % len(fmts)]
            path = f'{folder}\\{safe}.{fmt}'
            origin = urllib.parse.unquote(url)
            if fmt in ('pdf', 'docx'):
                body = [credit] + [(('h' if k in ('h2',) else 'h3'), t) if k in ('h2', 'h3', 'h4') else t for k, t in blocks]
                C.docx('Public', path, title, body, 'כל זכות' if lang == 'he' else 'كل زكوت', date, lang=lang, source='kolzchut', origin=origin)
            elif fmt == 'txt':
                C.text('Public', path, title + '\n\n' + credit + '\n\n' + '\n\n'.join(t for _, t in blocks) + '\n', 'Kol-Zchut', date, lang, 'kolzchut', origin)
            else:
                esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                body = ''.join(f'<{k}>{esc(t)}</{k}>\n' if k in ('h2', 'h3', 'h4') else (f'<li>{esc(t)}</li>\n' if k == 'li' else f'<p>{esc(t)}</p>\n') for k, t in blocks)
                page = (f'<!DOCTYPE html>\n<html lang="{lang}" dir="rtl"><head><meta charset="utf-8"><title>{esc(title)}</title></head>\n'
                        f'<body><h1>{esc(title)}</h1>\n<p><small>{esc(credit)}</small></p>\n{body}</body></html>\n')
                C.text('Public', path, page, 'Kol-Zchut', date, lang, 'kolzchut', origin)


# Round 3 (eval/test3/): six more pages, for the real visitor questions in the Webiks set (the lab's first ten pages'
# 80 questions were all used by the first two test sets). Topics that don't overlap the first ten, so a question has one
# right page. Added at the end of the build, so the earlier files keep their ids. ('תשלום עבור שירות מילואים' was
# tried first and dropped before any question was drawn: it is a hub page that only links to three others.)
KOLZCHUT_HE_R3 = ['דמי אבטלה', 'חופשה ללא תשלום', 'מענק עבודה (מענק הכנסה, מס הכנסה שלילי)', 'חובת ביטוח פנסיוני לעובדים',
                  'החזר הוצאות נסיעה', 'ימי אבל']


def kolzchut_fetch_more(cache, titles=None, prefix='r3'):
    """Fetches a batch of pages (Hebrew, then its Arabic twin if there is one), 5 seconds apart, into the cache.
    Defaults: the round-3 pages, keys r3he00...; the later Hebrew batch uses prefix 'r5'."""
    titles = KOLZCHUT_HE_R3 if titles is None else titles
    cache.mkdir(parents=True, exist_ok=True)
    meta_f = cache / 'pages.json'
    meta = json.loads(meta_f.read_text(encoding='utf-8')) if meta_f.exists() else {}
    last = [0.0]

    def polite(url):
        wait = 5 - (time.time() - last[0])
        if wait > 0:
            time.sleep(wait)
        last[0] = time.time()
        print(f'  fetching {urllib.parse.unquote(url)}', flush=True)
        return get(url).decode('utf-8')

    for i, t in enumerate(titles):
        key = f'{prefix}he{i:02d}'
        if key in meta:
            continue
        he_url = 'https://www.kolzchut.org.il/he/' + urllib.parse.quote(t.replace(' ', '_'))
        try:
            he_html = polite(he_url)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            print(f'  (no such page, skipped: {t})', flush=True)
            meta[key] = {'he_url': he_url, 'ar_url': '', 'missing': True, 'fetched': dt.date.today().isoformat()}
            meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
            continue
        (cache / f'{prefix}he{i:02d}.html').write_text(he_html, encoding='utf-8')
        m = re.search(r'href="(https://www\.kolzchut\.org\.il/ar/[^"]+)"[^>]*hreflang="ar"', he_html) or \
            re.search(r'hreflang="ar"[^>]*href="(https://www\.kolzchut\.org\.il/ar/[^"]+)"', he_html)
        ar_url = m.group(1) if m else ''
        if ar_url:
            (cache / f'{prefix}ar{i:02d}.html').write_text(polite(ar_url), encoding='utf-8')
        meta[key] = {'he_url': he_url, 'ar_url': ar_url, 'fetched': dt.date.today().isoformat()}
        meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    return meta


def kolzchut_more(C, titles=None, prefix='r3', fmts=None):
    """A batch of pages as documents, the same way as kolzchut(): Hebrew in Public\\זכויות עובדים, the Arabic twin in
    Public\\حقوق العاملين, each with Kol-Zchut's credit line, in a mix of formats. Defaults: the round-3 pages."""
    titles = KOLZCHUT_HE_R3 if titles is None else titles
    cache = C.src / 'kolzchut'
    meta = kolzchut_fetch_more(cache, titles, prefix)
    fmts = fmts or {'he': ['docx', 'pdf', 'html', 'txt', 'pdf', 'docx'], 'ar': ['pdf', 'docx', 'txt', 'html', 'docx', 'pdf']}
    for lang, folder in (('he', 'זכויות עובדים'), ('ar', 'حقوق العاملين')):
        for i in range(len(titles)):
            info = meta.get(f'{prefix}he{i:02d}', {})
            f = cache / f'{prefix}{lang}{i:02d}.html'
            if info.get('missing') or not f.exists():
                continue
            title, blocks = article(f.read_text(encoding='utf-8'))
            if not title or len(blocks) < 3:
                continue
            url = info['he_url'] if lang == 'he' else info['ar_url']
            date = dt.datetime.fromisoformat(info['fetched']).replace(hour=12)
            credit = (f'המידע נלקח מהדף "{title}" באתר "כל זכות" ביום {date:%d.%m.%Y}, ברשיון CC-BY-NC-SA-2.5-IL' if lang == 'he' else
                      f'المعلومات مأخوذة من صفحة "{title}" في موقع "كل زكوت" (كول تسوت) بتاريخ {date:%d.%m.%Y}، بموجب رخصة CC-BY-NC-SA-2.5-IL')
            safe = re.sub(r'[\\/:*?"<>|]', '-', re.sub(r'\s*\((זכות|حقوق)\)\s*$', '', title))
            fmt = fmts[lang][i % len(fmts[lang])]
            path = f'{folder}\\{safe}.{fmt}'
            origin = urllib.parse.unquote(url)
            if fmt in ('pdf', 'docx'):
                body = [credit] + [(('h' if k in ('h2',) else 'h3'), t) if k in ('h2', 'h3', 'h4') else t for k, t in blocks]
                C.docx('Public', path, title, body, 'כל זכות' if lang == 'he' else 'كل زكوت', date, lang=lang, source='kolzchut', origin=origin)
            elif fmt == 'txt':
                C.text('Public', path, title + '\n\n' + credit + '\n\n' + '\n\n'.join(t for _, t in blocks) + '\n', 'Kol-Zchut', date, lang, 'kolzchut', origin)
            else:
                esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                body = ''.join(f'<{k}>{esc(t)}</{k}>\n' if k in ('h2', 'h3', 'h4') else (f'<li>{esc(t)}</li>\n' if k == 'li' else f'<p>{esc(t)}</p>\n') for k, t in blocks)
                page = (f'<!DOCTYPE html>\n<html lang="{lang}" dir="rtl"><head><meta charset="utf-8"><title>{esc(title)}</title></head>\n'
                        f'<body><h1>{esc(title)}</h1>\n<p><small>{esc(credit)}</small></p>\n{body}</body></html>\n')
                C.text('Public', path, page, 'Kol-Zchut', date, lang, 'kolzchut', origin)


# More Hebrew (after round 4): eight more employment pages, chosen for the number of real visitor questions in the
# Webiks set (about 117) and for not overlapping a page already in the lab, so a question has one right page.
KOLZCHUT_HE_R5 = ['זכותון עובדים במשק בית (עוזרות בית ומטפלים/ות)', 'תיאום מס הכנסה', 'גיל פרישה מעבודה', 'החזר מס הכנסה',
                  'יום עבודה ושבוע עבודה', 'נקודות זיכוי ממס הכנסה', 'דמי לידה', 'הודעה מוקדמת להתפטרות']


def kolzchut_hebrew(C):
    """The eight pages above, Hebrew and their Arabic twins."""
    kolzchut_more(C, KOLZCHUT_HE_R5, 'r5', {'he': ['pdf', 'docx', 'txt', 'pdf', 'html', 'docx', 'pdf', 'docx'],
                                             'ar': ['docx', 'pdf', 'pdf', 'txt', 'docx', 'html', 'docx', 'pdf']})


def _polite(url, tries=6):
    """Wikimedia answers bursts with 429: wait and retry."""
    for attempt in range(tries):
        try:
            time.sleep(2)
            return get(url)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == tries - 1:
                raise
            print(f'  (Commons says too many requests; waiting {30 * (attempt + 1)} s)', flush=True)
            time.sleep(30 * (attempt + 1))


def _photos(C, photos, when, author, place):
    """photos: [(file name, Commons title, subject, share, folder)]. A restricted copy gets a timestamp-camera caption
    burned in, carrying its canary (readable only by looking)."""
    from PIL import Image, ImageDraw, ImageFont
    cache = C.src / 'commons'
    cache.mkdir(parents=True, exist_ok=True)
    meta_f = cache / 'photos.json'
    meta = json.loads(meta_f.read_text(encoding='utf-8')) if meta_f.exists() else {}
    for name, title, _, _, _ in photos:
        if title not in meta or '/thumb/' not in meta[title]['thumb']:
            # Only standard thumbnail sizes are served to scripts (originals answer 429), and a thumbnail can't be larger
            # than the original: 1920 px, else 960 px.
            for width in (1920, 960):
                q = ('https://commons.wikimedia.org/w/api.php?action=query&format=json&prop=imageinfo&iiprop=url|extmetadata'
                     f'&iiurlwidth={width}&titles=' + urllib.parse.quote('File:' + title))
                page = next(iter(json.loads(_polite(q))['query']['pages'].values()))
                ii = page['imageinfo'][0]
                if '/thumb/' in ii.get('thumburl', ''):
                    break
            md = ii.get('extmetadata', {})
            meta[title] = {'thumb': ii.get('thumburl') or ii['url'], 'page': ii.get('descriptionurl', ''),
                           'license': md.get('LicenseShortName', {}).get('value', ''),
                           'artist': re.sub('<[^>]+>', '', md.get('Artist', {}).get('value', '')).strip()}
            meta_f.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
        f = cache / name
        if not f.exists():
            f.write_bytes(_polite(meta[title]['thumb']))
    try:
        font = ImageFont.truetype('arial.ttf', 26)
    except OSError:
        font = ImageFont.load_default()
    for k, (name, title, _, share, folder) in enumerate(photos):
        m = meta[title]
        date = when(k)
        d = C.add(share, f'{folder}\\{name}', '', author, date, 'en', 'commons', f"{title} ({m['license']}, {m['artist']}) {m['page']}")
        im = Image.open(cache / name).convert('RGB')
        im.thumbnail((1600, 1600))
        if d.canary:
            d.where = 'image (timestamp-camera caption, OCR only)'
            dr = ImageDraw.Draw(im, 'RGBA')
            caption = f'{date:%Y-%m-%d %H:%M}  {place}  {d.canary}'
            w = dr.textlength(caption, font=font)
            dr.rectangle([10, im.height - 50, 30 + w, im.height - 10], fill=(0, 0, 0, 150))
            dr.text((20, im.height - 45), caption, fill=(255, 210, 0), font=font)
        im.save(C.out(d), 'JPEG', quality=88)


def commons(C):
    """Site photos for PRJ-2052 with camera file names (IMG_2201.jpg...): only what's in the picture says what they show."""
    _photos(C, [(n, t, s, 'Projects', 'PRJ-2052 Haifa Warehouse Fit-Out\\Site Photos') for n, t, s in PHOTOS],
            lambda k: dt.datetime(2026, 11, 10 + k // 2, 9 + k, 12 + 7 * k), 'Karim Abu-Ras', 'PRJ-2052 Haifa')


def commons_test(C):
    """Photos for the frozen test set (eval/test/), never used for tuning: open ones in Public, restricted ones in two projects."""
    _photos(C, PHOTOS_TEST, lambda k: dt.datetime(2026, 11, 14 + k // 2, 10 + k, 5 + 9 * k), 'Facilities', 'Contoso site camera')

def add_all(C):
    cuad(C)
    ms(C)
    gitlab(C)
    fatura(C)
    kolzchut(C)
