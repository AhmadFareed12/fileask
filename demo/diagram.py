# -*- coding: utf-8 -*-
"""The "How it works" diagram for the search-bar film, animated, in the film's own style: your files flow into the
index, the user's words come in from Explorer's search box, the relevant passages go to the ranking model and the
small LLM, the response goes back. The shape of the classic RAG diagram, with this system's words.

    how_card(size, tau)   one frame for a 1920x1080 or 1080x1080 cut, tau seconds into the segment
    python demo/diagram.py preview          # stills into demo/media/diagram-preview"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from explainer import ACCENT, BG, BOX, EDGE, GREEN, INK, MUTE, SOFT, TEAL, ease, font, lines_of, mix  # noqa: E402

AMBER = (251, 191, 36)
# the design space: 1000 x 560, scaled into the frame
SRC = [('Word · PDF · Excel', 'the text', 100), ('Scans & photos', 'read by a vision model', 230), ('Permissions', 'who may open what', 360)]
SRC_W = 170
IDX = (330, 190, 200, 150)                 # x, y, w, h
RIGHT = (700, 190, 210, 150)
USER = (805, 60, 36)                       # cx, cy, r
T = {'title': 0.2, 'files': 0.7, 'src': (1.0, 1.4, 1.8), 'index': 2.4, 'arrows': (2.9, 3.3, 3.7), 'user': 4.6, 'query': 5.1,
     'to_right': 6.2, 'right': 6.8, 'response': 7.8, 'lines': (9.2, 10.7, 12.2), 'dot': 9.0}
LINES = ['Every file on the server is read once; each passage becomes 1,024 numbers that hold its meaning, on one graphics card.',
         'Your words become numbers the same way, and the closest passages come back as the files they are.',
         'Only over the files Windows lets you open, checked again before you see them. Nothing leaves the building.']


class Pen:
    """Draws in design coordinates, scaled and offset into the frame."""

    def __init__(self, im, area):
        self.im, self.d = im, ImageDraw.Draw(im)
        x, y, w, h = area
        self.s = min(w / 1000, h / 560)
        self.ox, self.oy = x + (w - 1000 * self.s) / 2, y + (h - 560 * self.s) / 2

    def p(self, x, y):
        return (self.ox + x * self.s, self.oy + y * self.s)

    def f(self, size, weight='regular'):
        return font(max(8, int(round(size * self.s))), weight)

    def box(self, x, y, w, h, a, lit=False, radius=16):
        if a <= 0:
            return
        x0, y0 = self.p(x, y + (1 - a) * 12)
        x1, y1 = self.p(x + w, y + h + (1 - a) * 12)
        self.d.rounded_rectangle([x0, y0, x1, y1], radius=radius * self.s, fill=mix(BOX, a), outline=mix(ACCENT if lit else EDGE, a),
                                 width=max(1, int(round((3 if lit else 2) * self.s))))

    def text(self, x, y, s, size, weight='regular', col=INK, a=1.0, anchor='la', knock=False):
        """knock: a patch of background behind the words, so a label can sit on an arrow's line."""
        if a <= 0:
            return
        fnt = self.f(size, weight)
        if knock:
            x0, y0, x1, y1 = self.d.textbbox(self.p(x, y), s, font=fnt, anchor=anchor)
            self.d.rectangle([x0 - 5, y0 - 3, x1 + 5, y1 + 3], fill=BG)
        self.d.text(self.p(x, y), s, font=fnt, fill=mix(col, a), anchor=anchor)

    def arrow(self, x0, y0, x1, y1, a, col=MUTE, width=3):
        """A line growing from (x0, y0) toward (x1, y1), with its head once it is nearly there."""
        if a <= 0:
            return
        xe, ye = x0 + (x1 - x0) * a, y0 + (y1 - y0) * a
        self.d.line([self.p(x0, y0), self.p(xe, ye)], fill=col, width=max(1, int(round(width * self.s))))
        if a > 0.92:
            ang = math.atan2(y1 - y0, x1 - x0)
            head = 13
            tip = self.p(x1, y1)
            l = self.p(x1 - head * math.cos(ang - 0.42), y1 - head * math.sin(ang - 0.42))
            r = self.p(x1 - head * math.cos(ang + 0.42), y1 - head * math.sin(ang + 0.42))
            self.d.polygon([tip, l, r], fill=col)

    def dot(self, x, y, col=TEAL, r=7):
        x0, y0 = self.p(x, y)
        rr = r * self.s
        self.d.ellipse([x0 - rr, y0 - rr, x0 + rr, y0 + rr], fill=col)


