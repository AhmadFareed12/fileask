# -*- coding: utf-8 -*-
"""How it works, step by step, for the story cut (demo/edit-explorer.py --only story): six cards, one phase each, with its
own picture and its own sentence, in the film's style. The pictures are built from the film's own pieces where they can
be: the search box with the words, the result row, Lina's empty result.

    step_items(assets)   -> [('card', seconds, draw(tau)), ...] for edit-explorer's render()
    assets: typed (the search box crop), found (the result row crop), lina (her box and "No items match"), s_scan (seconds)"""
import random

from PIL import Image, ImageDraw

from explainer import ACCENT, BG, GREEN, INK, MUTE, RED, SOFT, TEAL, ease, font, lines_of, mix

W, H = 1920, 1080
N = 6
PANEL = (17, 26, 46)                                    # a card face, a shade above the background
PAPER = (241, 245, 249)                                 # a file
DIM = (40, 52, 76)                                      # a file that is not yours
YOUSEF, LINA = (47, 91, 234), (180, 35, 122)


def text(d, xy, s, size, weight='regular', fill=INK, anchor=None):
    d.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor)


def wrap(d, x, y, s, size, fill, width, weight='regular', gap=1.3):
    for ln in lines_of(d, s, font(size, weight), width):
        d.text((x, y), ln, font=font(size, weight), fill=fill)
        y += int(size * gap)
    return y


def frame(k, title, body, tau):
    """The card's frame: the step, its title, and the sentence under the picture."""
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    a = ease(tau, 0.1, 0.4)
    text(d, (80, 56), f'How it works  ·  {k} of {N}', 24, 'semi', mix(TEAL, a))
    text(d, (80, 92), title, 54, 'bold', mix(INK, a))
    for i in range(N):
        d.rounded_rectangle([80 + i * 46, 170, 80 + i * 46 + 36, 176], radius=3, fill=mix(ACCENT if i < k else DIM, a))
    wrap(d, 80, 820, body, 36, mix(SOFT, ease(tau, 0.9, 0.5)), 1760)
    return im, d


def arrow(d, x0, y, x1, a, col=SOFT):
    c = mix(col, a)
    d.line([(x0, y), (x1 - 6, y)], fill=c, width=4)
    d.polygon([(x1, y), (x1 - 20, y - 12), (x1 - 20, y + 12)], fill=c)


def card(d, x, y, w, h, a, fill=PANEL, outline=None):
    d.rounded_rectangle([x, y, x + w, y + h], radius=14, fill=mix(fill, a), outline=mix(outline, a) if outline else None, width=3)


def doc(d, x, y, kind, a):
    """A file: Word, PDF, Excel, or a scan with a drawing on it."""
    col = {'Word': (43, 87, 154), 'PDF': (200, 40, 40), 'Excel': (33, 115, 70), 'Scan': (90, 90, 90)}[kind]
    d.rounded_rectangle([x, y, x + 150, y + 190], radius=10, fill=mix(PAPER, a))
    d.rounded_rectangle([x, y, x + 150, y + 40], radius=10, fill=mix(col, a))
    d.rectangle([x, y + 20, x + 150, y + 40], fill=mix(col, a))
    text(d, (x + 75, y + 20), kind, 20, 'bold', mix((255, 255, 255), a, mix(col, a)), 'mm')
    if kind == 'Scan':
        g = mix((70, 70, 70), a, mix(PAPER, a))
        d.rectangle([x + 20, y + 60, x + 130, y + 170], outline=g, width=2)
        for bx, by in ((32, 74), (76, 74), (32, 118), (92, 126)):
            d.rectangle([x + bx, y + by, x + bx + 26, y + by + 16], outline=g, width=2)
    else:
        ln = mix((160, 170, 185), a, mix(PAPER, a))
        for i in range(6):
            d.rectangle([x + 20, y + 62 + i * 18, x + 20 + (110 if i % 3 else 70), y + 66 + i * 18], fill=ln)


def numbers(d, x, y, a, seed, rows=1, per=6):
    """Rows of numbers: what a passage, or your words, become."""
    r = random.Random(seed)
    for i in range(rows):
        s = ' '.join(f'{r.uniform(-0.9, 0.9):+.2f}' for _ in range(per)) + '  …'
        text(d, (x, y + i * 34), s, 22, 'mono', mix(TEAL, a))


