# -*- coding: utf-8 -*-
"""The film's explainer segments, drawn frame by frame with Pillow and encoded by ffmpeg, in the film's own style:
    flow(out)   "How it works": the files become passages and embeddings; a question goes through search (only files the
                person may open), the reranker and a small reader model, to an answer with its source
    code(out)   "And it's code": the whole flow from a program, the lines typed out, then what they print
    rag(out)    "What is RAG?": retrieval, augmented, generation
Each returns (seconds, caption text for the .srt).

    python demo/explainer.py preview      # stills of a few moments of each, into demo/media/preview"""
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1920, 1080, 30
FONTS = Path(r'C:\Windows\Fonts')
BG, INK, SOFT, MUTE = (11, 18, 32), (241, 245, 249), (203, 213, 225), (148, 163, 184)
ACCENT, TEAL, GREEN, RED = (96, 165, 250), (45, 212, 191), (74, 222, 128), (248, 113, 113)
BOX, EDGE, BAR = (22, 33, 56), (51, 65, 85), (17, 26, 45)
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-r', str(FPS),
       '-video_track_timescale', '15360', '-an']
_fonts = {}


def font(size, weight='regular'):
    key = (size, weight)
    if key not in _fonts:
        name = {'regular': 'segoeui.ttf', 'bold': 'segoeuib.ttf', 'semi': 'seguisb.ttf', 'mono': 'consola.ttf',
                'monob': 'consolab.ttf'}[weight]
        _fonts[key] = ImageFont.truetype(str(FONTS / name), size)
    return _fonts[key]


def mix(c, a, base=BG):
    a = max(0.0, min(1.0, a))
    return tuple(int(base[i] + (c[i] - base[i]) * a) for i in range(3))


def ease(t, start, dur=0.45):
    x = max(0.0, min(1.0, (t - start) / dur))
    return x * x * (3 - 2 * x)


def lines_of(d, text, fnt, width):
    out, cur = [], ''
    for word in text.split():
        t = (cur + ' ' + word).strip()
        if d.textlength(t, font=fnt) <= width:
            cur = t
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


def text_block(d, x, y, text, fnt, fill, width, gap=1.3):
    for line in lines_of(d, text, fnt, width):
        d.text((x, y), line, font=fnt, fill=fill)
        y += int(fnt.size * gap)
    return y


def render(path, seconds, frame):
    """frame(t) draws one moment; the frames go straight into ffmpeg."""
    p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                          '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-'] + ENC + [str(path)], stdin=subprocess.PIPE)
    for i in range(int(round(seconds * FPS))):
        p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f'ffmpeg failed on {path}')


def box(d, x, y, w, h, title, detail, a, active, mono=None):
    """A step: a rounded box that fades and rises in; its border lights up while it's the one being explained."""
    if a <= 0:
        return
    y = y + int((1 - a) * 18)
    d.rounded_rectangle([x, y, x + w, y + h], radius=18, fill=mix(BOX, a), outline=mix(ACCENT if active else EDGE, a),
                        width=3 if active else 2)
    d.text((x + 18, y + 14), title, font=font(29, 'bold'), fill=mix(INK, a))
    yy = text_block(d, x + 18, y + 58, detail, font(20), mix(SOFT, a), w - 36, gap=1.25)
    if mono:
        d.text((x + 18, yy + 4), mono, font=font(19, 'mono'), fill=mix(TEAL, a))


def arrow(d, x1, y1, x2, y2, p, lit):
    if p <= 0:
        return
    col = ACCENT if lit else MUTE
    xe, ye = x1 + (x2 - x1) * p, y1 + (y2 - y1) * p
    d.line([(x1, y1), (xe, ye)], fill=col, width=4)
    if p > 0.85:
        if x2 != x1:                                 # pointing right
            d.polygon([(x2, y2), (x2 - 14, y2 - 9), (x2 - 14, y2 + 9)], fill=col)
        else:                                        # pointing down
            d.polygon([(x2, y2), (x2 - 9, y2 - 14), (x2 + 9, y2 - 14)], fill=col)


def caption(d, text, a):
    d.rounded_rectangle([60, 838, W - 60, 1040], radius=20, fill=BAR)
    if a > 0:
        text_block(d, 96, 868, text, font(33), mix(INK, a, BAR), W - 192, gap=1.32)


