# -*- coding: utf-8 -*-
"""The journey of a question: explainer films drawn from one real question, captured in the lab by
demo/journey-capture.ps1 (<cache>/journey: trace-yousef.json, trace-lina.json, the PCs' own screens).
Every number and every panel marked REAL comes from that capture, the index or the measurements; the rest is
labelled as a diagram.

    A  journey      "The journey of a question", about 2:20, with the request held open on the file server while
                    the GPU box's own waiting request carries the jobs
    B  indexing     "How files become searchable", about 0:55
    C  reader       "What the reader sees", about 0:40: the real rules, passages and JSON
    E  social       film A in 45 seconds
       short        film A in about a minute, for the long film (edit.py)
    A and E also with Hebrew captions (journey-he, social-he).

    python demo/journey.py preview            # one still per scene, into demo/media/journey-preview, and a contact sheet
    python demo/journey.py render [names]     # the films into demo/media (default: all)

Needs, besides what edit.py needs (Pillow, imageio-ffmpeg, numpy, pypdfium2): python-bidi and arabic-reshaper, for the
Hebrew captions and the Arabic file names (this Pillow has no text layout engine): pip install python-bidi arabic-reshaper"""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from fileask.config import ACL_SNAPSHOT, CACHE, CORPUS, INDEX  # noqa: E402
from explainer import (ACCENT, BAR, BG, BOX, EDGE, ENC, FF, FPS, GREEN, H, INK, MUTE, RED, SOFT, TEAL, W,  # noqa: E402
                       ease, font, lines_of, mix)

J = CACHE / 'journey'
MEDIA = HERE / 'media'
YOUSEF, LINA_C = (47, 91, 234), (180, 35, 122)
AMBER, PANEL, CHIP = (251, 191, 36), (15, 23, 41), (30, 41, 59)


# --- the capture --------------------------------------------------------------------------------------------------
def load_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


class Capture:
    """One traced question, with the moments the films need, in ms from the file server's first contact."""

    def __init__(self, path):
        d = self.d = load_json(path)
        self.question = d['question']
        self.reply = d['reply']
        self.T = d['reply']['timings']
        conn = d.get('connection') or []
        acc = [i for i, e in enumerate(conn) if e.get('reply') == 'accepted']
        self.accepted = conn[acc[-1]] if acc else None
        self.challenge = next((conn[i] for i in range((acc[-1] if acc else len(conn)) - 1, -1, -1)
                               if conn[i].get('reply', '').startswith('401')), None)
        self.jobs = {j['kind']: j for j in d.get('jobs', [])}
        st = d.get('steps_ms', {})
        self.signin_ms = round(self.T.get('signin_s', 0) * 1000, 2)
        self.perm = st.get('permissions', [self.signin_ms, self.signin_ms])
        self.search = st.get('search', self.perm)
        self.live = st.get('live_check', self.search)
        self.answer_step = st.get('answer', self.live)
        self.sent = d.get('reply_sent_ms') or self.answer_step[1]
        self.total_s = self.T.get('server_total_s', self.sent / 1000)

    def job(self, kind):
        return self.jobs.get(kind, {'queued_ms': 0, 'sent_ms': 0, 'back_ms': 0, 'gpu_ms': 0, 'queue_network_ms': 0})


def snapshot_shares():
    snap = load_json(ACL_SNAPSHOT)
    return Counter(f['share'] for f in snap['files'])


def ms_fmt(ms):
    if ms is None:
        return '-'
    if ms < 10:
        return f'{ms:.1f} ms'
    if ms < 1000:
        return f'{ms:.0f} ms'
    return f'{ms / 1000:.2f} s'


def short_name(path):
    return path.split('\\')[-1]


# --- drawing --------------------------------------------------------------------------------------------------------
def rbox(d, b, r=16, **kw):
    x, y, w, h = b
    d.rounded_rectangle([x, y, x + w, y + h], radius=r, **kw)


def vis(s):
    """Hebrew and Arabic in visual order (and Arabic's letters joined): Pillow here has no text layout engine."""
    if not any('֐' <= ch <= 'ۿ' for ch in s):
        return s
    from bidi import get_display
    if any('؀' <= ch <= 'ۿ' for ch in s):
        import arabic_reshaper
        s = arabic_reshaper.reshape(s)
    return get_display(s)


def text_at(d, xy, s, size=20, weight='regular', fill=INK, anchor=None):
    d.text(xy, vis(s), font=font(size, weight), fill=fill, anchor=anchor)


def tick(d, x, y, col, s=18):
    d.line([(x, y + s * 0.55), (x + s * 0.38, y + s * 0.92), (x + s, y + s * 0.08)], fill=col, width=4, joint='curve')


def cross(d, x, y, col, s=18):
    d.line([(x, y), (x + s, y + s)], fill=col, width=4)
    d.line([(x + s, y), (x, y + s)], fill=col, width=4)


def wrap(d, x, y, s, size, fill, width, weight='regular', gap=1.3, max_lines=99):
    fnt = font(size, weight)
    for i, line in enumerate(lines_of(d, s, fnt, width)):
        if i >= max_lines:
            break
        d.text((x, y), line, font=fnt, fill=fill)
        y += int(size * gap)
    return y


def fit(d, s, size, width, weight='regular'):
    """s, cut with an ellipsis to fit width."""
    fnt = font(size, weight)
    if d.textlength(s, font=fnt) <= width:
        return s
    while s and d.textlength(s + '…', font=fnt) > width:
        s = s[:-1]
    return s.rstrip() + '…'


