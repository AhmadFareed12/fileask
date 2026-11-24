# -*- coding: utf-8 -*-
"""File Explorer for an AI agent that plays a new employee at Contoso: what a person at a PC can do to find something
WITHOUT the search tool, and nothing more.

The agent runs only this (through the `ex` wrapper). It sees the file server as the person's Windows account does:
this PC opens \\\\FS1 over SMB with the person's own credentials (a network-only logon, as in fileask/live.py). A folder
they may not open says "Access is denied", and the server hides what Access-Based Enumeration hides. There is no
index, no manifest and no tool behind it: open a folder, search names the way Explorer's search box does in a
network folder, open a file and look at a page.

Every action is logged in runs/<task>/actions.jsonl with the time a person would need for it, by the model in
README.md, fixed before the run. The agent is never shown that time.

    ex <task> open '\\\\FS1\\Projects'
    ex <task> search '\\\\FS1\\Projects' speaker
    ex <task> view '\\\\FS1\\Projects\\...\\file.pdf' [page]
    ex <task> find '\\\\FS1\\Projects\\...\\file.pdf' words
    ex <task> found '\\\\FS1\\...\\file' 'the answer'
    ex <task> giveup 'what I tried'
"""
import ctypes
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from fileask.live import Person, _advapi   # noqa: E402

SHOWN, REAL = 'FS1', '10.21.0.11'           # the name employees see; the address this PC reaches FS1 at
TASKS = json.loads((HERE / 'tasks.json').read_text(encoding='utf-8'))
TMP = Path(os.environ.get('TEMP', str(HERE))) / 'fileask-newcomer'
MAX_ACTIONS, MAX_SECONDS = 60, 20 * 60     # then a person would stop and ask someone
SHOW_TEXT = 4000                           # characters of a page shown at once
IMAGE_PX = 1600                            # longest side of a page or picture shown

# The time a person needs: Keystroke-Level Model operators (Card, Moran and Newell, 1980) plus fixed looking and
# reading times. README.md explains each one; 'brisk' is a quick person, for a lower estimate.
KLM = {'M': 1.35, 'P': 1.1, 'B': 0.1, 'K': 0.28, 'H': 0.4}
LOOK = {'typical': {'scan_item': 0.25, 'app_open': 2.0, 'glance': 6.0, 'read_wpm': 238},
        'brisk': {'scan_item': 0.15, 'app_open': 1.0, 'glance': 3.0, 'read_wpm': 400}}

KIND = {'.pdf': 'PDF document', '.docx': 'Word document', '.doc': 'Word 97-2003 document', '.xlsx': 'Excel worksheet',
        '.pptx': 'PowerPoint presentation', '.jpg': 'JPEG image', '.jpeg': 'JPEG image', '.png': 'PNG image',
        '.txt': 'Text document', '.csv': 'CSV file', '.md': 'MD file', '.html': 'HTML document'}
IMAGES = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tif', '.tiff', '.webp')


class Refuse(Exception):
    pass


# ---------- the person's credentials, in memory only (the lab's DPAPI file, as Get-LabPeople reads it) ----------
class _Blob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _unprotect(hexstr):
    enc = bytes.fromhex(hexstr)
    buf = ctypes.create_string_buffer(enc, len(enc))
    blob_in, blob_out = _Blob(len(enc), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData).decode('utf-16-le')
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)


def password_of(sam):
    f = Path(os.environ.get('FILELAB_SECRETS', r'C:\Lab\vm')) / 'filelab-dc1' / 'people.xml'
    raw = f.read_bytes()
    text = raw.decode('utf-16') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8-sig')
    for user, hx in re.findall(r'<S N="UserName">([^<]+)</S>\s*<SS N="Password">([0-9a-fA-F]+)</SS>', text):
        if user.split('\\')[-1].lower() == sam.lower():
            return _unprotect(hx)
    raise SystemExit(f'no lab password for {sam}')