def check(d, cx, cy, r, a):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=mix(GREEN, a))
    ink = mix((255, 255, 255), a, mix(GREEN, a))
    k = r / 13.0
    d.line([(cx - 6 * k, cy), (cx - 2 * k, cy + 5 * k), (cx + 7 * k, cy - 5 * k)], fill=ink, width=max(3, int(3 * k)))


def paste(im, crop, box, a, outline):
    x, y, w, h = box
    inset = crop.resize((w, h), Image.LANCZOS)
    im.paste(Image.blend(Image.new('RGB', (w, h), BG), inset, a), (x, y))
    ImageDraw.Draw(im).rectangle([x - 3, y - 3, x + w + 2, y + h + 2], outline=mix(outline, a), width=3)


# --- the six steps --------------------------------------------------------------------------------------------------------------
def step1(tau, A):
    im, d = frame(1, 'Every file on the server, read once',
                  'Every file is read once and cut into passages. Each passage becomes 1,024 numbers that hold its meaning, computed on one '
                  'graphics card. Scans and photos are described by a small vision model, so a drawing with no text in it can still be found.', tau)
    for i, kind in enumerate(('Word', 'PDF', 'Excel', 'Scan')):
        doc(d, 100 + (i % 2) * 175, 240 + (i // 2) * 215, kind, ease(tau, 0.2 + i * 0.15, 0.4))
    a = ease(tau, 0.6, 0.4)
    text(d, (262, 680), 'the files on \\\\fs1', 22, 'regular', mix(MUTE, a), 'mm')
    b = ease(tau, 1.1, 0.5)
    arrow(d, 470, 455, 570, b)
    for i in range(5):
        card(d, 600, 290 + i * 68, 300, 50, b, PAPER)
        ln = mix((160, 170, 185), b, mix(PAPER, b))
        d.rectangle([618, 302 + i * 68, 868, 306 + i * 68], fill=ln)
        d.rectangle([618, 318 + i * 68, 790, 322 + i * 68], fill=ln)
    text(d, (750, 680), 'cut into passages', 22, 'regular', mix(MUTE, b), 'mm')
    c = ease(tau, 2.0, 0.5)
    arrow(d, 930, 455, 1030, c)
    for i in range(5):
        numbers(d, 1050, 302 + i * 68, c, i, per=5)
    text(d, (1230, 680), '1,024 numbers each, on the graphics card', 22, 'regular', mix(MUTE, c), 'mm')
    e = ease(tau, 2.9, 0.5)
    arrow(d, 1410, 455, 1510, e)
    card(d, 1540, 240, 300, 410, e, PANEL, ACCENT)
    text(d, (1690, 282), 'The index', 30, 'bold', mix(INK, e), 'mm')
    for i in range(7):
        d.rounded_rectangle([1570, 322 + i * 38, 1810 - (i % 3) * 40, 344 + i * 38], radius=5, fill=mix(TEAL, e * 0.75))
    f = ease(tau, 3.5, 0.5)
    text(d, (1690, 612), '+ who may open each file', 19, 'regular', mix(SOFT, f), 'mm')
    return im


def step2(tau, A):
    im, d = frame(2, 'Your words become numbers the same way',
                  "You type in Explorer's own search box. A Windows search connector sends the words to the file server, signed in as you. "
                  'There, your words become 1,024 numbers, exactly like every passage.', tau)
    a = ease(tau, 0.2, 0.5)
    paste(im, A['typed'], (100, 380, 945, 120), a, ACCENT)
    text(d, (572, 540), "Explorer's own search box, on your PC", 22, 'regular', mix(MUTE, a), 'mm')
    b = ease(tau, 1.3, 0.5)
    arrow(d, 1080, 440, 1190, b)
    text(d, (1135, 400), 'to the file server,', 18, 'regular', mix(MUTE, b), 'mm')
    text(d, (1135, 482), 'signed in as you', 18, 'regular', mix(MUTE, b), 'mm')
    card(d, 1220, 380, 610, 120, b, PANEL, TEAL)
    numbers(d, 1246, 400, b, 42, rows=2, per=5)
    text(d, (1525, 540), '1,024 numbers, the same way', 22, 'regular', mix(MUTE, b), 'mm')
    return im


def grid(d, x, y, mine, a, cols=24, step=16, n=503):
    """503 dots, one a file: lit if the person may open it; the Projects block in blue, where the Drawings are."""
    for i in range(n):
        cx, cy = x + (i % cols) * step, y + (i // cols) * step
        col = (ACCENT if 138 <= i < 205 else TEAL) if mine(i) else DIM
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=mix(col, a))


def person(d, x, y, name, role, col, initials, n, a):
    d.ellipse([x, y, x + 56, y + 56], fill=mix(col, a))
    text(d, (x + 28, y + 28), initials, 22, 'bold', mix((255, 255, 255), a, mix(col, a)), 'mm')
    text(d, (x + 72, y - 4), name, 30, 'bold', mix(INK, a))
    text(d, (x + 72, y + 34), f'{role}  ·  may open {n} of 503 files', 20, 'regular', mix(SOFT, a))


def step3(tau, A):
    im, d = frame(3, 'Only the files Windows lets you open',
                  "Before anything is searched, Windows' own permissions decide which files are yours. The search runs only over those. "
                  "Lina, an intern, types the same words and gets Explorer's own answer: No items match your search.", tau)
    a = ease(tau, 0.2, 0.5)
    person(d, 100, 230, 'Yousef Nasser', 'Project manager', YOUSEF, 'YN', 213, a)
    grid(d, 112, 330, lambda i: i < 213, a)
    wrap(d, 100, 676, 'Public 138  ·  Projects 67, in blue: where the Drawings are  ·  Finance 5  ·  his own folder', 18, mix(MUTE, a), 540)
    b = ease(tau, 1.5, 0.5)
    person(d, 700, 230, 'Lina Saleh', 'Marketing intern', LINA, 'LS', 146, b)
    grid(d, 712, 330, lambda i: i < 138 or 205 <= i < 213, b)
    wrap(d, 700, 676, 'Public 138  ·  Finance 5  ·  her own folder.  No Projects: the Drawings are not hers.', 18, mix(MUTE, b), 540)
    c = ease(tau, 3.0, 0.5)
    arrow(d, 1140, 480, 1250, c)
    text(d, (1280, 366), 'her PC, the same words', 20, 'regular', mix(MUTE, c))
    paste(im, A['lina_box'], (1280, 398, 590, 75), c, LINA)
    text(d, (1280, 500), "Explorer's own answer", 20, 'regular', mix(MUTE, c))
    paste(im, A['lina_msg'], (1280, 532, 460, 85), c, LINA)
    return im


def step4(tau, A):
    im, d = frame(4, 'The closest passages, then a second look',
                  'The passages closest in meaning are found; a plain word search runs alongside. A second model re-reads the best thirty '
                  'and ranks them. The winner here is a scanned drawing whose name says nothing.', tau)
    a = ease(tau, 0.2, 0.5)
    text(d, (100, 236), 'your words, as numbers', 22, 'regular', mix(MUTE, a))
    card(d, 100, 268, 540, 60, a, PANEL, TEAL)
    numbers(d, 124, 284, a, 42, per=5)
    b = ease(tau, 1.0, 0.5)
    text(d, (100, 366), 'the passages, by how close they are', 22, 'regular', mix(MUTE, b))
    for i, L in enumerate((520, 470, 430, 380, 300, 250, 210, 180, 150, 120)):
        bb = ease(tau, 1.0 + i * 0.08, 0.4)
        d.rounded_rectangle([100, 402 + i * 30, 100 + L, 422 + i * 30], radius=6, fill=mix(ACCENT if i < 3 else (60, 80, 120), bb))
    text(d, (100, 706), '… the best thirty', 22, 'regular', mix(MUTE, b))
    c = ease(tau, 2.5, 0.5)
    arrow(d, 660, 520, 790, c)
    text(d, (725, 478), 'a second model', 18, 'regular', mix(MUTE, c), 'mm')
    text(d, (725, 562), 're-reads them', 18, 'regular', mix(MUTE, c), 'mm')
    e = ease(tau, 3.3, 0.5)
    text(d, (1330, 400), 'the winner', 26, 'bold', mix(TEAL, e), 'mm')
    paste(im, A['found'], (830, 440, 1000, 160), e, TEAL)
    return im


def step5(tau, A):
    s = A.get('s_scan') or 0.7
    im, d = frame(5, 'Windows is asked again, then Explorer shows the file',
                  'Before anything comes back, each file is opened as you by Windows, one more time. Then the files appear in Explorer\'s own '
                  f'list, as the files they are: double-click, and the scan opens. {s:.1f} seconds on the server, in its own log.', tau)
    a = ease(tau, 0.2, 0.5)
    doc(d, 120, 290, 'PDF', a)
    text(d, (195, 512), 'Scan_0042.pdf', 22, 'semi', mix(INK, a), 'mm')
    b = ease(tau, 1.0, 0.5)
    arrow(d, 300, 385, 430, b)
    text(d, (365, 345), 'opened as you,', 18, 'regular', mix(MUTE, b), 'mm')
    text(d, (365, 426), 'by Windows', 18, 'regular', mix(MUTE, b), 'mm')
    check(d, 510, 385, 48, ease(tau, 1.7, 0.5))
    e = ease(tau, 2.5, 0.5)
    arrow(d, 590, 385, 720, e)
    text(d, (1250, 270), "Explorer's own list: the real file, with its icon", 22, 'regular', mix(MUTE, e), 'mm')
    paste(im, A['found'], (750, 305, 1000, 160), e, TEAL)
    f = ease(tau, 3.4, 0.5)
    d.rounded_rectangle([750, 520, 1120, 576], radius=28, fill=mix((30, 41, 59), f))
    text(d, (935, 548), f'{s:.1f} s on the server, in its own log', 22, 'semi', mix(INK, f), 'mm')
    return im


def step6(tau, A):
    im, d = frame(6, 'All of it in the building',
                  "All of it runs on the company's own machines: the file server, and one graphics card for the models. Nothing goes to "
                  'the cloud. English, Hebrew, Arabic.', tau)
    a = ease(tau, 0.2, 0.5)
    card(d, 760, 280, 400, 280, a, PANEL, ACCENT)
    text(d, (960, 322), 'The file server', 30, 'bold', mix(INK, a), 'mm')
    text(d, (960, 362), 'the index  ·  the search  ·  the permissions', 18, 'regular', mix(SOFT, a), 'mm')
    card(d, 800, 410, 320, 110, a, (30, 41, 59), TEAL)
    text(d, (960, 446), 'one graphics card', 24, 'semi', mix(INK, a), 'mm')
    text(d, (960, 484), 'embeddings · reranker · reader · vision', 16, 'regular', mix(MUTE, a), 'mm')
    b = ease(tau, 1.0, 0.5)
    for i, (who, col) in enumerate((("Yousef's PC", YOUSEF), ("a colleague's PC", (100, 116, 139)), ("Lina's PC", LINA))):
        y = 290 + i * 100
        d.line([(420, y + 35), (760, 420)], fill=mix(SOFT, b * 0.6), width=3)
        card(d, 200, y, 220, 70, b, PANEL, col)
        text(d, (310, y + 35), who, 22, 'semi', mix(INK, b), 'mm')
    c = ease(tau, 2.0, 0.5)
    for bx, by, r in ((1500, 430, 60), (1560, 400, 75), (1630, 430, 60), (1565, 450, 70)):
        d.ellipse([bx - r, by - r, bx + r, by + r], fill=mix(DIM, c))
    text(d, (1565, 430), 'the cloud', 24, 'semi', mix(MUTE, c), 'mm')
    d.line([(1440, 520), (1690, 340)], fill=mix(RED, c), width=8)
    text(d, (1565, 560), 'nothing goes there', 20, 'regular', mix(SOFT, c), 'mm')
    text(d, (960, 640), 'English  ·  Hebrew  ·  Arabic', 26, 'semi', mix(TEAL, ease(tau, 2.8, 0.5)), 'mm')
    return im


STEPS = [(7.5, step1), (6.0, step2), (7.5, step3), (7.0, step4), (7.0, step5), (5.5, step6)]


def step_items(assets):
    return [('card', dur, (lambda tau, f=f: f(tau, assets))) for dur, f in STEPS]