def route(tau):
    """Where the query's dot is: user -> index -> the right box -> user, 4.5 s a lap."""
    legs = [((USER[0] - 30, USER[1] + 26), (IDX[0] + IDX[2] - 10, IDX[1] - 4)),
            ((IDX[0] + IDX[2], IDX[1] + IDX[3] / 2), (RIGHT[0], RIGHT[1] + RIGHT[3] / 2)),
            ((RIGHT[0] + RIGHT[2] / 2 + 25, RIGHT[1]), (USER[0] + 13, USER[1] + USER[2] + 4))]
    ph = (tau % 4.5) / 4.5
    k = min(2, int(ph * 3))
    f = ph * 3 - k
    (x0, y0), (x1, y1) = legs[k]
    return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f


def draw_how(im, tau, area, lines_area=None):
    pen = Pen(im, area)
    cur = {k: (tau >= v) for k, v in T.items() if not isinstance(v, tuple)}
    pen.text(0, 0, 'How it works', 30, 'bold', INK, ease(tau, T['title'], 0.5))
    pen.text(0, 42, 'The shape of RAG, retrieval-augmented generation, with this system’s pieces.', 16, 'regular', MUTE, ease(tau, T['title'] + 0.3, 0.5))
    # your files
    pen.text(0, 92, 'Your files, on the file server', 17, 'semi', ACCENT, ease(tau, T['files'], 0.4))
    ix, iy, iw, ih = IDX
    for k, (name, label, y) in enumerate(SRC):
        a = ease(tau, T['src'][k], 0.45)
        pen.box(0, y + 22, SRC_W, 60, a)
        pen.text(14, y + 52, name, 17, 'semi', INK, a, 'lm')
        b = ease(tau, T['arrows'][k], 0.6)
        x0, y0 = SRC_W, y + 52
        x1, y1 = ix, iy + 30 + k * 45
        pen.arrow(x0, y0, x1, y1, b, mix(MUTE, 1))
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        pen.text(mx, my, label, 13, 'regular', SOFT, ease(tau, T['arrows'][k] + 0.3, 0.4), 'mm', knock=b > 0)
    # the index
    a = ease(tau, T['index'], 0.5)
    lit = T['index'] <= tau < T['user']
    pen.box(ix, iy, iw, ih, a, lit)
    pen.text(ix + iw / 2, iy + 36, 'Index', 28, 'bold', INK, a, 'mm')
    pen.text(ix + iw / 2, iy + 78, 'each passage: 1,024 numbers', 15, 'regular', TEAL, a, 'mm')
    pen.text(ix + iw / 2, iy + 100, 'that hold its meaning', 15, 'regular', TEAL, a, 'mm')
    pen.text(ix + iw / 2, iy + 126, '+ who may open each file', 15, 'regular', SOFT, a, 'mm')
    # the user and the query
    ux, uy, ur = USER
    a = ease(tau, T['user'], 0.5)
    if a > 0:
        cx, cy = pen.p(ux, uy)
        rr = ur * pen.s
        pen.d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=mix(BOX, a), outline=mix(ACCENT, a), width=max(1, int(round(3 * pen.s))))
        pen.text(ux, uy, 'User', 20, 'bold', INK, a, 'mm')
        pen.text(ux - ur - 12, uy - 2, 'Explorer’s search box', 14, 'regular', MUTE, a, 'rm')
    b = ease(tau, T['query'], 0.7)
    pen.arrow(ux - 30, uy + 26, ix + iw - 10, iy - 6, b, mix(ACCENT, 1))
    mx, my = (ux - 30 + ix + iw - 10) / 2, (uy + 26 + iy - 6) / 2
    pen.text(mx - 8, my - 14, 'query', 18, 'semi', INK, ease(tau, T['query'] + 0.4, 0.4), 'rm', knock=b > 0)
    pen.text(mx - 8, my + 8, 'the words become numbers too', 13, 'regular', MUTE, ease(tau, T['query'] + 0.6, 0.4), 'rm', knock=b > 0)
    # index -> the models
    rx, ry, rw, rh = RIGHT
    b = ease(tau, T['to_right'], 0.7)
    pen.arrow(ix + iw, iy + ih / 2, rx - 4, ry + rh / 2, b, mix(MUTE, 1))
    gx = (ix + iw + rx) / 2
    pen.text(gx, iy + ih / 2 - 34, 'query +', 15, 'semi', INK, ease(tau, T['to_right'] + 0.3, 0.4), 'mm', knock=b > 0)
    pen.text(gx, iy + ih / 2 - 14, 'relevant passages', 15, 'semi', INK, ease(tau, T['to_right'] + 0.3, 0.4), 'mm', knock=b > 0)
    pen.text(gx, iy + ih / 2 + 16, 'only what you may open', 12, 'regular', GREEN, ease(tau, T['to_right'] + 0.6, 0.4), 'mm', knock=b > 0)
    a = ease(tau, T['right'], 0.5)
    lit = T['right'] <= tau < T['response'] + 1.0
    pen.box(rx, ry, rw, rh, a, lit)
    pen.text(rx + rw / 2, ry + 34, 'Ranking model', 20, 'bold', INK, a, 'mm')
    pen.text(rx + rw / 2, ry + 62, '+ a small LLM', 20, 'bold', INK, a, 'mm')
    pen.text(rx + rw / 2, ry + 96, 'on one graphics card', 15, 'regular', TEAL, a, 'mm')
    pen.text(rx + rw / 2, ry + 120, 'in the building', 15, 'regular', TEAL, a, 'mm')
    # the response
    b = ease(tau, T['response'], 0.7)
    pen.arrow(rx + rw / 2 + 25, ry - 4, ux + 13, uy + ur + 4, b, mix(ACCENT, 1))
    lx, ly = rx + rw / 2 + 48, (ry + uy + ur) / 2
    pen.text(lx, ly - 6, 'response', 18, 'semi', INK, ease(tau, T['response'] + 0.4, 0.4), 'lm')
    pen.text(lx, ly + 16, 'the files, or an answer', 12, 'regular', MUTE, ease(tau, T['response'] + 0.6, 0.4), 'lm')
    pen.text(lx, ly + 32, 'with the file and the page', 12, 'regular', MUTE, ease(tau, T['response'] + 0.6, 0.4), 'lm')
    # the query's trip, once everything is there
    if tau >= T['dot']:
        x, y = route(tau - T['dot'])
        pen.dot(x, y)
    # the three lines
    if lines_area:
        lx, ly, lw, size = lines_area
        d = ImageDraw.Draw(im)
        y = ly
        for k, s in enumerate(LINES):
            a = ease(tau, T['lines'][k], 0.5)
            d.ellipse([lx, y + size * 0.35, lx + size * 0.5, y + size * 0.85], fill=mix(ACCENT, a))
            for ln in lines_of(d, s, font(size, 'semi'), lw - size):
                d.text((lx + size, y), ln, font=font(size, 'semi'), fill=mix(INK, a))
                y += int(size * 1.3)
            y += int(size * 0.7)


def how_card(size, tau):
    im = Image.new('RGB', size, BG)
    if size[0] >= 1600:
        draw_how(im, tau, (80, 50, 1760, 660), (100, 760, 1720, 30))
    else:
        draw_how(im, tau, (40, 40, 1000, 560), (50, 700, 980, 24))
    return im


if __name__ == '__main__':
    out = HERE / 'media' / 'diagram-preview'
    out.mkdir(parents=True, exist_ok=True)
    for size, tag in (((1920, 1080), 'wide'), ((1080, 1080), 'square')):
        for t in (3.0, 7.0, 14.0):
            how_card(size, t).save(out / f'{tag}-{t:04.1f}.png')
    print('previews in', out)