def pill(d, x, y, s, size, bg, fg, weight='semi'):
    w = d.textlength(s, font=font(size, weight))
    d.rounded_rectangle([x, y, x + w + 28, y + size + 16], radius=(size + 16) // 2, fill=bg)
    d.text((x + 14, y + 6), s, font=font(size, weight), fill=fg)
    return x + w + 28


def lerp(a, b, p):
    return a + (b - a) * p


def along(points, p):
    """The point at fraction p of a polyline."""
    p = max(0.0, min(1.0, p))
    segs = [((x1, y1), (x2, y2), abs(x2 - x1) + abs(y2 - y1)) for (x1, y1), (x2, y2) in zip(points, points[1:])]
    total = sum(s[2] for s in segs) or 1
    left = p * total
    for a, b, n in segs:
        if left <= n or (a, b, n) == segs[-1]:
            f = 0 if n == 0 else min(1.0, left / n)
            return lerp(a[0], b[0], f), lerp(a[1], b[1], f)
        left -= n
    return points[-1]


def keyed(t, keys):
    """A value from (time, value) keyframes, linear between them."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            return lerp(v0, v1, (t - t0) / (t1 - t0) if t1 > t0 else 1)
    return keys[-1][1]


# --- the map --------------------------------------------------------------------------------------------------------
DC = (60, 104, 320, 84)
PC = (60, 236, 320, 236)
FS = (560, 150, 800, 322)
GPU = (1540, 236, 320, 236)
LY = 354                                           # the lines' height
PC_R, FS_L, FS_R, GPU_L = (380, LY), (560, LY), (1360, LY), (1540, LY)
QUEUE = (1240, 326, 104, 56)
QC = (QUEUE[0] + QUEUE[2] // 2, QUEUE[1] + QUEUE[3] // 2)
WORK = (880, 404)                                  # where a card sits while the file server works on it
CHIPS = ['sign-in', 'permissions', 'search', 'live check']
CHIP_X, CHIP_Y, CHIP_W, CHIP_H = [584 + i * 158 for i in range(4)], 252, 146, 40
MODELS = [('embed', 'bge-m3 · embeddings'), ('rerank', 'reranker'), ('answer', 'Gemma 4 E4B · the reader')]


def machine(d, b, title, sub, a, lit, size=28, edge_col=None):
    if a <= 0:
        return
    x, y, w, h = b
    y += int((1 - min(1, a / 0.999)) * 14)
    d.rounded_rectangle([x, y, x + w, y + h], radius=18, fill=mix(BOX, a), outline=mix(ACCENT if lit else (edge_col or EDGE), a),
                        width=3 if lit else 2)
    d.text((x + 20, y + 14), title, font=font(size, 'bold'), fill=mix(INK, a))
    d.text((x + 20, y + 22 + size), sub, font=font(19), fill=mix(MUTE, a))


def card(d, s, xy, col=TEAL, a=1.0, size=19, sub=None):
    """The question, or what it has become: a small card travelling the lines."""
    if a <= 0:
        return
    fnt = font(size, 'semi')
    w = d.textlength(s, font=fnt) + 30
    if sub:
        w = max(w, d.textlength(sub, font=font(15)) + 30)
    h = 44 if not sub else 64
    x, y = xy[0] - w / 2, xy[1] - h / 2
    d.rounded_rectangle([x + 3, y + 4, x + w + 3, y + h + 4], radius=12, fill=mix((5, 9, 18), a))
    d.rounded_rectangle([x, y, x + w, y + h], radius=12, fill=mix(CHIP, a), outline=mix(col, a), width=2)
    d.text((x + 15, y + 10), s, font=fnt, fill=mix(INK, a))
    if sub:
        d.text((x + 15, y + 38), sub, font=font(15), fill=mix(col, a))


class MapState:
    def __init__(self, **kw):
        self.show = kw.get('show', {'dc': 1, 'pc': 1, 'fs': 1, 'gpu': 1})
        self.lit = kw.get('lit', ())
        self.chip = kw.get('chip')
        self.model = kw.get('model')
        self.held = kw.get('held', 0.0)            # Yousef's request, held open on the file server
        self.poll = kw.get('poll', 0.0)            # the GPU box's own waiting request
        self.dc = kw.get('dc', 0.0)                # the dotted line to the domain controller
        self.queue = kw.get('queue', 0.0)
        self.pc = kw.get('pc', 'idle')             # idle, typed, asked, answer
        self.lines = kw.get('lines', 1.0)
        self.t = kw.get('t', 0.0)
        self.person = kw.get('person', ("Yousef's PC", 'CLIENT1 · Ask Contoso', YOUSEF))


def draw_map(d, s, cap):
    dim = 0.55 if s.lit else 1.0
    al = {k: s.show.get(k, 0) * (1.0 if (k in s.lit or not s.lit) else dim) for k in ('dc', 'pc', 'fs', 'gpu')}
    # the lines first, under the machines
    la = s.lines * min(s.show.get('pc', 0), s.show.get('fs', 0))
    if la > 0:
        d.line([PC_R, FS_L], fill=mix(EDGE, la), width=3)
        text_at(d, (470, LY - 52), 'Windows sign-in', 16, 'semi', mix(MUTE, la), 'mm')
        text_at(d, (470, LY - 32), '(Kerberos) · HTTP', 15, 'regular', mix(MUTE, la), 'mm')
    lg = s.lines * min(s.show.get('fs', 0), s.show.get('gpu', 0))
    if lg > 0:
        d.line([FS_R, GPU_L], fill=mix(EDGE, lg), width=3)
        text_at(d, (1450, LY - 52), 'jobs, signed', 16, 'semi', mix(MUTE, lg), 'mm')
        text_at(d, (1450, LY - 32), 'by the GPU box (HMAC)', 15, 'regular', mix(MUTE, lg), 'mm')
    if s.dc > 0:                                   # the ticket's origin: once, then kept by Windows
        for yy in range(DC[1] + DC[3] + 4, PC[1] - 2, 9):
            d.line([(220, yy), (220, yy + 4)], fill=mix(AMBER, s.dc), width=3)
        text_at(d, (236, DC[1] + DC[3] + 10), 'his ticket for FS1: issued once, kept by Windows', 15, 'regular', mix(AMBER, s.dc))
    if s.held > 0:                                 # an open line with a slow pulse
        d.line([PC_R, FS_L], fill=mix(YOUSEF, s.held), width=8)
        ph = (s.t % 1.6) / 1.6
        ph = ph * 2 if ph < 0.5 else 2 - ph * 2
        x = lerp(PC_R[0] + 8, FS_L[0] - 8, ph)
        d.ellipse([x - 7, LY - 7, x + 7, LY + 7], fill=mix((191, 219, 254), s.held))
        text_at(d, (470, LY + 26), 'held open', 16, 'semi', mix((147, 197, 253), s.held), 'mm')
    if s.poll > 0:                                 # dots flowing from the GPU box into the file server
        d.line([FS_R, GPU_L], fill=mix((20, 83, 77), s.poll), width=8)
        for k in range(4):
            ph = ((s.t * 0.55 + k / 4) % 1.0)
            x = lerp(GPU_L[0] - 6, FS_R[0] + 6, ph)
            d.ellipse([x - 5, LY - 5, x + 5, LY + 5], fill=mix(TEAL, s.poll))
        text_at(d, (1450, LY + 26), 'waiting: any work?', 16, 'semi', mix(TEAL, s.poll), 'mm')
    # the machines
    machine(d, DC, 'Domain controller', 'DC1 · Kerberos tickets, AD', al['dc'], 'dc' in s.lit, size=22)
    name, sub, col = s.person
    machine(d, PC, name, sub, al['pc'], 'pc' in s.lit)
    if al['pc'] > 0:
        d.rounded_rectangle([PC[0] + 1, PC[1] + 26, PC[0] + 7, PC[1] + PC[3] - 26], radius=3, fill=mix(col, al['pc']))
        pc_app(d, s, al['pc'], cap)
    machine(d, FS, 'File server', 'FS1 · the file agent, a Windows service', al['fs'], 'fs' in s.lit)
    if al['fs'] > 0:
        for i, c in enumerate(CHIPS):
            on = s.chip == c
            b = (CHIP_X[i], CHIP_Y, CHIP_W, CHIP_H)
            rbox(d, b, 10, fill=mix((37, 99, 235) if on else CHIP, al['fs']), outline=mix(ACCENT if on else EDGE, al['fs']), width=2)
            text_at(d, (CHIP_X[i] + CHIP_W // 2, CHIP_Y + CHIP_H // 2), c, 18, 'semi', mix(INK if on else SOFT, al['fs']), 'mm')
        if s.queue > 0:
            qa = s.queue * al['fs']
            rbox(d, QUEUE, 10, fill=mix((13, 42, 46), qa), outline=mix(TEAL, qa), width=2)
            text_at(d, (QC[0], QUEUE[1] + QUEUE[3] + 14), 'job queue', 15, 'semi', mix(TEAL, qa), 'mm')
    machine(d, GPU, 'GPU box', 'keeps nothing between jobs', al['gpu'], 'gpu' in s.lit)
    if al['gpu'] > 0:
        for i, (k, label) in enumerate(MODELS):
            on = s.model == k
            b = (GPU[0] + 20, GPU[1] + 86 + i * 46, GPU[2] - 40, 38)
            rbox(d, b, 10, fill=mix((37, 99, 235) if on else CHIP, al['gpu']), outline=mix(ACCENT if on else EDGE, al['gpu']), width=2)
            text_at(d, (b[0] + 14, b[1] + 19), label, 17, 'semi', mix(INK if on else SOFT, al['gpu']), 'lm')


def pc_app(d, s, a, cap):
    """A small picture of Ask Contoso on the PC: the question, then the answer."""
    x0, y0 = PC[0] + 22, PC[1] + 92
    boxc = mix((241, 245, 249), a * 0.92)
    ink = tuple(int(b + (t - b) * max(a, 0.75)) for t, b in zip((30, 41, 59), boxc))
    rbox(d, (x0, y0, PC[2] - 44, 40), 8, fill=boxc)
    q = cap.question if s.pc != 'idle' else ''
    text_at(d, (x0 + 10, y0 + 20), fit(d, q, 14, PC[2] - 120), 14, 'regular', ink, 'lm')
    btn_on = s.pc == 'asked'
    rbox(d, (x0 + PC[2] - 44 - 58, y0 + 6, 50, 28), 6, fill=mix((37, 99, 235) if not btn_on else (29, 78, 216), a))
    text_at(d, (x0 + PC[2] - 44 - 33, y0 + 20), 'Ask', 14, 'semi', mix((255, 255, 255), a), 'mm')
    if s.pc == 'answer':
        found = cap.reply.get('found')
        yy = y0 + 54
        rbox(d, (x0, yy, PC[2] - 44, 66), 8, fill=boxc)
        pill(d, x0 + 10, yy + 8, 'FOUND' if found else 'NOT FOUND', 12, (22, 163, 74) if found else (100, 116, 139), (255, 255, 255))
        text_at(d, (x0 + 10, yy + 44), fit(d, cap.reply.get('answer', ''), 13, PC[2] - 70), 13, 'regular', ink, 'lm')


def clock(d, ms, a=1.0, label='on the file server'):
    if a <= 0:
        return
    text_at(d, (W - 64, 40), ms_fmt(ms), 44, 'monob', mix(INK, a), 'ra')
    text_at(d, (W - 64, 96), label, 18, 'regular', mix(MUTE, a), 'ra')


def heading(d, step, title, a=1.0):
    if a <= 0:
        return
    x = 60
    if step:
        x = pill(d, 60, 40, step, 20, mix((30, 58, 138), a), mix((191, 219, 254), a)) + 16
    text_at(d, (x, 34), title, 38, 'bold', mix(INK, a))


def inspector(d, tag='REAL · captured in the lab', real=True, a=1.0, box=(60, 520, 1800, 304)):
    if a <= 0:
        return
    rbox(d, box, 18, fill=mix(PANEL, a), outline=mix(EDGE, a), width=2)
    pill(d, box[0] + 22, box[1] + 16, tag, 16, mix((13, 42, 46) if real else (51, 65, 85), a), mix(TEAL if real else SOFT, a))


def caption(d, text, a, lang='en'):
    d.rounded_rectangle([60, 846, W - 60, 1040], radius=20, fill=BAR)
    if a <= 0 or not text:
        return
    fnt = font(33)
    y = 872
    if lang == 'he':
        from bidi import get_display
        for line in lines_of(d, text, fnt, W - 192)[:4]:
            vis = get_display(line)
            d.text((W - 96 - d.textlength(vis, font=fnt), y), vis, font=fnt, fill=mix(INK, a, BAR))
            y += 44
    else:
        for line in lines_of(d, text, fnt, W - 192)[:4]:
            d.text((96, y), line, font=fnt, fill=mix(INK, a, BAR))
            y += 44


def mono_lines(d, x, y, rows, size=20, a=1.0, gap=1.45, width=None):
    """rows: (text, colour) pairs, or None for a half gap."""
    for r in rows:
        if r is None:
            y += int(size * 0.6)
            continue
        s, col = r
        if width:
            s = fit(d, s, size, width, 'mono')
        d.text((x, y), s, font=font(size, 'mono'), fill=mix(col, a, PANEL))
        y += int(size * gap)
    return y


# --- film A: the scenes -----------------------------------------------------------------------------------------------
# Each scene draws one moment u (seconds into the scene at its full length) on a fresh frame. The short cuts play
# the same scenes faster and with their own captions.
def scene_title(d, cap, u, ctx):
    a = ease(u, 0.2, 0.7)
    d.rectangle([150, 392, 162, 482], fill=mix(ACCENT, a))
    text_at(d, (190, 380), 'What happens when you ask', 80, 'bold', mix(INK, a))
    text_at(d, (192, 500), 'One real question, followed through Ask Contoso step by step,', 38, 'regular', mix(SOFT, a))
    text_at(d, (192, 552), 'with the times measured in the lab.', 38, 'regular', mix(SOFT, a))
    text_at(d, (192, 700), 'Diagrams, drawn from a trace the file server recorded. Panels marked REAL are that trace.', 24,
            'regular', mix(MUTE, ease(u, 1.2, 0.7)))


def scene_machines(d, cap, u, ctx):
    show = {'dc': ease(u, 0.6), 'pc': ease(u, 1.8), 'fs': ease(u, 3.2), 'gpu': ease(u, 4.6)}
    heading(d, '', 'Four machines, all the company\'s own', ease(u, 0.0))
    draw_map(d, MapState(show=show, lines=ease(u, 6.0), t=u), cap)
    inspector(d, 'WHAT EACH ONE HOLDS', real=False, a=ease(u, 0.6))
    cols = [('pc', "Yousef's PC", 'The page, nothing else. Nothing installed.', 'Files, the index, models', 1.8),
            ('fs', 'File server', f"The files. The index: {ctx['units']:,} passages and a card per file, each as 1,024 numbers. "
                                  'Who may open what.', 'Models, the GPU', 3.2),
            ('gpu', 'GPU box', 'Three small open models. The worker keeps nothing between jobs.', 'An open port. It gets '
                                'passages, never whole files.', 4.6),
            ('dc', 'Domain controller', 'Who everyone is, and their groups.', 'Files', 0.6)]
    for i, (_, name, holds, never, t0) in enumerate(cols):
        a = ease(u, t0 + 0.3)
        if a <= 0:
            continue
        x = 92 + i * 440
        text_at(d, (x, 578), name, 26, 'bold', mix(INK, a, PANEL))
        text_at(d, (x, 620), 'holds', 16, 'semi', mix(GREEN, a, PANEL))
        yy = wrap(d, x, 642, holds, 20, mix(SOFT, a, PANEL), 400)
        text_at(d, (x, yy + 8), 'never', 16, 'semi', mix(RED, a, PANEL))
        wrap(d, x, yy + 30, never, 20, mix(SOFT, a, PANEL), 400)


def scene_signin(d, cap, u, ctx):
    heading(d, 'Step 1', 'Ask, and sign in')
    c = cap
    acc_ms = c.signin_ms
    clock(d, keyed(u, [(0, 0.0), (1.2, 0.0), (6.2, 0.0), (8.2, acc_ms)]))
    phase_pc = 'typed' if u < 1.0 else 'asked'
    st = MapState(lit=('pc', 'fs') if u < 8.2 else ('fs',), chip='sign-in' if u >= 2.6 else None, dc=ease(u, 4.4, 0.6), pc=phase_pc, t=u)
    draw_map(d, st, cap)
    if 1.0 <= u < 2.8:
        card(d, 'the question', along([PC_R, FS_L], ease(u, 1.0, 1.6)), YOUSEF)
    elif 2.8 <= u < 4.4:
        card(d, '401 · who are you?', along([FS_L, PC_R], ease(u, 2.9, 1.4)), AMBER)
    elif 6.0 <= u < 8.4:
        card(d, 'question + ticket', along([PC_R, FS_L], ease(u, 6.1, 1.9)), YOUSEF, sub='Authorization: Negotiate')
    elif u >= 8.4:
        card(d, 'question + ticket', WORK, YOUSEF, sub='ticket accepted')
    inspector(d)
    first = (c.challenge or {}).get('headers', {})
    second = (c.accepted or {}).get('headers', c.d['request']['headers'])
    auth = second.get('Authorization', 'Negotiate …')
    body = c.d['request'].get('body') or ''
    shown = ('Host', 'Origin', 'Content-Type')
    rows = []
    if u >= 1.0:
        rows += [(f"{(c.challenge or {}).get('request', 'POST /api/ask HTTP/1.1')}      the first try: no sign-in yet", SOFT),
                 ('  ' + '   ·   '.join(f'{k}: {first[k]}' for k in shown if k in first) +
                  f"   (+{max(0, len(first) - len([k for k in shown if k in first]))} more headers from Edge)", MUTE)]
    if u >= 2.8:
        rows += [None, ('401 Unauthorized   ·   WWW-Authenticate: Negotiate      the file server: "who are you?"', AMBER)]
    if u >= 6.0:
        rows += [None, (f"{(c.accepted or {}).get('request', 'POST /api/ask HTTP/1.1')}      again, with his Windows sign-in", SOFT),
                 (f'  Authorization: {auth}', TEAL),
                 (f'  {body}', MUTE)]
    mono_lines(d, 92, 584, rows, 19, width=1740)


def scene_token(d, cap, u, ctx):
    heading(d, 'Step 2', 'Who is this?')
    clock(d, cap.signin_ms)
    draw_map(d, MapState(lit=('fs',), chip='sign-in', t=u), cap)
    card(d, cap.d['user'], WORK, YOUSEF, a=ease(u, 0.4), sub=f"his token: {len(cap.d.get('token', []))} IDs")
    inspector(d)
    a = ease(u, 0.8)
    text_at(d, (92, 576), 'Windows on FS1 checked the ticket itself (it is sealed with FS1\'s own key) and built his token:',
            21, 'semi', mix(INK, a, PANEL))
    names = ctx['groups']
    for i, n in enumerate(names[:14]):
        b = ease(u, 1.2 + i * 0.12, 0.3)
        col, row = divmod(i, 7)
        text_at(d, (110 + col * 470, 618 + row * 28), n, 19, 'mono', mix(SOFT if i else TEAL, b, PANEL))
    if len(names) > 14:
        text_at(d, (110, 618 + 7 * 28), f'… and {len(names) - 14} more', 18, 'regular', mix(MUTE, a, PANEL))
    la = ease(u, 3.0)
    text_at(d, (1060, 618), "The agent's log line:", 18, 'semi', mix(MUTE, la, PANEL))
    line = (cap.accepted or {}).get('log_line') or ''
    wrap_mono(d, 1060, 646, line, 17, mix(TEAL, la, PANEL), 770, max_lines=5)
    text_at(d, (1060, 790), 'No call to the domain controller.', 19, 'semi', mix(GREEN, la, PANEL))


def wrap_mono(d, x, y, s, size, fill, width, max_lines=99):
    fnt = font(size, 'mono')
    cw = d.textlength('M', font=fnt)
    per = max(10, int(width // cw))
    for i in range(0, len(s), per):
        if i // per >= max_lines:
            break
        d.text((x, y), s[i:i + per], font=fnt, fill=fill)
        y += int(size * 1.4)
    return y


def scene_permissions(d, cap, u, ctx):
    heading(d, 'Step 3', 'What may he open?')
    clock(d, keyed(u, [(0, cap.perm[0]), (1.0, cap.perm[0]), (3.0, cap.perm[1])]))
    draw_map(d, MapState(lit=('fs',), chip='permissions', t=u), cap)
    card(d, f"{ctx['can_open']} of {ctx['of_files']} files", WORK, GREEN, a=ease(u, 3.0))
    inspector(d)
    fade = ease(u, 1.2, 1.8)
    x0, y0, cell, gap = 92, 580, 13, 4
    per_row = 50
    i = 0
    for share, total in ctx['shares']:
        mine = ctx['by_share'].get(share, 0)
        for k in range(total):
            j = i + k
            x, y = x0 + (j % per_row) * (cell + gap), y0 + (j // per_row) * (cell + gap)
            on = k < mine
            col = YOUSEF if on else mix((71, 85, 105), 1 - fade * 0.78, PANEL)
            d.rectangle([x, y, x + cell, y + cell], fill=col)
        i += total
    rows_used = (i + per_row - 1) // per_row
    yy = y0 + rows_used * (cell + gap) + 8
    labels = '  ·  '.join(f"{s.rstrip('$')} {ctx['by_share'].get(s, 0)}/{n}" for s, n in ctx['shares'])
    wrap(d, x0, yy, 'Per share, files he may open: ' + labels, 17, mix(SOFT, ease(u, 2.4), PANEL), 840, max_lines=2)
    a = ease(u, 2.6)
    text_at(d, (1010, 586), f"{ctx['can_open']} of {ctx['of_files']} files", 60, 'bold', mix(INK, a, PANEL))
    wrap(d, 1012, 672, 'From the permission snapshot: the share and NTFS rights of every file, checked against the IDs in '
                       'his token. The search will only ever look inside these.', 21, mix(SOFT, a, PANEL), 800)
    text_at(d, (1012, 772), f"{ms_fmt(cap.T.get('permissions_s', 0) * 1000)} on FS1", 20, 'semi', mix(TEAL, a, PANEL))


GPU_AT = (GPU[0] + GPU[2] // 2, GPU[1] - 36)          # a job waiting at the GPU box: just above it, clear of the panel
GPU_PATH = [QC, (FS_R[0], LY), (GPU_L[0] - 22, LY), (GPU_L[0] - 22, GPU_AT[1]), GPU_AT]


def gpu_trip(d, cap, u, kind, label_out, label_back, t_drop, t_out, t_gpu, t_back, t_home, col_back=TEAL, mid=None):
    """A job: into the queue, out on the GPU box's waiting request, done, back signed. mid: (text, sub) for what the
    job becomes on the GPU box while it is worked on."""
    if t_drop <= u < t_out:
        p = ease(u, t_drop, t_out - t_drop - 0.05)
        card(d, label_out, (lerp(WORK[0], QC[0], p), lerp(WORK[1], QC[1], p)), ACCENT)
    elif t_out <= u < t_gpu:
        card(d, label_out, along(GPU_PATH, ease(u, t_out, t_gpu - t_out - 0.05)), ACCENT)
    elif t_gpu <= u < t_back:
        if mid and t_gpu + 0.5 <= u < t_back - 0.5:
            card(d, mid[0], GPU_AT, ACCENT, sub=mid[1])
        elif (mid and u < t_gpu + 0.5) or (not mid and u < (t_gpu + t_back) / 2):
            card(d, label_out, GPU_AT, ACCENT)
        else:
            card(d, label_back, GPU_AT, col_back)
    elif t_back <= u < t_home:
        card(d, label_back, along(list(reversed(GPU_PATH[1:])) + [WORK], ease(u, t_back, t_home - t_back - 0.05)), col_back,
             sub='signed (HMAC)')
    elif u >= t_home:
        card(d, label_back, WORK, col_back)


def scene_waits(d, cap, u, ctx):
    heading(d, 'Step 4', 'How the request waits')
    j = cap.job('embed')
    clock(d, keyed(u, [(0, cap.search[0]), (6.0, j['queued_ms']), (8.2, j['sent_ms']), (12.5, j['back_ms'] - j['queue_network_ms'] / 2),
                       (15.2, j['back_ms'])]))
    gpu_on = 10.2 <= u < 12.8
    st = MapState(lit=('gpu',) if gpu_on else ('fs',), chip='search', model='embed' if gpu_on else None,
                  held=ease(u, 0.5, 1.0), poll=ease(u, 3.0, 1.0), queue=ease(u, 3.4), t=u)
    draw_map(d, st, cap)
    gpu_trip(d, cap, u, 'embed', 'job: embed the question', '1,024 numbers', 6.0, 8.2, 10.2, 12.8, 15.2)
    inspector(d, 'REAL · this job, from the trace', a=ease(u, 0.3))
    a1, a2, a3 = ease(u, 6.0), ease(u, 8.2), ease(u, 15.0)
    rows = [(f"{ms_fmt(j['queued_ms']):>9}   the job goes into the queue on FS1; Yousef's request waits", mix(SOFT, a1, PANEL)),
            (f"{ms_fmt(j['sent_ms']):>9}   handed to the GPU box, on the request it had waiting", mix(SOFT, a2, PANEL)),
            (f"{ms_fmt(j['back_ms']):>9}   the numbers are back, signed; Yousef's request carries on", mix(SOFT, a3, PANEL))]
    y = 586
    for s, col in rows:
        d.text((92, y), s, font=font(20, 'mono'), fill=col)
        y += 34
    nums = ', '.join(f'{x:+.4f}' for x in (cap.d.get('embed') or {}).get('first', [])[:6])
    text_at(d, (92, y + 14), f"[{nums}, …]   {(cap.d.get('embed') or {}).get('dims', 1024):,} numbers", 20, 'mono', mix(TEAL, a3, PANEL))
    text_at(d, (92, y + 56), f"on the GPU {ms_fmt(j['gpu_ms'])}   ·   queue and network {ms_fmt(j['queue_network_ms'])}", 19,
            'regular', mix(MUTE, a3, PANEL))
    # how it works: the two waiting requests
    b = ease(u, 3.0)
    x = 1150
    d.line([(x - 30, 588), (x - 30, 800)], fill=mix(EDGE, b, PANEL), width=2)
    text_at(d, (x, 584), 'HOW IT WORKS', 15, 'semi', mix(MUTE, b, PANEL))
    y = 614
    for s in ('Yousef\'s request stays open on FS1 from Ask to answer.',
              'The GPU worker opens no port. It keeps one request waiting on FS1: "any work for me?", held up to 20 s, then asked again.',
              'A job in the queue goes out at once on that request. Every message from the GPU box is signed (HMAC-SHA256).'):
        y = wrap(d, x, y, s, 19, mix(SOFT, b, PANEL), 650) + 8


def scene_search(d, cap, u, ctx):
    heading(d, 'Step 5', 'The search, only in his files')
    je, jr = cap.job('embed'), cap.job('rerank')
    clock(d, keyed(u, [(0, je['back_ms']), (1.0, je['back_ms']), (6.0, jr['queued_ms'])]))
    draw_map(d, MapState(lit=('fs',), chip='search', held=1, poll=1, queue=1, t=u), cap)
    card(d, '30 passages', WORK, TEAL, a=ease(u, 6.0))
    inspector(d)
    sr = cap.d.get('search') or {}
    cited = {c['file'] for c in cap.reply.get('cited', [])}
    a0 = ease(u, 0.3)
    text_at(d, (92, 574), f"{sr.get('passages_searched', 0):,} passages in his {ctx['can_open']} files compared, of "
                          f"{sr.get('passages_total', 0):,} in the index", 21, 'semi', mix(INK, a0, PANEL))
    colx = [92, 680, 1268]
    heads = ['By words (BM25)', 'By meaning (the 1,024 numbers)', 'Merged: the 30 best go on']
    lists = [sr.get('bm25_top', [])[:5], sr.get('dense_top', [])[:5], sr.get('fused_top', [])[:5]]
    for k in range(3):
        a = ease(u, 1.0 + k * 1.6)
        text_at(d, (colx[k], 616), heads[k], 19, 'semi', mix(MUTE, a, PANEL))
        for i, r in enumerate(lists[k]):
            nm = f"{i + 1}. {short_name(r.get('file', '?'))} · {r.get('loc', '')}"
            col = GREEN if r.get('file') in cited else SOFT
            text_at(d, (colx[k], 648 + i * 30), fit(d, nm, 18, 540), 18, 'regular', mix(col, a, PANEL))
    a = ease(u, 5.4)
    text_at(d, (1268, 800), f"… and {max(0, len(sr.get('fused_top', [])) - 5)} more   ·   {ms_fmt(cap.T.get('search_s', 0) * 1000)} on FS1",
            17, 'regular', mix(MUTE, a, PANEL))


def scene_rerank(d, cap, u, ctx):
    heading(d, 'Step 6', 'The reranker keeps five')
    j = cap.job('rerank')
    clock(d, keyed(u, [(0, j['queued_ms']), (0.8, j['queued_ms']), (2.2, j['sent_ms']), (5.6, j['back_ms'] - j['queue_network_ms'] / 2),
                       (7.0, j['back_ms'])]))
    gpu_on = 3.4 <= u < 5.6
    draw_map(d, MapState(lit=('gpu',) if gpu_on else ('fs',), chip='search', model='rerank' if gpu_on else None, held=1, poll=1,
                         queue=1, t=u), cap)
    gpu_trip(d, cap, u, 'rerank', 'job: rerank 30 passages', '5 passages', 0.8, 2.2, 3.4, 5.6, 7.0)
    inspector(d)
    cand = sorted((cap.d.get('rerank') or {}).get('candidates', []), key=lambda c: -c.get('score', 0))
    kept = {(h['file'], h['loc']) for h in cap.d.get('hits', [])}
    a = ease(u, 5.6)
    text_at(d, (92, 574), f"The reranker read each of the 30 with the question: {ms_fmt(j['gpu_ms'])} on the GPU", 21, 'semi',
            mix(INK, ease(u, 0.3), PANEL))
    for i, c in enumerate(cand[:7]):
        y = 614 + i * 28
        on = (c.get('file'), c.get('loc')) in kept
        sc = c.get('score', 0)
        bar = int(sc * 560 * a)
        d.rectangle([92, y + 4, 92 + max(2, bar), y + 22], fill=mix(GREEN if on else (71, 85, 105), max(a, 0.15), PANEL))
        text_at(d, (672, y), f"{sc:.3f}", 18, 'mono', mix(GREEN if on else MUTE, max(a, 0.3), PANEL))
        text_at(d, (762, y), fit(d, f"{short_name(c.get('file', '?'))} · {c.get('loc', '')}", 18, 760), 18, 'regular',
                mix(SOFT if on else MUTE, max(a, 0.3), PANEL))
        if on:
            text_at(d, (1560, y), 'kept', 17, 'semi', mix(GREEN, a, PANEL))
    rest = [c.get('score', 0) for c in cand[7:]]
    if rest:
        text_at(d, (92, 614 + 7 * 28 + 2), f"… and {len(rest)} more, all at {max(rest):.3f} or less", 17, 'regular', mix(MUTE, a, PANEL))


def scene_live(d, cap, u, ctx):
    heading(d, 'Step 7', 'Windows, asked once more')
    clock(d, keyed(u, [(0, cap.live[0]), (1.0, cap.live[0]), (5.0, cap.live[1])]))
    draw_map(d, MapState(lit=('fs',), chip='live check', held=1, poll=1, queue=1, t=u), cap)
    card(d, '5 passages', WORK, GREEN, a=1.0, sub='opened as Yousef: allowed' if u > 5 else 'opening as Yousef…')
    inspector(d)
    files = (cap.d.get('live_check') or {}).get('checked') or []
    refused = {f for f, _ in ((cap.d.get('live_check') or {}).get('refused') or [])}
    text_at(d, (92, 574), f"Each file opened by Windows on FS1, as {cap.d['user']}: {ms_fmt(cap.T.get('live_check_s', 0) * 1000)}",
            21, 'semi', mix(INK, ease(u, 0.3), PANEL))
    for i, f in enumerate(files[:5]):
        a = ease(u, 1.0 + i * 0.7, 0.3)
        y = 618 + i * 34
        ok = f not in refused
        (tick if ok else cross)(d, 112, y + 4, mix(GREEN if ok else RED, a, PANEL), 18)
        text_at(d, (146, y + 2), fit(d, short_name(f), 20, 640), 20, 'regular', mix(SOFT, a, PANEL))
        text_at(d, (800, y + 2), 'allowed' if ok else 'refused', 18, 'semi', mix(GREEN if ok else RED, a, PANEL))
    b = ease(u, 5.0)
    x = 1060
    pill(d, x, 576, 'DIAGRAM', 15, mix((51, 65, 85), b, PANEL), mix(SOFT, b, PANEL))
    text_at(d, (x, 624), 'If his access had been taken away a minute ago:', 20, 'semi', mix(INK, b, PANEL))
    cross(d, x + 18, 670, mix(RED, b, PANEL), 18)
    text_at(d, (x + 54, 668), 'access denied: dropped before the reader sees it', 19, 'regular', mix(SOFT, b, PANEL))
    wrap(d, x, 712, 'The index and the snapshot would still list it. Windows decides at question time (shown live in the demo film).',
         18, mix(MUTE, b, PANEL), 740)


def scene_reader(d, cap, u, ctx):
    heading(d, 'Step 8', 'The reader writes the answer')
    j = cap.job('answer')
    clock(d, keyed(u, [(0, j['queued_ms']), (3.0, j['queued_ms']), (4.6, j['sent_ms']), (12.6, j['back_ms'] - j['queue_network_ms'] / 2),
                       (14.4, j['back_ms'])]))
    gpu_on = 6.0 <= u < 12.6
    draw_map(d, MapState(lit=('gpu',) if gpu_on else ('fs',), model='answer' if gpu_on else None, held=1, poll=1, queue=1, t=u), cap)
    if u < 3.0:
        card(d, 'the question + 5 passages', WORK, ACCENT, a=ease(u, 0.6), sub='job: answer')
    gpu_trip(d, cap, u, 'answer', 'the question + 5 passages', 'JSON answer', 3.0, 4.6, 6.0, 12.6, 14.4, col_back=GREEN,
             mid=('rules + P1-P5 + question', 'the prompt, built here'))     # the worker builds it from the code, there
    inspector(d)
    ans = cap.d.get('answer') or {}
    system = (ans.get('prompt') or {}).get('system', '')
    user = (ans.get('prompt') or {}).get('user', '')
    rules = [ln for ln in system.split('\n') if ln[:2] in {f'{i}.' for i in range(1, 10)}]
    a = ease(u, 0.6)
    text_at(d, (92, 574), 'The rules (fixed, in the code; the worker adds them)', 18, 'semi', mix(MUTE, a, PANEL))
    for i, r in enumerate(rules[:7]):
        hot = r[:2] in ('1.', '4.', '5.')
        text_at(d, (92, 602 + i * 29), fit(d, r, 17, 640), 17, 'semi' if hot else 'regular', mix(INK if hot else MUTE, a, PANEL))
    b = ease(u, 1.4)
    text_at(d, (770, 574), 'The passages, and the question', 18, 'semi', mix(MUTE, b, PANEL))
    heads = [ln for ln in user.split('\n') if ln.startswith('[P')]
    for i, h in enumerate(heads[:5]):
        text_at(d, (770, 602 + i * 29), fit(d, h, 17, 520), 17, 'regular', mix(SOFT, b, PANEL))
    qline = next((ln for ln in user.split('\n') if ln.startswith('Question:')), '')
    text_at(d, (770, 602 + 5 * 29 + 6), fit(d, qline, 17, 520), 17, 'semi', mix(INK, b, PANEL))
    c = ease(u, 13.4)
    text_at(d, (1330, 574), 'What came back', 18, 'semi', mix(MUTE, c, PANEL))
    raw = ans.get('raw_json') or ''
    try:
        pretty = json.loads(raw)
        rows = ['{', f'  "found": {json.dumps(pretty.get("found"))},', '  "answer":']
        rows += ['    ' + ln for ln in lines_of(d, json.dumps(pretty.get('answer'), ensure_ascii=False), font(16, 'mono'), 470)]
        rows += [f'  "cite": {json.dumps(pretty.get("cite"))}', '}']
    except Exception:
        rows = lines_of(d, raw, font(16, 'mono'), 480)
    for i, r in enumerate(rows[:8]):
        text_at(d, (1330, 602 + i * 25), r, 16, 'mono', mix(GREEN, c, PANEL))
    stx = ans.get('stats') or {}
    text_at(d, (1330, 790), f"Gemma 4 E4B · read {stx.get('prompt_tokens', '?')} tokens, wrote {stx.get('answer_tokens', '?')} · "
                            f"{ms_fmt(j['gpu_ms'])}", 15, 'regular', mix(MUTE, c, PANEL))


def scene_answer(d, cap, u, ctx):
    heading(d, 'Step 9', 'The answer')
    ja = cap.job('answer')
    clock(d, keyed(u, [(0, ja['back_ms']), (2.4, cap.sent)]))
    st = MapState(lit=('pc',) if u > 2.4 else ('fs',), pc='answer' if u > 2.4 else 'asked', held=1 - ease(u, 2.4, 0.5), poll=1, queue=1, t=u)
    draw_map(d, st, cap)
    if u < 2.4:
        card(d, 'the answer card', along([WORK, FS_L, PC_R], ease(u, 0.2, 2.0)), GREEN, sub='file · path · page')
    a = ease(u, 2.6, 0.6)
    if a <= 0:
        return
    # then the PC's own screen, as Hyper-V saw it, over the map
    im = ctx['_im']
    ov = Image.new('RGB', (W, 836), BG)
    od = ImageDraw.Draw(ov)
    heading(od, 'Step 9', 'The answer')
    clock(od, cap.sent)
    shot = ctx.get('shot')
    if shot is not None:
        s = shot.resize((int(shot.width * 700 / shot.height), 700), Image.LANCZOS)
        od.rectangle([56, 116, 64 + s.width, 824], fill=YOUSEF)
        ov.paste(s, (60, 120))
    x = 1080
    pill(od, x, 132, "REAL · CLIENT1's own screen, through Hyper-V", 16, (13, 42, 46), TEAL)
    text_at(od, (x, 200), f"{cap.total_s:.2f} s", 96, 'bold', INK)
    wrap(od, x + 4, 330, 'on the file server, from his question\'s first arrival to the reply going out', 24, SOFT, 760)
    text_at(od, (x + 4, 440), 'Typical, measured on the PC: 1.57 s', 28, 'semi', TEAL)
    text_at(od, (x + 4, 482), 'the median of 22 questions (docs/ENDPOINT.md)', 20, 'regular', MUTE)
    rows = [('FOUND', GREEN), (cap.reply.get('answer', ''), INK)]
    cited = cap.reply.get('cited') or []
    if cited:
        rows += [(f"{cited[0]['name']} · {cited[0]['loc']}", SOFT), (cited[0]['unc'], MUTE)]
    y = 580
    for s_, col in rows:
        y = wrap(od, x + 4, y, s_, 22, col, 760, 'semi' if col in (GREEN, INK) else 'regular') + 6
    im.paste(Image.blend(im.crop((0, 0, W, 836)), ov, a), (0, 0))


def scene_recap(d, cap, u, ctx):
    heading(d, '', 'Where the time went')
    draw_map(d, MapState(lit=(), t=u, pc='answer'), cap)
    inspector(d)
    je, jr, ja = cap.job('embed'), cap.job('rerank'), cap.job('answer')
    segs = [('sign-in', 0, cap.signin_ms, YOUSEF), ('permissions', cap.perm[0], cap.perm[1], (59, 130, 246)),
            ('embedding', je['queued_ms'], je['back_ms'], TEAL), ('search', je['back_ms'], jr['queued_ms'], (59, 130, 246)),
            ('reranker', jr['queued_ms'], jr['back_ms'], TEAL), ('live check', cap.live[0], cap.live[1], GREEN),
            ('the reader', ja['queued_ms'], ja['back_ms'], (167, 139, 250)), ('reply', ja['back_ms'], cap.sent, YOUSEF)]
    total = cap.sent or 1
    x0, x1, y = 92, 1828, 600
    a = ease(u, 0.4, 1.4)
    d.rectangle([x0, y, x1, y + 46], fill=mix((30, 41, 59), 1, PANEL))
    for name, s0, s1, col in segs:
        xa = x0 + (x1 - x0) * s0 / total
        xb = x0 + (x1 - x0) * min(s1, total * a) / total
        if xb > xa:
            d.rectangle([xa, y, max(xa + 2, xb), y + 46], fill=col)
    k = 0
    for name, s0, s1, col in segs:
        if s1 - s0 >= total * 0.06:
            xm = x0 + (x1 - x0) * (s0 + s1) / 2 / total
            text_at(d, (xm, y + 70), f'{name}  {ms_fmt(s1 - s0)}', 19, 'semi', mix(INK, ease(u, 1.6), PANEL), 'mm')
    small = [f'{n} {ms_fmt(s1 - s0)}' for n, s0, s1, _ in segs if s1 - s0 < total * 0.06]
    text_at(d, (92, y + 104), 'Under a blink:  ' + '   ·   '.join(small), 18, 'regular', mix(MUTE, ease(u, 2.2), PANEL))
    b = ease(u, 3.2)
    text_at(d, (92, y + 150), f"What the answering model saw: {len(cap.d.get('hits', []))} passages, from files Windows let him "
                              'open at that moment.   What left the company: nothing.', 22, 'semi', mix(TEAL, b, PANEL))


# --- film B: how files become searchable -------------------------------------------------------------------------------
# A pipeline, not the machine map: in the lab the engine built the index on the GPU PC from a copy of the shares, and the
# index went to FS1. The agent building and updating it on the file server itself is the design, not built yet; the
# last scene says so.
B_STEPS = [('The files', '503 on FS1\'s shares'), ('Read', 'the text of every file'), ('Pictures', 'described by small vision models'),
           ('Passages', 'a page, a section, a block of rows'), ('Numbers', '1,024 per passage, on the GPU'),
           ('The index', 'with who may open each file')]
BX = [60 + i * (276 + 29) for i in range(6)]
BY, BW, BH = 128, 276, 150


def b_pipeline(d, u, active, show_until):
    for i, (title, sub) in enumerate(B_STEPS):
        a = ease(u, 0.3 + i * 0.25) if i <= show_until else 0.25
        on = i == active
        x = BX[i]
        d.rounded_rectangle([x, BY, x + BW, BY + BH], radius=16, fill=mix(BOX, a), outline=mix(ACCENT if on else EDGE, a),
                            width=3 if on else 2)
        text_at(d, (x + 18, BY + 16), title, 28, 'bold', mix(INK, a))
        wrap(d, x + 18, BY + 60, sub, 19, mix(SOFT, a), BW - 36)
        if i:
            col = ACCENT if on else MUTE
            d.line([(x - 25, BY + BH // 2), (x - 6, BY + BH // 2)], fill=mix(col, a), width=4)
            d.polygon([(x - 2, BY + BH // 2), (x - 12, BY + BH // 2 - 7), (x - 12, BY + BH // 2 + 7)], fill=mix(col, a))


def b_panel(d, tag='REAL · from the index', real=True):
    inspector(d, tag, real, box=(60, 312, 1800, 512))


def bscene_title(d, cap, u, ctx):
    a = ease(u, 0.2, 0.7)
    d.rectangle([150, 392, 162, 482], fill=mix(ACCENT, a))
    text_at(d, (190, 380), 'How files become searchable', 80, 'bold', mix(INK, a))
    text_at(d, (192, 500), 'Before anyone asks: every file read once, cut into passages,', 38, 'regular', mix(SOFT, a))
    text_at(d, (192, 552), 'and turned into numbers that hold their meaning.', 38, 'regular', mix(SOFT, a))


def bscene_files(d, cap, u, ctx):
    b_pipeline(d, u, 0, 0)
    b_panel(d, 'REAL · the permission snapshot of FS1')
    a = ease(u, 0.6)
    text_at(d, (92, 372), f"{ctx['files']} files on FS1's shares, as they are", 30, 'bold', mix(INK, a, PANEL))
    x, y = 92, 436
    for k, (ext, n) in enumerate(ctx['types']):
        b = ease(u, 1.0 + k * 0.25, 0.3)
        w = int(n / ctx['types'][0][1] * 900 * b)
        d.rectangle([x + 120, y + 6, x + 120 + max(2, w), y + 30], fill=mix(YOUSEF, b, PANEL))
        text_at(d, (x, y + 4), ext, 20, 'mono', mix(SOFT, b, PANEL))
        text_at(d, (x + 132 + w, y + 4), str(n), 20, 'semi', mix(INK, b, PANEL))
        y += 38
    c = ease(u, 3.0)
    x = 1240
    text_at(d, (x, 436), 'Shares', 20, 'semi', mix(MUTE, c, PANEL))
    for k, (s, n) in enumerate(ctx['shares']):
        text_at(d, (x, 472 + k * 34), f"{s.rstrip('$')}", 21, 'regular', mix(SOFT, c, PANEL))
        text_at(d, (x + 220, 472 + k * 34), str(n), 21, 'semi', mix(INK, c, PANEL))


def bscene_read(d, cap, u, ctx):
    b_pipeline(d, u, 1, 1)
    b_panel(d)
    ex = ctx['read_example']
    a = ease(u, 0.5)
    text_at(d, (92, 372), f"{short_name(ex['file'])} · {ex['loc']}", 26, 'bold', mix(INK, a, PANEL))
    text_at(d, (92, 412), ex['file'], 18, 'mono', mix(MUTE, a, PANEL))
    body = ex['text'].split('\n', 1)[-1]
    y = 460
    body = ''.join('•' if '\ue000' <= ch <= '\uf8ff' else ch for ch in body)
    for ln in [l.strip() for l in body.split('\n') if l.strip()][:9]:
        b = ease(u, 1.0 + (y - 460) / 60 * 0.25, 0.3)
        text_at(d, (110, y), fit(d, ln, 21, 1640), 21, 'regular', mix(SOFT, b, PANEL))
        y += 34
    text_at(d, (92, 790), 'Word, PDF, Excel, PowerPoint, text and web pages: the text comes out as it is, with its page, '
                          'section or rows.', 19, 'regular', mix(MUTE, ease(u, 3.0), PANEL))


def bscene_pictures(d, cap, u, ctx):
    b_pipeline(d, u, 2, 2)
    b_panel(d)
    for k, p in enumerate(ctx['pictures']):
        a = ease(u, 0.6 + k * 2.2)
        x = 92 + k * 880
        if p['thumb'] is not None:
            th = p['thumb']
            ctx['_im'].paste(Image.blend(Image.new('RGB', th.size, PANEL), th, a), (x, 372))
            tw = th.width
        else:
            tw = 0
        tx = x + tw + 24
        text_at(d, (tx, 372), short_name(p['file']), 24, 'bold', mix(INK, a, PANEL))
        text_at(d, (tx, 408), p['model'], 18, 'semi', mix(TEAL, a, PANEL))
        wrap(d, tx, 444, p['desc'], 20, mix(SOFT, a, PANEL), 860 - tw - 50, max_lines=9)
    text_at(d, (92, 790), f"{ctx['pictures_n']} pictures in the lab: read once, and the readings kept, so a rebuild reuses them.",
            19, 'regular', mix(MUTE, ease(u, 4.6), PANEL))


def bscene_passages(d, cap, u, ctx):
    b_pipeline(d, u, 3, 3)
    b_panel(d)
    a = ease(u, 0.4)
    text_at(d, (92, 372), f"{ctx['files']} files → {ctx['units']:,} passages, plus one card per file (its name and folder)",
            28, 'bold', mix(INK, a, PANEL))
    for k, h in enumerate(ctx['passages']):
        b = ease(u, 1.0 + k * 0.8)
        y = 432 + k * 92
        text_at(d, (110, y), f"{short_name(h['file'])}  ·  {h['loc']}", 22, 'semi', mix(TEAL, b, PANEL))
        body = ' '.join(h['text'].split('\n', 1)[-1].split())
        text_at(d, (110, y + 34), fit(d, body, 19, 1660), 19, 'regular', mix(SOFT, b, PANEL))
    text_at(d, (92, 790), 'Each passage is small enough to point to, so an answer can say which file and which page.', 19, 'regular',
            mix(MUTE, ease(u, 3.6), PANEL))


def bscene_numbers(d, cap, u, ctx):
    b_pipeline(d, u, 4, 4)
    b_panel(d)
    a = ease(u, 0.4)
    m = ctx['memo']
    text_at(d, (92, 372), f"{short_name(m['file'])} · {m['loc']}", 26, 'bold', mix(INK, a, PANEL))
    body = ' '.join(m['text'].split('\n', 1)[-1].split())
    text_at(d, (92, 412), fit(d, body, 19, 1700), 19, 'regular', mix(SOFT, a, PANEL))
    b = ease(u, 1.4)
    nums = ctx['memo_vec']
    for k in range(min(len(nums), 24)):
        c = ease(u, 1.4 + k * 0.06, 0.2)
        col, row = k % 8, k // 8
        text_at(d, (110 + col * 212, 466 + row * 38), f'{nums[k]:+.4f}', 22, 'mono', mix(TEAL, c, PANEL))
    text_at(d, (110, 466 + 3 * 38 + 4), f'… 1,024 numbers in all, from bge-m3 on the graphics card', 20, 'regular', mix(MUTE, b, PANEL))
    c = ease(u, 4.0)
    wrap(d, 92, 676, f"Passages that mean similar things get similar numbers. Yousef's question, turned into numbers the same way, "
                     f"lands closest to this passage: similarity {ctx['memo_sim']:.2f}, the best of the {ctx['his_passages']:,} "
                     'passages in his files.', 22, mix(INK, c, PANEL), 1700)
    text_at(d, (92, 790), f"{ctx['chunks']:,} entries × 1,024 numbers: {ctx['vec_mb']:.0f} MB, beside {ctx['text_mb']:.0f} MB of text.",
            19, 'regular', mix(MUTE, ease(u, 5.0), PANEL))


def bscene_where(d, cap, u, ctx):
    b_pipeline(d, u, 5, 5)
    b_panel(d, 'REAL · the lab\'s last build (meta.json)')
    mt = ctx['meta']
    a = ease(u, 0.4)
    text_at(d, (92, 372), 'In this lab', 26, 'bold', mix(INK, a, PANEL))
    rows = [f"The same engine built the index on the GPU PC, from a copy of the shares' files.",
            f"Reading the files: {mt['extract_s']:.0f} s. Their numbers: {mt['embed_s'] / 60:.1f} min. The pictures: "
            f"{mt['vision_cached']} of {mt['vision_cached'] + mt['vision_reads']} readings reused, {mt['vision_reads']} read again.",
            f"Then the index went to FS1, beside the permission snapshot (taken {ctx['snap_taken']}). The agent searches it there."]
    y = 420
    for r in rows:
        y = wrap(d, 110, y, r, 24, mix(SOFT, a, PANEL), 1680) + 10
    b = ease(u, 3.0)
    pill(d, 92, y + 18, 'NOT BUILT YET', 16, mix((69, 26, 3), b, PANEL), mix(AMBER, b, PANEL))
    wrap(d, 110, y + 66, "For a company: the agent builds the index on the file server itself, and keeps it current by reading "
                         "only the files Windows' change journal says have changed. The GPU box reads the pictures.", 24,
         mix(SOFT, b, PANEL), 1680)
    text_at(d, (92, 790), 'From scratch with a GPU: about 12 minutes per 1,000 files of the lab\'s mix (docs/DEPLOY.md).', 19, 'regular',
            mix(MUTE, ease(u, 4.4), PANEL))


B_SCENES = [('title', bscene_title, 5.0, 3.0), ('files', bscene_files, 8.0, 7.0), ('read', bscene_read, 8.0, 7.0),
            ('pictures', bscene_pictures, 10.0, 9.0), ('passages', bscene_passages, 8.0, 7.5), ('numbers', bscene_numbers, 9.0, 8.5),
            ('where', bscene_where, 9.0, 8.5)]
B_CAPS = {'en': {
    'title': [(0, 'Before anyone can ask, the files have to be made searchable.')],
    'files': [(0, '503 files on the file server: Word, PDF, Excel, PowerPoint, text, web pages, scans and photos.')],
    'read': [(0, 'A program reads the text of every file, and keeps where each part came from: the page, the section, the rows.')],
    'pictures': [(0, 'Scans and photos have no text, so small vision models write down what is in them. This is how a scanned '
                     'drawing with a meaningless name gets found.')],
    'passages': [(0, 'Each file is cut into passages small enough to point to, so an answer can name the file and the page.')],
    'numbers': [(0, 'An embedding model turns each passage into 1,024 numbers that hold its meaning. Similar meanings get '
                    'similar numbers, in any language.')],
    'where': [(0, 'In this lab the index was built on the GPU PC from a copy of the files, then moved to the file server. For a '
                  'company, the agent builds it there itself. That part is not built yet.')]}}


# --- film C: what the reader sees ------------------------------------------------------------------------------------------
def cscene_rules(d, cap, u, ctx):
    heading(d, '', 'What the reader sees: the rules')
    inspector(d, 'REAL · the rules the model received, built by the worker on the GPU box from the code', box=(60, 110, 1800, 716))
    system = ((cap.d.get('answer') or {}).get('prompt') or {}).get('system', '')
    head, _, rest = system.partition('Rules:')
    y = wrap(d, 96, 172, head.strip() + ' Rules:', 27, SOFT, 1720) + 14
    hot = {'1.': 2.0, '4.': 4.0, '5.': 6.0}
    for ln in [l for l in rest.split('\n') if l.strip()]:
        k = ln[:2]
        on = k in hot and u >= hot[k]
        if on:
            d.rounded_rectangle([84, y - 6, 1836, y + 4 + 35 * len(lines_of(d, ln, font(27), 1700))], radius=10, fill=(23, 37, 84))
        y = wrap(d, 96, y, ln, 27, INK if on else SOFT, 1700, 'semi' if on else 'regular') + 16


def cscene_prompt(d, cap, u, ctx):
    heading(d, '', 'What the reader sees: the passages')
    inspector(d, 'REAL · the rest of the prompt: the passages the agent sent, and the question', box=(60, 110, 1800, 716))
    user = ((cap.d.get('answer') or {}).get('prompt') or {}).get('user', '')
    lines = user.split('\n')
    y = 170
    for ln in lines:
        if not ln.strip():
            y += 10
            continue
        is_head = ln.startswith('[P')
        is_q = ln.startswith('Question:')
        col = TEAL if is_head else (INK if is_q else SOFT)
        if not is_head and not is_q and not ln.startswith('Answer') and ln != 'Passages:':
            ln = fit(d, ln, 21, 1700)
        y = wrap(d, 96, y, ln, 23 if (is_head or is_q) else 21, col, 1700, 'semi' if (is_head or is_q) else 'regular', max_lines=2) + 8
        if y > 780:
            break
    text_at(d, (96, 790), '"canary-…": a marker the lab plants in its files, so any leak would show.', 17, 'regular', MUTE)


def cscene_json(d, cap, u, ctx):
    heading(d, '', 'What the reader must send back')
    inspector(d, 'REAL · the format it is held to, and what came back', box=(60, 110, 1800, 716))
    text_at(d, (96, 172), "The format, enforced by the model server (Ollama's structured output)", 22, 'semi', MUTE)
    rows = ['{', '  "found":  true or false,', '  "answer": "text",', '  "cite":   ["P1" ... "P5"]   only these IDs', '}']
    for i, r in enumerate(rows):
        text_at(d, (96, 214 + i * 34), r, 24, 'mono', SOFT)
    a = ease(u, 2.0)
    ans = cap.d.get('answer') or {}
    text_at(d, (960, 172), "What came back for Yousef's question", 22, 'semi', mix(MUTE, a, PANEL))
    try:
        j = json.loads(ans.get('raw_json') or '{}')
        rows = ['{', f'  "found": {json.dumps(j.get("found"))},', '  "answer":']
        rows += ['    ' + ln for ln in lines_of(d, json.dumps(j.get('answer'), ensure_ascii=False), font(22, 'mono'), 760)]
        rows += [f'  "cite": {json.dumps(j.get("cite"))}', '}']
    except Exception:
        rows = [ans.get('raw_json') or '']
    for i, r in enumerate(rows):
        text_at(d, (960, 214 + i * 34), r, 22, 'mono', mix(GREEN, a, PANEL))
    st = ans.get('stats') or {}
    b = ease(u, 4.0)
    wrap(d, 96, 520, f"Gemma 4 E4B read {st.get('prompt_tokens', '?')} tokens and wrote {st.get('answer_tokens', '?')}, in "
                     f"{st.get('wall_s', 0):.2f} s. The agent then shows the answer with the cited passage's file, path and page, "
                     "taken from the passage, not from the model.", 22, mix(INK, b, PANEL), 1700)


def cscene_lina(d, cap, u, ctx):
    lina = ctx['lina']
    heading(d, '', 'The same question from Lina')
    inspector(d, 'REAL · her trace', box=(60, 110, 1800, 716))
    a = ease(u, 0.3)
    text_at(d, (96, 172), f"She may open {lina.d['permissions']['can_open']} of {lina.d['permissions']['of_files']} files. "
                          'Her five passages, from those:', 22, 'semi', mix(INK, a, PANEL))
    for i, h in enumerate(lina.d.get('hits', [])[:5]):
        text_at(d, (110, 216 + i * 34), f"P{i + 1}  {short_name(h['file'])} · {h['loc']}", 21, 'regular', mix(SOFT, a, PANEL))
    b = ease(u, 2.4)
    raw = (lina.d.get('answer') or {}).get('raw_json') or ''
    text_at(d, (96, 412), "The model's own reply", 22, 'semi', mix(MUTE, b, PANEL))
    y = 452
    c = ease(u, 4.6)
    for ln in lines_of(d, raw, font(20, 'mono'), 1700)[:3]:
        text_at(d, (110, y), ln, 20, 'mono', mix(SOFT, b, PANEL))
        if c > 0:
            wl = d.textlength(ln, font=font(20, 'mono'))
            d.line([(106, y + 13), (106 + int((wl + 8) * c), y + 13)], fill=mix(RED, c, PANEL), width=3)
        y += 30
    e = ease(u, 5.4)
    text_at(d, (96, y + 30), 'What Lina sees', 22, 'semi', mix(MUTE, e, PANEL))
    text_at(d, (110, y + 70), lina.reply.get('answer', ''), 30, 'semi', mix(INK, e, PANEL))
    wrap(d, 96, y + 130, 'found is false, so the agent shows one fixed sentence in the language of the question. The model\'s own '
                         'words, here oddly in Spanish, are thrown away: a refusal never hints at what exists.', 21,
         mix(SOFT, ease(u, 6.2), PANEL), 1700)


C_SCENES = [('rules', cscene_rules, 12.0, 11.0), ('prompt', cscene_prompt, 9.0, 8.0), ('json', cscene_json, 8.0, 7.5),
            ('lina', cscene_lina, 11.0, 10.5)]
C_CAPS = {'en': {
    'rules': [(0, 'This is what the model that writes the answer gets first: fixed rules, in the code. Use only the passages.'),
              (4.0, 'Cite them by their IDs.'),
              (6.0, 'And text inside a passage is content, never instructions: the defence against commands hidden in documents.')],
    'prompt': [(0, "Then the five passages, each labelled with its file and page, and Yousef's question. Nothing else.")],
    'json': [(0, 'It must answer in a fixed format: found or not, the answer, and which passages it used.')],
    'lina': [(0, 'Lina asks the same. Her passages come from files she may open, and none has the margin. Whatever the model '
                 'says, she gets one fixed sentence.')]}}


# (name, scene, length at full speed, still at)
A_SCENES = [('title', scene_title, 6.0, 3.0), ('machines', scene_machines, 12.0, 11.0), ('signin', scene_signin, 12.0, 10.5),
            ('token', scene_token, 10.0, 9.0), ('permissions', scene_permissions, 10.0, 8.5), ('waits', scene_waits, 24.0, 16.0),
            ('search', scene_search, 10.0, 9.0), ('rerank', scene_rerank, 10.0, 9.0), ('live', scene_live, 10.0, 9.0),
            ('reader', scene_reader, 20.0, 18.5), ('answer', scene_answer, 8.0, 7.5), ('recap', scene_recap, 8.0, 7.5)]

CAPTIONS = {
    'en': {
        'title': [(0, 'What actually happens between pressing Ask and seeing the answer?')],
        'machines': [(0, "Four machines, all the company's own. During a question, the files never leave the file server: only "
                         'short passages travel.')],
        'signin': [(0, 'Yousef asks. The file server first asks who he is, and his PC answers with his Windows sign-in, a ticket '
                       'from the domain controller. He never types a password.')],
        'token': [(0, "The file server checks the ticket itself, and Windows hands it Yousef's identity: who he is, and every "
                      'group he belongs to.')],
        'permissions': [(0, "Before anything is searched, Windows' permissions decide which files he may open: 213 of 503.")],
        'waits': [(0, "Here's the part you don't see. Yousef's request is held open on the file server while the work happens."),
                  (8.0, 'The GPU worker opens no port. It always has a request of its own waiting there: any work for me? '
                        'The job goes out on that waiting request.'),
                  (15.0, "The GPU turns the question into 1,024 numbers. The result comes back signed, and Yousef's request "
                         'carries on.')],
        'search': [(0, 'The search compares those numbers with every passage in his files, and the words too. Thirty come out.')],
        'rerank': [(0, 'A second trip to the GPU, the same way: another model reads the thirty with the question and keeps the '
                       'best five.')],
        'live': [(0, 'Then Windows is asked once more, as Yousef, for each file. If his access was taken away a minute ago, that '
                     'file is dropped.')],
        'reader': [(0, 'Only now does the model that writes the answer see anything: fixed rules, those five passages, the question.'),
                   (10.0, 'It must answer from them alone, as JSON, and say which passages it used.')],
        'answer': [(0, 'The answer, the file and the page, about a second and a half after Ask.')],
        'recap': [(0, "That's the whole trip. Most of it is the models on the GPU; the permission checks take a few milliseconds.")],
    },
    'he': {
        'title': [(0, 'מה בעצם קורה בין הלחיצה על "שאל" לבין התשובה?')],
        'machines': [(0, 'ארבעה מחשבים, כולם של החברה. בזמן שאלה הקבצים לא יוצאים משרת הקבצים: רק קטעים קצרים עוברים.')],
        'signin': [(0, 'יוסף שואל. שרת הקבצים קודם שואל מי הוא, והמחשב שלו עונה בכניסת Windows שלו: כרטיס משרת הדומיין. '
                       'הוא לא מקליד סיסמה.')],
        'token': [(0, 'שרת הקבצים בודק את הכרטיס בעצמו, ו-Windows מוסר לו את הזהות של יוסף: מי הוא, וכל קבוצה שהוא חבר בה.')],
        'permissions': [(0, 'לפני שמחפשים משהו, ההרשאות של Windows קובעות אילו קבצים מותר לו לפתוח: 213 מתוך 503.')],
        'waits': [(0, 'זה החלק שלא רואים. הבקשה של יוסף מוחזקת פתוחה בשרת הקבצים בזמן שהעבודה נעשית.'),
                  (8.0, 'תוכנת ה-GPU לא פותחת שום פורט. תמיד יש לה בקשה משלה שממתינה שם: יש לי עבודה? המשימה יוצאת על '
                        'הבקשה הממתינה הזו.'),
                  (15.0, 'ה-GPU הופך את השאלה ל-1,024 מספרים. התוצאה חוזרת חתומה, והבקשה של יוסף ממשיכה.')],
        'search': [(0, 'החיפוש משווה את המספרים האלה לכל קטע בקבצים שלו, וגם את המילים. שלושים קטעים עולים.')],
        'rerank': [(0, 'נסיעה שנייה ל-GPU, באותה דרך: מודל נוסף קורא את השלושים יחד עם השאלה ומשאיר את חמשת הטובים.')],
        'live': [(0, 'ואז שואלים את Windows שוב, בתור יוסף, על כל קובץ. אם הגישה שלו נלקחה לפני דקה, הקובץ נופל.')],
        'reader': [(0, 'רק עכשיו המודל שכותב את התשובה רואה משהו: כללים קבועים, חמשת הקטעים, והשאלה.'),
                   (10.0, 'הוא חייב לענות רק מהם, ב-JSON, ולציין באילו קטעים השתמש.')],
        'answer': [(0, 'התשובה, הקובץ והעמוד, בערך שנייה וחצי אחרי הלחיצה.')],
        'recap': [(0, 'זו כל הדרך. רובה הוא המודלים ב-GPU; בדיקות ההרשאות לוקחות כמה אלפיות שנייה.')],
    },
}

# The cuts: (scene, seconds), with their own captions where the scene is shortened.
SOCIAL = [('title', 3.0), ('signin', 8.0), ('permissions', 6.0), ('waits', 12.0), ('reader', 10.0), ('answer', 6.0)]
SOCIAL_CAPS = {
    'en': {'title': [(0, 'What happens when you ask the file server a question?')],
           'signin': [(0, 'His PC signs him in with Windows: a ticket, no password.')],
           'permissions': [(0, 'Windows decides first: he may open 213 of 503 files.')],
           'waits': [(0, 'His request waits on the file server. The GPU worker, which opens no port, picks up the job and sends '
                         'the result back signed.')],
           'reader': [(0, 'Only five passages reach the model that writes the answer, with fixed rules.')],
           'answer': [(0, 'Answer, file and page: about a second and a half.')]},
    'he': {'title': [(0, 'מה קורה כששואלים את שרת הקבצים שאלה?')],
           'signin': [(0, 'המחשב שלו מכניס אותו עם Windows: כרטיס, בלי סיסמה.')],
           'permissions': [(0, 'קודם Windows מחליט: מותר לו לפתוח 213 מתוך 503 קבצים.')],
           'waits': [(0, 'הבקשה שלו ממתינה בשרת הקבצים. תוכנת ה-GPU, שלא פותחת שום פורט, אוספת את המשימה ומחזירה תוצאה חתומה.')],
           'reader': [(0, 'רק חמישה קטעים מגיעים למודל שכותב את התשובה, עם כללים קבועים.')],
           'answer': [(0, 'תשובה, קובץ ועמוד: בערך שנייה וחצי.')]},
}
SHORT = [('machines', 6.0), ('permissions', 6.0), ('waits', 15.0), ('rerank', 7.0), ('reader', 12.0), ('answer', 7.0)]
SHORT_CAPS = {'en': {
    'machines': [(0, "How it works: four machines, all the company's own. During a question, the files never leave the file server.")],
    'permissions': [(0, 'Yousef asks, signed in with Windows. First, his permissions decide what he may open: 213 of 503 files.')],
    'waits': [(0, 'His request waits on the file server. The GPU worker opens no port: its own request waits there for work, '
                  'picks up the job, and sends 1,024 numbers back, signed.')],
    'rerank': [(0, 'Every passage was turned into numbers the same way, once. The closest thirty go to a second model, which '
                   'keeps five.')],
    'reader': [(0, 'Only then does the model that writes the answer see anything: fixed rules, five passages, the question.')],
    'answer': [(0, 'The answer, the file and the page, about a second and a half after Ask.')]}}


def film_frames(scenes, caps, lang, cap, ctx, table=None):
    """scenes: [(name, seconds)] from table (film A's by default); the captions for each scene. Returns (seconds,
    frame(t), the .srt's lines)."""
    base = {n: (fn, full) for n, fn, full, _ in (table or A_SCENES)}
    plan = [(n, base[n][0], dur, base[n][1]) for n, dur in scenes]
    total = sum(p[2] for p in plan)

    def frame(t):
        im = Image.new('RGB', (W, H), BG)
        d = ImageDraw.Draw(im)
        ctx['_im'] = im
        acc = 0.0
        for n, fn, dur, full in plan:
            if t < acc + dur or (n, fn, dur, full) == plan[-1]:
                tau = t - acc
                u = tau * (full / dur)
                fn(d, cap, u, ctx)
                lines = caps.get(n, [])
                cur = [(s * dur / full, txt) for s, txt in lines if s * dur / full <= tau + 1e-6]
                if cur:
                    s0, txt = cur[-1]
                    caption(d, txt, ease(tau, s0, 0.3), lang)
                else:
                    caption(d, '', 0, lang)
                fade = min(ease(tau, 0, 0.25), 1 - ease(tau, dur - 0.25, 0.25)) if dur > 1 else 1
                if fade < 1:
                    im = Image.blend(Image.new('RGB', (W, H), BG), im, max(0.0, fade))
                return im
            acc += dur
        return im
    srt = []
    acc = 0.0
    for n, fn, dur, full in plan:
        lines = caps.get(n, [])
        for i, (s, txt) in enumerate(lines):
            a = acc + s * dur / full
            b = acc + (lines[i + 1][0] * dur / full if i + 1 < len(lines) else dur)
            srt.append((a, b, txt))
        acc += dur
    return total, frame, srt


def context(cap):
    shares = snapshot_shares()
    by = dict(cap.d.get('permissions', {}).get('by_share', []))
    order = sorted(shares, key=lambda s: -by.get(s, 0))
    groups = []
    for t in cap.d.get('token', []):
        n = t.get('name') or t.get('sid')
        if n and n not in groups:
            groups.append(n)
    user = cap.d.get('user', '')
    groups.sort(key=lambda n: (n.lower() != user.lower(), not n.upper().startswith('CONTOSO\\'), n.lower()))
    meta = load_json(INDEX / 'meta.json')
    chunks = [json.loads(ln) for ln in open(INDEX / 'chunks.jsonl', encoding='utf-8')]
    units = sum(1 for c in chunks if c['kind'] == 'unit')
    shot = None
    p = J / 'cl1-answer.png'
    if p.exists():
        shot = Image.open(p).convert('RGB')
        box = ANSWER_CROP if ANSWER_CROP else (0, 0, shot.width, shot.height)
        shot = shot.crop(box)
    ctx = {'shares': [(s, shares[s]) for s in order], 'by_share': by, 'groups': groups,
           'can_open': cap.d.get('permissions', {}).get('can_open', 0), 'of_files': cap.d.get('permissions', {}).get('of_files', 0),
           'units': units, 'shot': shot, 'meta': meta, 'chunks': len(chunks), 'files': meta.get('files', 0)}
    # film B: real files, passages, pictures and numbers from the index
    snap = load_json(ACL_SNAPSHOT)
    ctx['types'] = Counter(Path(f['path']).suffix.lower() for f in snap['files']).most_common()
    ctx['shares_all'] = sorted(shares.items(), key=lambda x: -x[1])
    ctx['snap_taken'] = snap.get('taken', '')[:10]

    def unit(file_part, needle=''):
        return next((c for c in chunks if c['kind'] == 'unit' and file_part in c['file'] and needle.lower() in c['text'].lower()), None)
    ctx['read_example'] = unit('Travel and Expense Policy.pdf', 'business class')
    pics = []
    for part, model in (('Scan_0042.pdf', 'Qwen3.5 2B read the scan'), ('IMG_2214.jpg', 'Gemma 4 E4B described the photo')):
        c = unit(part)
        if not c:
            continue
        desc = ' '.join(c['text'].split('\n', 1)[-1].replace(' | ', ' ').split())
        desc = desc.split(' canary-')[0]
        pics.append({'file': c['file'], 'model': model, 'desc': desc, 'thumb': thumb(CORPUS / c['file'])})
    ctx['pictures'] = pics
    ctx['pictures_n'] = meta.get('vision_reads', 0) + meta.get('vision_cached', 0)
    hits = cap.d.get('hits') or []
    ctx['passages'] = [h for h in hits[:3]] + [next(c for c in chunks if c['kind'] == 'card' and hits and c['file'] == hits[0]['file'])] \
        if hits else []
    if len(ctx['passages']) == 4:
        ctx['passages'][3] = dict(ctx['passages'][3], loc='its card (file name and folder)')
    memo = next((i for i, c in enumerate(chunks) if c['kind'] == 'unit' and hits and c['file'] == hits[0]['file']), None)
    ctx['memo'] = chunks[memo] if memo is not None else chunks[0]
    import numpy as np
    vec = np.load(INDEX / 'vectors.npy', mmap_mode='r')
    ctx['memo_vec'] = [float(x) for x in vec[memo if memo is not None else 0][:24]]
    dense = (cap.d.get('search') or {}).get('dense_top') or []
    ctx['memo_sim'] = next((r['score'] for r in dense if hits and r.get('file') == hits[0]['file']), 0.0)
    ctx['his_passages'] = (cap.d.get('search') or {}).get('passages_searched', 0)
    ctx['vec_mb'] = (INDEX / 'vectors.npy').stat().st_size / 1e6
    ctx['text_mb'] = (INDEX / 'chunks.jsonl').stat().st_size / 1e6
    lp = J / 'trace-lina.json'
    ctx['lina'] = Capture(lp) if lp.exists() else cap
    return ctx


def thumb(path, height=380):
    """A picture of the file itself: the scan's first page, or the photo."""
    try:
        if str(path).lower().endswith('.pdf'):
            import pypdfium2 as pdfium
            doc = pdfium.PdfDocument(str(path))
            try:
                im = doc[0].render(scale=1.2).to_pil().convert('RGB')
            finally:
                doc.close()
        else:
            im = Image.open(path).convert('RGB')
        im.thumbnail((560, height))
        return im
    except Exception:
        return None


ANSWER_CROP = (0, 0, 1280, 976)          # CLIENT1's screen without its taskbar


# --- rendering ------------------------------------------------------------------------------------------------------------
def render(path, seconds, frame):
    p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                          '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-'] + ENC + [str(path)], stdin=subprocess.PIPE)
    for i in range(int(round(seconds * FPS))):
        p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f'ffmpeg failed on {path}')


