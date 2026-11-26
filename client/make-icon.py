# -*- coding: utf-8 -*-
"""Draws the app's icon (AskContoso.ico, 16 to 256 px): a blue rounded square with a white speech bubble holding a
magnifier. Run once; the .ico is committed.   python client/make-icon.py"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BLUE, WHITE = (47, 91, 234), (255, 255, 255)


def draw(size):
    s = 8                                              # supersampled, then shrunk: smooth edges at every size
    n = size * s
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=n * 0.22, fill=BLUE)
    # the bubble
    bx0, by0, bx1, by1 = n * 0.16, n * 0.18, n * 0.84, n * 0.68
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=n * 0.14, fill=WHITE)
    d.polygon([(n * 0.30, by1 - n * 0.02), (n * 0.44, by1 - n * 0.02), (n * 0.26, n * 0.84)], fill=WHITE)
    # the magnifier inside it
    cx, cy, r = n * 0.46, n * 0.41, n * 0.11
    w = max(1, int(n * 0.045))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=BLUE, width=w)
    d.line([(cx + r * 0.72, cy + r * 0.72), (cx + r * 1.55, cy + r * 1.55)], fill=BLUE, width=int(w * 1.3))
    return im.resize((size, size), Image.LANCZOS)


def main():
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    ims = [draw(z) for z in sizes]
    out = HERE / 'AskContoso.ico'
    ims[-1].save(out, format='ICO', sizes=[(z, z) for z in sizes], append_images=ims[:-1])
    ims[-1].save(HERE / 'AskContoso-256.png')
    print('wrote', out)


if __name__ == '__main__':
    main()