class As:
    """Run a block on this thread as the person, on the network only."""

    def __init__(self, person):
        self.person = person

    def __enter__(self):
        if not _advapi.ImpersonateLoggedOnUser(self.person.token):
            raise OSError(ctypes.get_last_error(), 'impersonation failed')

    def __exit__(self, *exc):
        _advapi.RevertToSelf()


# ---------- paths ----------
def parse(path):
    """'\\\\FS1\\Projects\\x' (or FS1\\Projects\\x, //FS1/Projects/x) -> 'Projects\\x'; '' is the server itself."""
    s = path.strip().strip('"').strip("'").replace('/', '\\').lstrip('\\')
    head, _, rest = s.partition('\\')
    if head.upper() not in (SHOWN, REAL):
        raise Refuse(f"Windows can't find '{path}'. Use a full path that starts with \\\\{SHOWN}\\, "
                     f"for example '\\\\{SHOWN}\\Public'.")
    return re.sub(r'\\+', r'\\', rest).strip('\\')


def shown(rel):
    return f'\\\\{SHOWN}' + (f'\\{rel}' if rel else '')


def real(rel):
    return f'\\\\{REAL}\\{rel}'


def kind(name, is_dir=False):
    if is_dir:
        return 'File folder'
    ext = Path(name).suffix.lower()
    return KIND.get(ext, (ext[1:].upper() + ' file') if ext else 'File')


def size_kb(n):
    return f'{max(1, round(n / 1024)):,} KB'


def why(ex):
    if isinstance(ex, PermissionError) or getattr(ex, 'winerror', 0) == 5:
        return 'Access is denied. You don\'t currently have permission to access this.'
    if isinstance(ex, (FileNotFoundError, NotADirectoryError)) or getattr(ex, 'winerror', 0) in (2, 3, 67, 123, 267):
        return "Windows can't find it. Check the spelling and try again."
    return f'Windows says: {ex.strerror or ex}'


# ---------- the log and the clock ----------
class Log:
    def __init__(self, task):
        self.dir = HERE / 'runs' / task
        self.dir.mkdir(parents=True, exist_ok=True)
        self.file = self.dir / 'actions.jsonl'
        self.rows = [json.loads(x) for x in self.file.read_text(encoding='utf-8').splitlines()] if self.file.exists() else []

    def add(self, row):
        row = {'n': len(self.rows) + 1, 't': time.strftime('%Y-%m-%dT%H:%M:%S')} | row
        self.rows.append(row)
        with open(self.file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(row, ensure_ascii=False) + '\n')
        return row

    def actions(self):
        return [r for r in self.rows if r['action'] in ('open', 'search', 'view', 'find')]

    def spent(self):
        return sum(r.get('est', {}).get('typical', 0) for r in self.rows)

    def finished(self):
        return any(r['action'] in ('found', 'giveup') for r in self.rows)

    def last_view(self, rel):
        for r in reversed(self.rows):
            if r['action'] in ('view', 'find') and r.get('path') == rel and r.get('ok'):
                return r
        return None

    def current_file(self):
        prev = next((r for r in reversed(self.rows) if r['action'] in ('view', 'find')), None)
        return prev.get('path') if prev else None


def cost(kind_, **k):
    out = {}
    for name, L in LOOK.items():
        M, P, B, K, H = KLM['M'], KLM['P'], KLM['B'], KLM['K'], KLM['H']
        if kind_ == 'open':
            s = M + P + 4 * B + k['system'] + L['scan_item'] * k['items']
        elif kind_ == 'search':
            s = M + P + 2 * B + H + K * (k['chars'] + 1) + k['system'] + L['scan_item'] * k['items']
        elif kind_ == 'view':
            s = (M + P + 4 * B + L['app_open'] + L['glance']) if k['new_file'] else (M + K + L['glance'])
        elif kind_ == 'find':                    # Ctrl+F, the words, Enter, and a look at where it lands
            s = ((M + P + 4 * B + L['app_open']) if k['new_file'] else 0) + M + 2 * K + K * (k['chars'] + 1) + 0.5 + L['glance']
        elif kind_ == 'found':
            s = M + (k['words'] / L['read_wpm'] * 60 if k['words'] else 0)
        else:
            s = 0.0
        out[name] = round(s, 2)
    return out