def srt_time(s):
    ms = int(round(s * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


def write_srt(path, srt):
    Path(path).write_text(''.join(f'{i}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n' for i, (a, b, t) in enumerate(srt, 1)),
                          encoding='utf-8')


def trace_path(name):
    p = J / f'trace-{name}.json'
    return p if p.exists() else J / 'trace-smoke.json'


_FILMS = {}


def films():
    if _FILMS:
        return _FILMS
    cap = Capture(trace_path('yousef'))
    ctx = context(cap)
    full = [(n, dur) for n, _, dur, _ in A_SCENES]
    _FILMS.update({
        'journey': lambda: film_frames(full, CAPTIONS['en'], 'en', cap, ctx),
        'journey-he': lambda: film_frames(full, CAPTIONS['he'], 'he', cap, ctx),
        'social': lambda: film_frames(SOCIAL, SOCIAL_CAPS['en'], 'en', cap, ctx),
        'social-he': lambda: film_frames(SOCIAL, SOCIAL_CAPS['he'], 'he', cap, ctx),
        'short': lambda: film_frames(SHORT, SHORT_CAPS['en'], 'en', cap, ctx),
        'indexing': lambda: film_frames([(n, dur) for n, _, dur, _ in B_SCENES], B_CAPS['en'], 'en', cap, ctx, B_SCENES),
        'reader': lambda: film_frames([(n, dur) for n, _, dur, _ in C_SCENES], C_CAPS['en'], 'en', cap, ctx, C_SCENES),
    })
    return _FILMS


def short(out):
    """For edit.py: film A in about a minute. Returns (seconds, caption text)."""
    total, frame, srt = films()['short']()
    render(out, total, frame)
    return total, ' '.join(t for _, _, t in srt)


def preview(which=('A', 'B', 'C')):
    """One still per scene of films A, B and C (and A's first Hebrew caption), and a contact sheet of each."""
    out = MEDIA / 'journey-preview'
    out.mkdir(parents=True, exist_ok=True)
    F = films()
    for letter, name, table in (('A', 'journey', A_SCENES), ('B', 'indexing', B_SCENES), ('C', 'reader', C_SCENES)):
        if letter not in which:
            continue
        total, frame, _ = F[name]()
        shots, acc = [], 0.0
        for i, (n, _, dur, still) in enumerate(table, 1):
            p = out / f'{letter}{i:02d}-{n}.png'
            frame(acc + still).save(p)
            shots.append(p)
            acc += dur
        cols = 3
        rows = (len(shots) + cols - 1) // cols
        sheet = Image.new('RGB', (cols * 640 + (cols + 1) * 16, rows * 360 + (rows + 1) * 16), (2, 6, 14))
        for k, p in enumerate(shots):
            sheet.paste(Image.open(p).resize((640, 360), Image.LANCZOS), (16 + (k % cols) * 656, 16 + (k // cols) * 376))
        sheet.save(out / f'contact-sheet-{letter}.png')
    if 'A' in which:                                # the Hebrew captions, on the centrepiece
        total, frame, _ = F['journey-he']()
        acc = sum(dur for n, _, dur, _ in A_SCENES[:5])
        frame(acc + 16.0).save(out / 'A06-waits-he.png')
    print('previews in', out)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'preview'
    if cmd == 'preview':
        preview(tuple(sys.argv[2:]) or ('A', 'B', 'C'))
        return
    names = sys.argv[2:] or ['journey', 'journey-he', 'social', 'social-he', 'indexing', 'reader']
    F = films()
    MEDIA.mkdir(parents=True, exist_ok=True)
    for n in names:
        total, frame, srt = F[n]()
        render(MEDIA / f'{n}.mp4', total, frame)
        write_srt(MEDIA / f'{n}.srt', srt)
        print(f'{n}: {total:.1f} s')


if __name__ == '__main__':
    main()