# --- "How it works" -------------------------------------------------------------------------------------------------
ROW1 = [('File server', '503 files: Word, PDF, Excel, scans, photos', None),
        ('Read', 'text from every file; scans and photos described by a small vision model', None),
        ('Cut into passages', 'a page, a section, a block of rows', None),
        ('Embeddings', 'each passage becomes 1,024 numbers for its meaning, on the graphics card', '[0.12, -0.48, 0.91 ...]'),
        ('Index', 'the passages, their numbers, and who may open each file', None)]
ROW2 = [('Question', 'in plain words: English, Hebrew, Arabic', None),
        ('Embedding', 'the question becomes numbers, the same way', '[0.10, -0.51, 0.88 ...]'),
        ('Search', 'closest in meaning and in words, only in files this person may open', None),
        ('Rerank', 'a second model re-reads the best 30, keeps 5', None),
        ('Reader', 'a small language model writes 1-3 sentences from those 5 only', None),
        ('Answer', 'with the file and the page', None)]
SAY = ["It starts with the company's file server, as it is.",
       "A program reads every file. Scanned drawings and photos have no text, so a small vision model writes down "
       "what's in them.",
       'Each file is cut into passages small enough to point to: a page, a section, a block of rows.',
       'An embedding model turns each passage into 1,024 numbers that capture its meaning. Passages that mean similar '
       'things get similar numbers. This runs on the graphics card.',
       'The index keeps the passages, their numbers, and who may open each file.',
       'Now someone asks a question, in plain words.',
       'The question becomes numbers too, with the same model.',
       'The search finds the passages closest in meaning and in words, but only in the files Windows lets this person '
       'open.',
       'A second model, the reranker, re-reads the best thirty and keeps the best five.',
       'A small language model, the reader, writes the answer from those five passages and nothing else.',
       'The answer comes with the file and the page. Just before it is shown, Windows is asked once more, as the '
       'person, whether they may open it.',
       'Find the passages first, then write from them: that is RAG. All of it on one PC, with no cloud and no API keys.']
T1 = [1.6, 4.6, 7.8, 10.6, 14.6]                     # when each box arrives
T2 = [17.4, 20.0, 22.6, 26.6, 29.8, 33.0]
T_HOLD, FLOW_S = 37.0, 43.0
R1Y, R2Y, BH = 262, 566, 196
R1X = [60 + i * (312 + 60) for i in range(5)]
R2X = [60 + i * (258 + 50) for i in range(6)]