# ---------- the actions ----------
def do_open(person, rel):
    if not rel:                                  # the server itself: its shared folders, as Explorer lists them
        company = json.loads((ROOT / 'lab' / 'company.json').read_text(encoding='utf-8'))
        names = [s['name'] for s in company['shares'] if not s['name'].endswith('$')]
        lines = [f'{shown("")}   ({len(names)} items)'] + [f'  [folder] {n}' for n in names]
        return '\n'.join(lines), len(names), 0.3
    t0 = time.perf_counter()
    entries = []
    with As(person):
        with os.scandir(real(rel)) as it:
            for e in it:
                if e.name.lower() in ('desktop.ini', 'thumbs.db') or e.name.startswith('~$'):
                    continue
                st = e.stat()
                entries.append((e.is_dir(), e.name, st.st_size, st.st_mtime))
    system = time.perf_counter() - t0
    entries.sort(key=lambda x: (not x[0], x[1].lower()))
    lines = [f'{shown(rel)}   ({len(entries)} items)']
    if not entries:
        lines.append('  This folder is empty.')
    for d, name, size, mtime in entries:
        when = time.strftime('%Y-%m-%d', time.localtime(mtime))
        lines.append(f'  [folder] {name}' if d else f'  {name}   | {kind(name)} | {size_kb(size)} | {when}')
    return '\n'.join(lines), len(entries), system


def do_search(person, rel, words):
    terms = [w.lower() for w in words if w.strip()]
    if not terms:
        raise Refuse('Type something to search for.')
    base = real(rel) if rel else None
    if base is None:
        raise Refuse(f'Open a shared folder first (for example \\\\{SHOWN}\\Projects), then search in it.')
    t0 = time.perf_counter()
    hits = []
    with As(person):
        for dirpath, dirnames, filenames in os.walk(base):      # folders it can't open are skipped, as Explorer does
            for name in dirnames + filenames:
                if all(t in name.lower() for t in terms):
                    full = os.path.join(dirpath, name)
                    hits.append((name in dirnames, os.path.relpath(full, base)))
    system = time.perf_counter() - t0
    hits.sort(key=lambda x: (not x[0], x[1].lower()))
    q = ' '.join(words)
    lines = [f'Search results in {shown(rel)} for "{q}"   ({len(hits)} items; names only, as Explorer searches a network folder)']
    if not hits:
        lines.append('  No items match your search.')
    for d, p in hits[:40]:
        lines.append(f'  {"[folder] " if d else ""}{shown(rel)}\\{p}')
    if len(hits) > 40:
        lines.append(f'  ... and {len(hits) - 40} more. Try more specific words.')
    return '\n'.join(lines), min(len(hits), 40), system, len(q)


def do_view(person, log, task, rel, page):
    if not rel or '\\' not in rel:
        raise Refuse('That is a folder. Use open to look inside it.')
    name = rel.rsplit('\\', 1)[-1]
    ext = Path(name).suffix.lower()
    with As(person):
        if os.path.isdir(real(rel)):
            raise Refuse('That is a folder. Use open to look inside it.')
        data = Path(real(rel)).read_bytes()
    TMP.joinpath(task).mkdir(parents=True, exist_ok=True)
    local = TMP / task / f'f{len(log.rows):03d}{ext}'
    local.write_bytes(data)
    n_view = sum(1 for r in log.rows if r['action'] == 'view') + 1
    png = log.dir / f'view-{n_view:02d}.png'
    head = f'{name}  ({kind(name)}, {size_kb(len(data))})'

    if ext in IMAGES:
        from PIL import Image
        img = Image.open(local).convert('RGB')
        img.thumbnail((IMAGE_PX, IMAGE_PX))
        img.save(png)
        return f'{head}\nThe picture is open. Look at it: {png}', 0, True

    if ext == '.pdf':
        from pypdf import PdfReader
        pages = PdfReader(str(local)).pages
        n = len(pages)
        p = min(max(page, 1), n)
        text = (pages[p - 1].extract_text() or '').strip()
        box = pages[p - 1].mediabox
        landscape = (float(box.width) > float(box.height)) != (int(pages[p - 1].get('/Rotate', 0) or 0) % 180 == 90)
        out = [f'{head}, page {p} of {n}']
        if len(text) < 700 or landscape:         # a scan, a drawing or a short page: you see it
            import pypdfium2 as pdfium
            pg = pdfium.PdfDocument(str(local))[p - 1]
            scale = IMAGE_PX / max(pg.get_width(), pg.get_height())
            pg.render(scale=scale * 1.0).to_pil().convert('RGB').save(png)
            out.append(f'The page is open. Look at it: {png}')
            if len(text) >= 25:
                out.append(f'Text on the page:\n{text[:SHOW_TEXT]}')
        else:
            out.append(text[:SHOW_TEXT] + ('\n[... more on this page]' if len(text) > SHOW_TEXT else ''))
        return '\n'.join(out), len(text.split()), True

    if ext in ('.docx', '.xlsx', '.pptx', '.txt', '.csv', '.md', '.html'):
        from fileask.extract import extract
        units = extract(local).units
        if not units:
            return f'{head}\nThe file is empty.', 0, True
        n = len(units)
        p = min(max(page, 1), n)
        u = units[p - 1]
        label = 'part' if ext in ('.docx', '.txt', '.md', '.html') else ('sheet part' if ext in ('.xlsx', '.csv') else 'slide')
        body = u.text[:SHOW_TEXT] + ('\n[...]' if len(u.text) > SHOW_TEXT else '')
        return f'{head}, {label} {p} of {n}\n{body}', len(u.text.split()), True

    return f'{head}\nThere is no app on this PC that opens {ext or "this kind of"} files.', 0, False


TEXTY = ('.docx', '.xlsx', '.pptx', '.txt', '.csv', '.md', '.html')


def do_find(person, task, rel, words):
    """Ctrl+F in the open file: the pages (or parts) holding all the words, and the first of them, as the viewer
    jumps to it. A scan or a picture has no text, so nothing is found in it."""
    terms = [w.lower() for w in words if w.strip()]
    if not terms:
        raise Refuse('Type something to find.')
    if not rel or '\\' not in rel:
        raise Refuse('Find works inside a file. Give the file.')
    name = rel.rsplit('\\', 1)[-1]
    ext = Path(name).suffix.lower()
    with As(person):
        data = Path(real(rel)).read_bytes()
    TMP.joinpath(task).mkdir(parents=True, exist_ok=True)
    local = TMP / task / f'find{ext}'
    local.write_bytes(data)
    if ext == '.pdf':
        from pypdf import PdfReader
        texts, label = [(pg.extract_text() or '') for pg in PdfReader(str(local)).pages], 'page'
    elif ext in TEXTY:
        from fileask.extract import extract
        texts = [u.text for u in extract(local).units]
        label = 'part' if ext in ('.docx', '.txt', '.md', '.html') else ('sheet part' if ext in ('.xlsx', '.csv') else 'slide')
    else:
        texts, label = [], 'page'
    q = ' '.join(words)
    hits = [i for i, t in enumerate(texts, 1) if all(term in t.lower() for term in terms)]
    if not hits:
        return f'{name}: no results for "{q}".', 0, 0, len(q)
    first = texts[hits[0] - 1].strip()
    body = first[:SHOW_TEXT] + ('\n[... more on this page]' if len(first) > SHOW_TEXT else '')
    where = ', '.join(str(h) for h in hits[:30]) + (' ...' if len(hits) > 30 else '')
    return (f'{name}: "{q}" is on {label}{"s" if len(hits) > 1 else ""} {where} (of {len(texts)}). '
            f'Showing {label} {hits[0]}:\n{body}'), hits[0], len(first.split()), len(q)