def flow_frame(t):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    a = ease(t, 0.0, 0.6)
    d.text((60, 36), 'How it works', font=font(56, 'bold'), fill=mix(INK, a))
    d.text((62, 112), "It's code: about 1,700 lines of Python, three small open models, one PC with one graphics card.",
           font=font(27), fill=mix(SOFT, a))
    d.text((60, 218), 'Once, and again whenever files change', font=font(25, 'semi'), fill=mix(ACCENT, ease(t, T1[0] - 0.4)))
    d.text((60, 522), 'Every time someone asks', font=font(25, 'semi'), fill=mix(ACCENT, ease(t, T2[0] - 0.4)))
    times = T1 + T2
    current = max([i for i, s in enumerate(times) if t >= s], default=-1) if t < T_HOLD else -1
    for i, (title, detail, mono) in enumerate(ROW1):
        if i:
            arrow(d, R1X[i - 1] + 312 + 6, R1Y + BH // 2, R1X[i] - 6, R1Y + BH // 2, ease(t, T1[i] - 0.5, 0.5), current == i)
        box(d, R1X[i], R1Y, 312, BH, title, detail, ease(t, T1[i]), current == i, mono)
    for i, (title, detail, mono) in enumerate(ROW2):
        if i:
            arrow(d, R2X[i - 1] + 258 + 6, R2Y + BH // 2, R2X[i] - 6, R2Y + BH // 2, ease(t, T2[i] - 0.5, 0.5), current == 5 + i)
        box(d, R2X[i], R2Y, 258, BH, title, detail, ease(t, T2[i]), current == 5 + i, mono)
    # the index feeds the search: down from the index, left above the second row, down into the search box
    p = ease(t, T2[2] - 0.6, 0.6)
    if p > 0:
        col = ACCENT if current == 7 else MUTE
        ix, sx, yb, ym = R1X[4] + 156, R2X[2] + 129, R1Y + BH + 6, R1Y + BH + 36
        pts = [(ix, yb), (ix, ym), (sx, ym), (sx, R2Y - 6)]
        lens = [abs(pts[k + 1][0] - pts[k][0]) + abs(pts[k + 1][1] - pts[k][1]) for k in range(3)]
        left = p * sum(lens)
        for k in range(3):
            if left <= 0:
                break
            f = min(1.0, left / lens[k])
            x2 = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * f
            y2 = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * f
            d.line([pts[k], (x2, y2)], fill=col, width=4)
            left -= lens[k]
        if p > 0.95:
            d.polygon([(sx, R2Y - 6), (sx - 9, R2Y - 20), (sx + 9, R2Y - 20)], fill=col)
    # at the end, a question travels the second row, again and again
    if t >= T_HOLD:
        ph = ((t - T_HOLD) % 2.6) / 2.6
        x = R2X[0] + 129 + (R2X[5] + 129 - R2X[0] - 129) * ph
        d.ellipse([x - 11, R2Y + BH + 22, x + 11, R2Y + BH + 44], fill=TEAL)
    k = current if current >= 0 else (len(SAY) - 1 if t >= T_HOLD else -1)
    if k >= 0:
        start = times[k] if k < len(times) else T_HOLD
        caption(d, SAY[k], ease(t, start, 0.35))
    else:
        caption(d, '', 0)
    return im


def flow(out):
    render(out, FLOW_S, flow_frame)
    return FLOW_S, ('How it works. ' + ' '.join(SAY))


# --- "And it's code" ------------------------------------------------------------------------------------------------
CODE = ["files, readable = lab_files()                # who may open what: Windows",
        "librarian = Searcher(str(INDEX), readable)   # words + meaning + reranker",
        "question = 'Where is the blueprint about speakers?'",
        "passages = librarian.search('yousef.nasser', question, 'where', 'rerank-bge', k=5)",
        "reply = answer(question, passages, 'gemma4:e4b-it-qat', 'where')",
        "print(reply['answer'], [c['file'] for c in reply['cited']])"]
OUT = ["E-301 Public Address and Paging Layout - Rev A.pdf is the blueprint that shows the layout for public",
       "address and paging speakers.  ['Projects\\PRJ-2052 Haifa Warehouse Fit-Out\\Drawings\\E-301 ...pdf']"]
C_LINE, C_START, CODE_S = 0.95, 1.4, 11.5


def code_tokens(line):
    """(text, colour) pieces: strings, the comment, function names and the rest."""
    body, _, comment = line.partition('#')
    out = []
    for piece in re.split(r"('[^']*')", body):
        if piece.startswith("'"):
            out.append((piece, (206, 145, 120)))
        else:
            for part in re.split(r'(\b[A-Za-z_]+(?=\())', piece):
                out.append((part, (220, 220, 170) if re.fullmatch(r'[A-Za-z_]+', part or '-') and part else (212, 212, 212)))
    if comment:
        out.append(('#' + comment, (106, 153, 85)))
    return out


def code_frame(t):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    a = ease(t, 0, 0.6)
    d.text((60, 36), "And it's code", font=font(56, 'bold'), fill=mix(INK, a))
    d.text((62, 112), 'The whole flow, called from a program of your own (examples/ask_from_code.py in the project):',
           font=font(27), fill=mix(SOFT, a))
    d.rounded_rectangle([110, 190, W - 110, 640], radius=16, fill=mix((13, 17, 28), a), outline=mix(EDGE, a), width=2)
    for k, c in enumerate([(248, 113, 113), (250, 204, 21), (74, 222, 128)]):
        d.ellipse([136 + k * 30, 210, 152 + k * 30, 226], fill=mix(c, a))
    d.text((240, 205), 'ask_from_code.py', font=font(22, 'mono'), fill=mix(MUTE, a))
    mono = font(27, 'mono')
    cw = d.textlength('M', font=mono)
    for i, line in enumerate(CODE):
        shown = int(len(line) * ease(t, C_START + i * C_LINE, C_LINE * 0.9))
        if shown <= 0:
            continue
        x, y, left = 140, 262 + i * 58, shown
        for text, col in code_tokens(line):
            if left <= 0:
                break
            piece = text[:left]
            d.text((x, y), piece, font=mono, fill=col)
            x += cw * len(piece)
            left -= len(piece)
    t_out = C_START + len(CODE) * C_LINE + 0.4
    if t >= t_out:
        o = ease(t, t_out, 0.5)
        d.text((112, 668), '> python examples\\ask_from_code.py', font=font(24, 'mono'), fill=mix(MUTE, o))
        for i, line in enumerate(OUT):
            d.text((112, 712 + i * 36), line, font=font(24, 'mono'), fill=mix(GREEN, o))
    caption(d, 'About 1,700 lines of Python for the engine. Three small open models (bge-m3 for the embeddings, a '
               'reranker, Gemma 4 as the reader), all running on this PC.', ease(t, t_out + 0.6, 0.5))
    return im


def code(out):
    render(out, CODE_S, code_frame)
    return CODE_S, ("And it's code: the whole flow, called from a program of your own. About 1,700 lines of Python for the "
                    'engine, three small open models, all running on this PC.')


# --- "What is RAG?" -------------------------------------------------------------------------------------------------
RAG = [('Retrieval', 'the librarian', 'finds the passages that answer the question, only in files you may open'),
       ('Augmented', 'the prompt', 'those passages are put in front of the model, with the question'),
       ('Generation', 'the reader', 'a language model writes the answer from them, and says where each part came from')]
TR = [1.8, 4.8, 7.8]
T_NO, T_YES, T_END, RAG_S = 11.2, 14.4, 17.6, 23.0


def rag_frame(t):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    a = ease(t, 0, 0.6)
    d.text((60, 36), 'What is RAG?', font=font(56, 'bold'), fill=mix(INK, a))
    d.text((62, 112), 'Retrieval-Augmented Generation: the idea under Ask Contoso.', font=font(30, 'semi'), fill=mix(ACCENT, a))
    bw, gap, y0, bh = 520, 70, 210, 250
    x0 = (W - 3 * bw - 2 * gap) // 2                 # the row, centred
    xs = [x0 + i * (bw + gap) for i in range(3)]
    cur = max([i for i, s in enumerate(TR) if t >= s], default=-1) if t < T_NO else -1
    for i, (title, who, what) in enumerate(RAG):
        if i:
            arrow(d, xs[i - 1] + bw + 8, y0 + bh // 2, xs[i] - 8, y0 + bh // 2, ease(t, TR[i] - 0.5, 0.5), cur == i)
        b = ease(t, TR[i])
        if b <= 0:
            continue
        y = y0 + int((1 - b) * 18)
        d.rounded_rectangle([xs[i], y, xs[i] + bw, y + bh], radius=20, fill=mix(BOX, b), outline=mix(ACCENT if cur == i else EDGE, b),
                            width=3 if cur == i else 2)
        d.text((xs[i] + 24, y + 20), title[0], font=font(64, 'bold'), fill=mix(ACCENT, b))
        d.text((xs[i] + 24 + d.textlength(title[0], font=font(64, 'bold')), y + 44), title[1:], font=font(36, 'bold'), fill=mix(INK, b))
        d.text((xs[i] + 24, y + 104), who, font=font(26, 'semi'), fill=mix(TEAL, b))
        text_block(d, xs[i] + 24, y + 146, what, font(24), mix(SOFT, b), bw - 48)
    n = ease(t, T_NO)
    if n > 0:
        d.text((60, 520), 'Without RAG', font=font(30, 'bold'), fill=mix(RED, n))
        text_block(d, 290, 524, "a language model answers from memory. It doesn't know your company's files, and it can "
                                'make things up.', font(28), mix(SOFT, n), W - 350)
    y_ = ease(t, T_YES)
    if y_ > 0:
        d.text((60, 640), 'With RAG', font=font(30, 'bold'), fill=mix(GREEN, y_))
        text_block(d, 290, 644, 'it answers from your files, only the ones you may open, and shows you the file and the '
                                'page.', font(28), mix(SOFT, y_), W - 350)
    caption(d, 'The model writes, but only from what the search found. The search is where the permissions live.',
            ease(t, T_END, 0.5))
    return im


def rag(out):
    render(out, RAG_S, rag_frame)
    return RAG_S, ('What is RAG? Retrieval-Augmented Generation. Retrieval: the librarian finds the passages, only in files you '
                   'may open. Augmented: they are put in front of the model with the question. Generation: the reader writes '
                   'the answer from them and says where each part came from. Without RAG a model answers from memory and can '
                   'make things up; with RAG it answers from your files and shows the source.')


if __name__ == '__main__':
    if sys.argv[1:] == ['preview']:
        out = Path(__file__).resolve().parent / 'media' / 'preview'
        out.mkdir(parents=True, exist_ok=True)
        for name, fn, moments in (('flow', flow_frame, (12.0, 24.0, 40.0)), ('code', code_frame, (5.0, 11.0)),
                                  ('rag', rag_frame, (9.0, 21.0))):
            for m in moments:
                fn(m).save(out / f'{name}-{m:04.1f}.png')
        print('previews in', out)