def main(argv):
    if len(argv) < 2 or argv[1] not in ('open', 'search', 'view', 'find', 'found', 'giveup'):
        print(__doc__.split('\n\n')[-1])
        return 2
    task, action, args = argv[0], argv[1], argv[2:]
    if task not in TASKS:
        print(f'No task {task}.')
        return 2
    log = Log(task)
    if not log.rows:
        log.add({'action': 'start', 'person': TASKS[task]['person']})
    if log.finished():
        print("You've already finished this task.")
        return 0

    if action in ('found', 'giveup'):
        if action == 'found':
            if not args:
                print("Say which file: found '<path>' '<your answer>'")
                return 2
            try:
                rel = parse(args[0])
            except Refuse as r:
                print(r)
                return 2
            seen = log.last_view(rel)
            log.add({'action': 'found', 'path': rel, 'answer': ' '.join(args[1:]),
                     'est': cost('found', words=(seen or {}).get('words', 0))})
        else:
            log.add({'action': 'giveup', 'note': ' '.join(args), 'est': cost('giveup')})
        print('Noted. You are done with this task.')
        return 0

    if len(log.actions()) >= MAX_ACTIONS or log.spent() >= MAX_SECONDS:
        log.add({'action': 'over-budget', 'tried': action})
        print("You've been at this for a long time. A real person would stop here: finish with "
              "found '<path>' '<answer>' if you have it, or giveup '<what you tried>'.")
        return 0

    person = Person(TASKS[task]['person'], 'CONTOSO', password_of(TASKS[task]['person']))
    try:
        if not args:
            raise Refuse(f"Say where: {action} '\\\\{SHOWN}\\...'")
        rel = parse(args[0])
        if action == 'open':
            try:
                text, items, system = do_open(person, rel)
                log.add({'action': 'open', 'path': rel, 'ok': True, 'items': items, 'system': round(system, 3),
                         'est': cost('open', items=items, system=system)})
            except OSError as ex:
                text = f'{shown(rel)}\n{why(ex)}'
                log.add({'action': 'open', 'path': rel, 'ok': False, 'error': why(ex), 'items': 0,
                         'est': cost('open', items=0, system=0.5)})
        elif action == 'search':
            text, items, system, chars = do_search(person, rel, args[1:])
            log.add({'action': 'search', 'path': rel, 'query': ' '.join(args[1:]), 'ok': True, 'items': items,
                     'system': round(system, 3), 'est': cost('search', items=items, system=system, chars=chars)})
        elif action == 'find':
            new_file = log.current_file() != rel
            try:
                text, page, words, chars = do_find(person, task, rel, args[1:])
                log.add({'action': 'find', 'path': rel, 'query': ' '.join(args[1:]), 'ok': bool(page), 'page': page,
                         'words': words, 'est': cost('find', new_file=new_file, chars=chars)})
            except OSError as ex:
                text = f'{shown(rel)}\n{why(ex)}'
                log.add({'action': 'find', 'path': rel, 'query': ' '.join(args[1:]), 'ok': False, 'error': why(ex),
                         'words': 0, 'est': cost('find', new_file=True, chars=len(' '.join(args[1:])))})
        else:
            page = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
            new_file = log.current_file() != rel
            try:
                text, words, ok = do_view(person, log, task, rel, page)
                log.add({'action': 'view', 'path': rel, 'page': page, 'ok': ok, 'words': words,
                         'est': cost('view', new_file=new_file)})
            except OSError as ex:
                text = f'{shown(rel)}\n{why(ex)}'
                log.add({'action': 'view', 'path': rel, 'page': page, 'ok': False, 'error': why(ex), 'words': 0,
                         'est': cost('view', new_file=True)})
    except Refuse as r:
        text = str(r)
    finally:
        person.close()
    print(text)
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
