# -*- coding: utf-8 -*-
"""Cuts the "search bar" footage (demo/film-explorer.ps1: CLIENT1's and CLIENT3's own recordings, and the step logs
their drivers wrote with the PCs' own clocks) into:
    explorer-showcase.mp4      1920x1080, about 50 s: Explorer's search by name finding nothing, the same box in the
                               Ask Contoso location finding the scan, the scan opened, Lina's "No items match", Lina
                               finding what is hers
    linkedin-explorer-30s.mp4  1080x1080, 30 s, captions for muted autoplay
    explorer-check/*.png       one frame per segment, to look at
Explorer's search box cannot be widened, so the film zooms in on it (about 2.5 times) while the words go in, and
pulls back to the whole window when Enter is pressed. Every moment comes from the step logs (the PC's clock, the same
clock that stamps its recording), calibrated on the first typed letter; the search times are the file server's own log.

    python demo/edit-explorer.py [--film <cache>\\film-explorer] [--only wide|square]"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from fileask.config import CACHE  # noqa: E402
from explainer import ACCENT, BG, FF, GREEN, INK, MUTE, RED, SOFT, TEAL, ease, font, lines_of, mix  # noqa: E402
from linkedin import Clip, gray  # noqa: E402
from edit import srt_time  # noqa: E402
from diagram import how_card  # noqa: E402
from howsteps import step_items  # noqa: E402

FPS = 30
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', '-an']
YOUSEF, LINA = (47, 91, 234), (180, 35, 122)
PEOPLE = {'CL': ('Yousef Nasser', 'Project Manager · CLIENT1', YOUSEF), 'CL3': ('Lina Saleh', 'Marketing Intern · CLIENT3', LINA)}
# who may open what, from the file server's own permission check (whoami, the journey traces): the count, and the share the Drawings are on
ACCESS = {'CL': dict(initials='YN', pc='his own PC', drawings=True, files=(213, 503), line='May open the Drawings: the Projects share is his to read.'),
          'CL3': dict(initials='LS', pc='her own PC', drawings=False, files=(146, 503), line='May not open the Drawings: no access to the Projects share.')}
MEDIA = HERE / 'media'
WIDE, SQUARE = (1920, 1080), (1080, 1080)
SCREEN_WIDE = (40, 52, 1280, 976)                      # the PC's screen (1280x976, its taskbar cut), 1:1
SCREEN_SQ = (40, 268, 1000, 762)
FULL = (0, 0, 1280, 976)
BOX_ZOOM = (800, 0, 1280, 366)                         # Explorer's search box, in a maximized window: the top-right corner
SEARCH_CROP = '300:36:962:40'                          # the box's text line, for the calibration
PULL = 0.7                                             # seconds, the pull-back from the box to the whole window
HOOK = 'Sorry, Microsoft, I hacked your search bar.'


class Steps:
    """One PC's step log, in seconds into its own recording, calibrated on the first letter typed into the search box."""

    def __init__(self, film, role, user, cal_scene):
        tl = json.loads((film / 'timeline.json').read_text(encoding='utf-8-sig'))
        self.role, self.ts, self.user = role, film / 'raw' / f'{role}.ts', user
        self.first = tl['recordings'][role]['first_frame_unix']
        rows = [json.loads(l) for l in (film / f'steps-{role}-1.jsonl').read_text(encoding='utf-8-sig').splitlines() if l.strip()]
        self.scenes, cur = {}, None
        for r in rows:
            if r['step'] == 'note' and r['detail'].startswith('scene '):
                cur = r['detail'].split(' ', 1)[1].strip()
                self.scenes[cur] = []
            elif cur:
                self.scenes[cur].append(r)
        self.fix = 0.0
        self.fix = self.calibrate(cal_scene)
        p = film / 'agent-log.jsonl'
        self.searches = [json.loads(l) for l in p.read_text(encoding='utf-8-sig').splitlines() if '"search"' in l] if p.exists() else []

    def at(self, scene, step, nth=0):
        rs = [r for r in self.scenes[scene] if r['step'] == step]
        return rs[nth]['t'] - self.first + self.fix

    def query(self, scene, nth=0):
        return [r for r in self.scenes[scene] if r['step'] == 'search'][nth]['detail']

    @staticmethod
    def typing_s(query):
        """How long the driver takes to type it (55 ms a letter, 110 a space), after F3 and Ctrl+A (0.85 s)."""
        return 0.85 + sum(0.110 if c == ' ' else 0.055 for c in query)

    def enter(self, scene, nth=0):
        return self.at(scene, 'search', nth) + self.typing_s(self.query(scene, nth)) + 0.5

    def calibrate(self, scene):
        t_s = self.at(scene, 'search')
        fr = gray(self.ts, t_s - 2.0, 6.0, SEARCH_CROP, size=(300, 36))
        dr = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
        tr = t_s - 2.0 + (np.arange(len(dr)) + 1) / 15.0
        seen = dr > 0.4                                # typing changes the box on nearly every frame; a focus change is one spike
        run = np.array([seen[i:i + 8].sum() >= 5 for i in range(len(seen))])
        if not run.any():
            print(f'{self.role}: no typing seen in the search box; the log\'s clock is used as it is')
            return 0.0
        fix = float(tr[np.argmax(run)]) - 0.85 - t_s
        print(f'{self.role}: recording runs {fix:+.2f} s against the step log')
        return fix

    def server_s(self, query):
        """What the file server took for this person's search, from its own log (the last time)."""
        for a in reversed(self.searches):
            if a.get('user', '').lower().endswith(self.user) and a.get('query') == query:
                return float(a.get('s', 0))
        return None


# --- drawing ----------------------------------------------------------------------------------------------------------------
def text(d, xy, s, size, weight='regular', fill=INK, anchor=None):
    d.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor)


def wrap(d, x, y, s, size, fill, width, weight='regular', gap=1.3):
    for ln in lines_of(d, s, font(size, weight), width):
        d.text((x, y), ln, font=font(size, weight), fill=fill)
        y += int(size * gap)
    return y


def pill(d, x, y, s, size, bg, fg, anchor='l'):
    w = d.textlength(s, font=font(size, 'semi'))
    if anchor == 'r':
        x -= w + 32
    d.rounded_rectangle([x, y, x + w + 32, y + size + 20], radius=(size + 20) // 2, fill=bg)
    d.text((x + 16, y + 8), s, font=font(size, 'semi'), fill=fg)


def place(im, frame, area, border, box):
    x, y, w, h = area
    d = ImageDraw.Draw(im)
    if border is not None:
        d.rectangle([x - 4, y - 4, x + w + 3, y + h + 3], fill=border)
    if frame is not None:
        x0, y0, x1, y1 = box
        part = frame.crop((int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))))
        im.paste(part if part.size == (w, h) else part.resize((w, h), Image.LANCZOS), (x, y))


def box_at(seg, tau):
    """The crop to show at tau: the search box, then the pull-back to the whole window."""
    if seg.get('fixed_box'):                           # a held frame with its own push in (the scan opened)
        return seg['fixed_box']
    full, box = seg.get('full', FULL), seg.get('box', BOX_ZOOM)
    z = seg.get('zoom')
    if z is None:
        return full
    t_pull = z
    if tau < 0:                                        # the hold before the scene: the whole window, then the zoom in to the box
        p = ease(tau, -PULL, PULL)
        return tuple(full[i] + (box[i] - full[i]) * p for i in range(4))
    if tau <= t_pull:
        return box
    p = ease(tau, t_pull, PULL)
    return tuple(box[i] + (full[i] - box[i]) * p for i in range(4))


def wide_frame(frame, seg, tau):
    im = Image.new('RGB', WIDE, BG)
    d = ImageDraw.Draw(im)
    name, role, col = PEOPLE[seg['role']]
    place(im, frame, SCREEN_WIDE, col, box_at(seg, tau))
    x = SCREEN_WIDE[0] + SCREEN_WIDE[2] + 44
    w = WIDE[0] - x - 40
    people_strip(d, x, 56, w, seg['role'])
    y = wrap(d, x, 200, seg['title'], 40, INK, w, 'bold')
    wrap(d, x, y + 16, seg['caption'], 27, SOFT, w)
    if seg.get('badge'):
        pill(d, x, WIDE[1] - 120, seg['badge'], 26, (30, 41, 59), INK)
    text(d, (x, WIDE[1] - 52), "Filmed inside the PC. Real time; the search times are the file server's own log.", 18, 'regular', MUTE)
    return im


def square_frame(frame, seg, tau):
    im = Image.new('RGB', SQUARE, BG)
    d = ImageDraw.Draw(im)
    name, role, col = PEOPLE[seg['role']]
    lines = lines_of(d, seg['headline'], font(54, 'bold'), SQUARE[0] - 100)[:3]
    y = 40 + (200 - len(lines) * 66) // 2
    for ln in lines:
        d.text((50, y), ln, font=font(54, 'bold'), fill=INK)
        y += 66
    place(im, frame, SCREEN_SQ, col, box_at(seg, tau))
    pill(d, SCREEN_SQ[0] + 20, SCREEN_SQ[1] + 20, name.split()[0] + ' · ' + role, 22, mix(col, 0.9, (15, 23, 42)), (255, 255, 255))
    if seg.get('badge'):
        pill(d, SCREEN_SQ[0] + SCREEN_SQ[2] - 20, SCREEN_SQ[1] + SCREEN_SQ[3] - 84, seg['badge'], 30, (15, 23, 42), (255, 255, 255), 'r')
    text(d, (SQUARE[0] // 2, SCREEN_SQ[1] + SCREEN_SQ[3] + 22), "Filmed inside the PC. Real time; the search time is the file server's own log.", 19, 'regular', MUTE, 'mm')
    return im


def grab(ts, t):
    """One frame of a recording (the PC's screen without its taskbar)."""
    p = subprocess.run([FF, '-hide_banner', '-loglevel', 'error', '-ss', f'{max(0.0, t):.3f}', '-i', str(ts), '-frames:v', '1',
                        '-vf', 'crop=1280:976:0:0', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True)
    return Image.frombytes('RGB', (1280, 976), p.stdout[:1280 * 976 * 3])


PDF_FOCUS = (100, 160, 880, 755)                       # the drawing itself in Edge's PDF viewer (1280:976 aspect), for the push in
# the story cut: the screen fills a 16:9 frame, so its crops are 16:9 (the top 720 lines of the 976; the bottom is empty anyway)
STORY_AREA = (0, 0, 1920, 1080)
FULL16 = (0, 0, 1280, 720)
BOX16 = (640, 0, 1280, 360)                            # the search box, three times
PDF16 = (60, 150, 1020, 690)                           # the drawing, pushed in on
LINA_CROP = (600, 30, 1275, 175)                       # her search box with the words, and Explorer's "No items match your search."
TYPED_CROP = (955, 36, 1270, 76)                       # Explorer's search box with the words, maximized window
FOUND_CROP = (205, 134, 705, 214)                      # the first result: its name, a line of its text, its path


def callout_frame(size, tau, frame, role, typed, found):
    """The feature, held still: what was typed against what was found, magnified, over the frozen screen."""
    im = Image.new('RGB', size, BG)
    d = ImageDraw.Draw(im)
    name, role_s, col = PEOPLE[role]
    area = SCREEN_WIDE if size == WIDE else SCREEN_SQ
    dim = Image.blend(frame, Image.new('RGB', frame.size, BG), 0.62)
    place(im, dim, area, col, FULL)
    ax, ay, aw, ah = area
    w = min(840, aw - 80)
    x = ax + (aw - w) // 2
    y = ay + int(ah * 0.14)
    rows = [('You typed', typed, TYPED_CROP, 0.3, INK), ('It found', found, FOUND_CROP, 1.4, TEAL)]
    for k, (label, crop_im, crop, t0, lab_col) in enumerate(rows):
        a = ease(tau, t0, 0.5)
        if a <= 0:
            continue
        cw, ch = crop[2] - crop[0], crop[3] - crop[1]
        h = int(w * ch / cw)
        text(d, (x, y), label, 26, 'bold', mix(lab_col, a))
        y += 40
        inset = crop_im.resize((w, h), Image.LANCZOS)
        im.paste(Image.blend(Image.new('RGB', (w, h), BG), inset, a), (x, y))
        d.rectangle([x - 3, y - 3, x + w + 2, y + h + 2], outline=mix(ACCENT if k == 0 else TEAL, a), width=3)
        y += h + 22
        if k == 0:
            b = ease(tau, 1.0, 0.4)
            d.polygon([(x + w // 2 - 16, y - 8), (x + w // 2 + 16, y - 8), (x + w // 2, y + 12)], fill=mix(SOFT, b))
            y += 28
    c = ease(tau, 2.4, 0.5)
    yy = y + 4
    for ln in lines_of(d, 'Its name says nothing. What’s drawn inside it does.', font(30, 'bold'), w):
        text(d, (x, yy), ln, 30, 'bold', mix(INK, c))
        yy += 40
    if size == WIDE:
        px = SCREEN_WIDE[0] + SCREEN_WIDE[2] + 44
        pw = WIDE[0] - px - 40
        people_strip(d, px, 56, pw, role)
        yy = wrap(d, px, 200, 'Found by meaning, not by name', 40, INK, pw, 'bold')
        wrap(d, px, yy + 16, 'The words typed were "CCTV camera layout". The file is called Scan_0042.pdf: a scanned drawing, no words in its name, '
                             'none in the file either. A small vision model read what is drawn on it, once, when the index was built.', 27, SOFT, pw)
        text(d, (px, WIDE[1] - 52), "Filmed inside the PC. Real time; the search times are the file server's own log.", 18, 'regular', MUTE)
    else:
        lines = lines_of(d, 'You typed "CCTV camera layout". It found Scan_0042.pdf.', font(54, 'bold'), SQUARE[0] - 100)[:3]
        ty = 40 + (200 - len(lines) * 66) // 2
        for ln in lines:
            d.text((50, ty), ln, font=font(54, 'bold'), fill=INK)
            ty += 66
        pill(d, SCREEN_SQ[0] + 20, SCREEN_SQ[1] + 20, name.split()[0] + ' · ' + role_s, 22, mix(col, 0.9, (15, 23, 42)), (255, 255, 255))
    return im


def story_band(im, s, a):
    """One line of the story, big, on the picture: a dark band near the bottom, the film's accent at its edge."""
    layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font(58, 'bold')
    rows = lines_of(d, s, f, 1500)
    tw = max(d.textlength(r, font=f) for r in rows)
    pw, ph = int(tw + 100), len(rows) * 74 + 44
    x0, y0 = (WIDE[0] - pw) // 2, 1000 - ph
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=18, fill=BG + (int(224 * a),))
    d.rectangle([x0, y0 + 18, x0 + 8, y0 + ph - 18], fill=ACCENT + (int(255 * a),))
    y = y0 + 22
    for r in rows:
        d.text((x0 + 50, y), r, font=f, fill=INK + (int(255 * a),))
        y += 74
    return Image.alpha_composite(im.convert('RGBA'), layer).convert('RGB')


def who_tag(d, role):
    name, role_s, col = PEOPLE[role]
    pill(d, 40, WIDE[1] - 70, f"{name} · {role_s.split(' · ')[0]} · {ACCESS[role]['pc']}", 26, mix(col, 0.92, (15, 23, 42)), (255, 255, 255))


def story_frame(frame, seg, tau):
    """The story cut: the screen fills the frame, who is on it in a small tag, the story in big lines on the picture."""
    im = Image.new('RGB', WIDE, BG)
    place(im, frame, STORY_AREA, None, box_at(seg, tau))
    d = ImageDraw.Draw(im)
    who_tag(d, seg['role'])
    z = seg.get('zoom')
    if seg.get('badge') and z is not None and tau > z + PULL + 0.2:
        pill(d, WIDE[0] - 40, WIDE[1] - 72, seg['badge'], 28, (15, 23, 42), (255, 255, 255), 'r')
    u = tau + seg.get('hold', 0.0)
    for t0, t1, s in seg.get('lines', ()):
        a = min(ease(u, t0, 0.3), 1 - ease(u, t1 - 0.3, 0.3))
        if a > 0:
            im = story_band(im, s, a)
    return im


def story_callout(tau, frame, role, typed, found):
    """The found beat for the story cut: the dimmed screen full frame, the two crops magnified, the point in one line."""
    im = Image.new('RGB', WIDE, BG)
    dim = Image.blend(frame, Image.new('RGB', frame.size, BG), 0.72)
    place(im, dim, STORY_AREA, None, FULL16)
    d = ImageDraw.Draw(im)
    who_tag(d, role)
    text(d, (WIDE[0] // 2, 110), 'Found by meaning, not by name', 46, 'bold', mix(INK, ease(tau, 0.1, 0.4)), 'mm')
    w = 1100
    x = (WIDE[0] - w) // 2
    y = 170
    rows = [('You typed', typed, TYPED_CROP, 0.5, INK), ('It found', found, FOUND_CROP, 1.6, TEAL)]
    for k, (label, crop_im, crop, t0, lab_col) in enumerate(rows):
        a = ease(tau, t0, 0.5)
        if a <= 0:
            continue
        cw, ch = crop[2] - crop[0], crop[3] - crop[1]
        h = int(w * ch / cw)
        text(d, (x, y), label, 32, 'bold', mix(lab_col, a))
        y += 48
        inset = crop_im.resize((w, h), Image.LANCZOS)
        im.paste(Image.blend(Image.new('RGB', (w, h), BG), inset, a), (x, y))
        d.rectangle([x - 3, y - 3, x + w + 2, y + h + 2], outline=mix(ACCENT if k == 0 else TEAL, a), width=3)
        y += h + 26
        if k == 0:
            b = ease(tau, 1.2, 0.4)
            d.polygon([(x + w // 2 - 18, y - 10), (x + w // 2 + 18, y - 10), (x + w // 2, y + 12)], fill=mix(SOFT, b))
            y += 30
    c = ease(tau, 2.8, 0.5)
    if c > 0:
        im = story_band(im, 'Its name says nothing. What’s drawn inside it does.', c)
    return im


def mark(d, x, y, ok, a=1.0, r=13):
    """A check or a cross in a circle: may open, may not."""
    col = mix(GREEN if ok else RED, a)
    d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    ink = mix((255, 255, 255), a, col)
    k = r / 13.0
    if ok:
        d.line([(x - 6 * k, y), (x - 2 * k, y + 5 * k), (x + 7 * k, y - 5 * k)], fill=ink, width=max(3, int(3 * k)))
    else:
        d.line([(x - 5 * k, y - 5 * k), (x + 5 * k, y + 5 * k)], fill=ink, width=max(3, int(3 * k)))
        d.line([(x - 5 * k, y + 5 * k), (x + 5 * k, y - 5 * k)], fill=ink, width=max(3, int(3 * k)))


def people_strip(d, x, y, w, active, a=1.0, gap=68):
    """The two people: the one on the screen lit, the other faint, each with whether the Drawings are theirs to open."""
    for i, role in enumerate(('CL', 'CL3')):
        name, role_s, col = PEOPLE[role]
        acc = ACCESS[role]
        on = a * (1.0 if role == active else 0.32)
        yy = y + i * gap
        d.ellipse([x, yy, x + 40, yy + 40], fill=mix(col, on))
        text(d, (x + 20, yy + 20), acc['initials'], 16, 'bold', mix((255, 255, 255), on, mix(col, on)), 'mm')
        text(d, (x + 54, yy - 2), name, 24, 'bold', mix(INK, on))
        text(d, (x + 54, yy + 27), role_s.split(' · ')[0] + ' · ' + acc['pc'], 17, 'regular', mix(MUTE, on))
        label = 'Drawings'
        tw = d.textlength(label, font=font(18, 'semi'))
        tx = x + w - 10 - tw
        text(d, (tx, yy + 9), label, 18, 'semi', mix(INK if acc['drawings'] else MUTE, on))
        mark(d, int(tx - 24), yy + 20, acc['drawings'], on)


def person_card(size, tau, role, headline):
    """Who is on the screen next, and what they may open: the switch between people, said plainly before their scene."""
    im = Image.new('RGB', size, BG)
    d = ImageDraw.Draw(im)
    name, role_s, col = PEOPLE[role]
    acc = ACCESS[role]
    a = ease(tau, 0.1, 0.4)
    cx, cy, r = 300, 440, 120
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=mix(col, a))
    text(d, (cx, cy), acc['initials'], 92, 'bold', mix((255, 255, 255), a, mix(col, a)), 'mm')
    x = 500
    job, pc = role_s.split(' · ')
    text(d, (x, 320), name, 76, 'bold', mix(INK, a))
    text(d, (x + 2, 420), f'{job}, on {acc["pc"]} ({pc})', 34, 'regular', mix(SOFT, a))
    b = ease(tau, 0.5, 0.4)
    mark(d, x + 22, 520, acc['drawings'], b, 20)
    text(d, (x + 58, 498), acc['line'], 34, 'semi', mix(GREEN if acc['drawings'] else RED, b))
    n, of = acc['files']
    text(d, (x + 58, 552), f'Windows lets {"him" if acc["pc"].startswith("his") else "her"} open {n} of the {of} files on the server.', 27, 'regular', mix(MUTE, b))
    c = ease(tau, 0.9, 0.5)
    wrap(d, 160, 690, headline, 52, mix(INK, c), size[0] - 320, 'bold', 1.2)
    people_strip(d, 160, 900, 520, role, ease(tau, 1.2, 0.4))
    return im


def intro_overlay(frame, seg, u, hold):
    """The hold before a scene: rings on the screen around what matters. They fade before the zoom in."""
    a = min(ease(u, 0.1, 0.3), 1 - ease(u, hold - PULL - 0.3, 0.3))
    if a <= 0 or not seg.get('rings'):
        return frame
    layer = Image.new('RGBA', frame.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for box in seg['rings']:
        d.rounded_rectangle(box, radius=8, outline=ACCENT + (int(255 * a),), width=4)
    return Image.alpha_composite(frame.convert('RGBA'), layer).convert('RGB')


def still_frames(stills):
    """The frames of a shot built from held pictures: each held for its seconds, its crop pushed from one box to the other."""
    for im, secs, (b0, b1) in stills:
        for j in range(int(round(secs * FPS))):
            p = ease(j / FPS, 0.2, max(0.1, secs - 0.4)) if b0 != b1 else 0.0
            yield im, tuple(b0[k] + (b1[k] - b0[k]) * p for k in range(4))


def label_overlay(im, seg, u, hold, area):
    """Where we are, said on the picture: a label in the window's empty corner, through the hold and into the first second."""
    a = min(ease(u, 0.1, 0.3), 1 - ease(u, hold + 0.6, 0.35))
    if a <= 0 or not seg.get('intro'):
        return im
    title, sub = seg['intro']
    layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f1, f2 = font(28, 'bold'), font(21, 'regular')
    lw = int(max(d.textlength(title, font=f1), d.textlength(sub, font=f2)) + 52)
    lx, ly = area[0] + 30, area[1] + area[3] - 152
    d.rounded_rectangle([lx, ly, lx + lw, ly + 104], radius=14, fill=BG + (int(240 * a),))
    d.rectangle([lx, ly + 18, lx + 6, ly + 86], fill=ACCENT + (int(255 * a),))
    d.text((lx + 28, ly + 18), title, font=f1, fill=INK + (int(255 * a),))
    d.text((lx + 28, ly + 60), sub, font=f2, fill=SOFT + (int(255 * a),))
    return Image.alpha_composite(im.convert('RGBA'), layer).convert('RGB')


def card_frame(size, title, sub, foot, tau, big=84):
    im = Image.new('RGB', size, BG)
    d = ImageDraw.Draw(im)
    a = ease(tau, 0.1, 0.5)
    y0 = size[1] // 2 - 120
    d.rectangle([60, y0 + 12, 72, y0 + 100], fill=mix(ACCENT, a))
    y = wrap(d, 100, y0, title, big, mix(INK, a), size[0] - 180, 'bold', 1.15)
    b = ease(tau, 0.5, 0.5)
    wrap(d, 102, y + 24, sub, 36 if size == WIDE else 34, mix(SOFT, b), size[0] - 200)
    if foot:
        text(d, (102, size[1] - 110), foot, 24, 'regular', mix(MUTE, ease(tau, 0.8, 0.5)))
    return im


def bullets_frame(size, title, rows, tau):
    im = Image.new('RGB', size, BG)
    d = ImageDraw.Draw(im)
    text(d, (60, 120), title, 34, 'semi', mix(TEAL, ease(tau, 0.0, 0.4)))
    y = 220
    for i, r in enumerate(rows):
        a = ease(tau, 0.2 + i * 0.5, 0.4)
        d.ellipse([62, y + 16, 86, y + 40], fill=mix(ACCENT, a))
        for ln in lines_of(d, r, font(44, 'semi'), size[0] - 200):
            text(d, (112, y), ln, 44, 'semi', mix(INK, a))
            y += 58
        y += 40
    return im


# --- the cuts -----------------------------------------------------------------------------------------------------------------
def plan(film):
    y = Steps(film, 'CL', 'yousef.nasser', 'old-search')
    l = Steps(film, 'CL3', 'lina.saleh', 'connector')
    s_scan = y.server_s(y.query('connector'))
    s_hers = l.server_s(l.query('hers'))
    print(f'on the file server: the scan {s_scan} s, business class {s_hers} s')
    secs = lambda s: f'{s:.1f} s' if s else 'well under a second'
    S = []

    def seg(name, role, start, dur, title, caption, headline, zoom=None, badge='', **more):
        S.append(dict(name=name, role=role, start=start, dur=dur, speed=1.0, title=title, caption=caption, headline=headline, zoom=zoom, badge=badge, **more))

    # rings (frame coordinates, the maximized window) and labels for the hold before a scene, in the long cut
    ADDRESS, BOX, HEADER = (205, 38, 880, 74), (958, 38, 1266, 74), (178, 134, 700, 216)
    t = y.at('old-search', 'search')
    seg('old-search', 'CL', t - 0.6, 8.0, "Explorer's search, by name: nothing",
        'Yousef looks for the CCTV drawing in the Drawings folder. The file is a scan called Scan_0042, so Windows finds nothing.',
        'Search the file server by name? Nothing.', zoom=y.enter('old-search') + 0.3 - (t - 0.6),
        rings=[ADDRESS, BOX], intro=('Explorer’s own search, in the Drawings folder', 'The file server: \\\\fs1\\Projects\\PRJ-2052 Haifa Warehouse Fit-Out\\Drawings'))
    t = y.at('connector', 'search')
    seg('connector', 'CL', t - 1.4, 8.6, 'The same box, by meaning',
        f'The Ask Contoso location in Explorer is a Windows search connector. Type the same words into the same box: '
        f'the scanned drawing comes back as a file, in {secs(s_scan)} on the server.',
        'Same box, now by meaning: the scanned drawing, as a file.', zoom=y.enter('connector') + 0.3 - (t - 1.4),
        badge=f'{s_scan:.1f} s on the server' if s_scan else '',
        rings=[HEADER, BOX], intro=('The Ask Contoso location: a Windows search connector', 'The same search box. The words now go to the file server’s search.'))
    # the feature, held still: the frame with the result, and the two crops magnified
    t_found = y.enter('connector') + 3.2
    frame = grab(film / 'raw' / 'CL.ts', t_found)
    S.append(dict(name='found', role='CL', kind='callout', frame=frame, typed=frame.crop(TYPED_CROP), found=frame.crop(FOUND_CROP),
                  caption='You typed "CCTV camera layout". It found Scan_0042.pdf: a scanned drawing, no words in its name, none in the file either. '
                          'A small vision model read what is drawn on it when the index was built.',
                  headline='You typed "CCTV camera layout". It found Scan_0042.pdf.'))
    t = y.at('open', 'open-first')
    seg('open', 'CL', t - 0.6, 5.5, 'A real file', 'Double-click, and the scan opens: the camera layout, with no words in it that a name search could find.',
        'A real file. It opens.')
    # The recorder in the PC stalled for almost four seconds while Edge drew the PDF (a gap in the recording's own timestamps), so
    # the live footage holds an empty viewer and shows the drawing only at the end. The long cut builds the shot from two held
    # frames instead: the result, then the drawn PDF with a slow push in to the drawing itself.
    S[-1]['open_stills'] = [(grab(film / 'raw' / 'CL.ts', t + 0.5), 0.5, (FULL, FULL)),
                            (grab(film / 'raw' / 'CL.ts', t + 6.5), 5.0, (FULL, PDF_FOCUS))]
    t = l.at('connector', 'search')
    seg('lina', 'CL3', t - 0.8, 8.5, 'Only what you may open',
        'Lina, an intern, types the same words. Explorer’s own answer: "No items match your search." The drawing is not hers to see.',
        'The intern searches the same: nothing. Only the files you may open.', zoom=l.enter('connector') + 0.3 - (t - 0.8),
        rings=[HEADER], intro=('Lina’s PC: the same Ask Contoso location', 'She types the same words. The file server checks what she may open.'))
    t = l.at('hers', 'search')
    seg('hers', 'CL3', t - 0.4, 8.0, 'She finds what is hers',
        f'"business class": the travel policy, from the files she may open, in {secs(s_hers)} on the server.',
        'She finds what’s hers.', zoom=l.enter('hers') + 0.3 - (t - 0.4), badge=f'{s_hers:.1f} s on the server' if s_hers else '',
        rings=[BOX], intro=('Now something she may open', 'She types "business class".'))
    # the pieces the step-by-step "how it works" (demo/howsteps.py) is drawn from
    lf = grab(film / 'raw' / 'CL3.ts', l.enter('connector') + 2.5)
    S.append(dict(name='assets', role='CL3', kind='assets', typed=frame.crop(TYPED_CROP), found=frame.crop(FOUND_CROP), s_scan=s_scan,
                  lina=lf.crop(LINA_CROP), lina_box=lf.crop((955, 36, 1270, 76)), lina_msg=lf.crop((628, 134, 812, 168))))
    return S


def render(path, size, items):
    """items: ('card', seconds, draw(tau)) or ('clip', seg, compose). Returns the captions for the .srt and a still per item."""
    p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{size[0]}x{size[1]}',
                          '-r', str(FPS), '-i', '-'] + ENC + [str(path)], stdin=subprocess.PIPE)
    srt, t0, stills_out = [], 0.0, []
    for kind, a, b in items:
        if kind == 'callout':                      # a held frame with the feature marked: drawn like a card, captioned like a clip
            dur, (seg, draw) = a, b
            caption = seg['caption'] if size == WIDE else seg['headline']
            n = int(round(dur * FPS))
            for i in range(n):
                im = draw(i / FPS)
                fade = min(ease(i / FPS, 0, 0.2), 1 - ease(i / FPS, dur - 0.2, 0.2))
                if fade < 1:
                    im = Image.blend(Image.new('RGB', size, BG), im, max(0.0, fade))
                p.stdin.write(im.tobytes())
                if i == int(n * 0.85):
                    stills_out.append(im)
        elif kind == 'card':
            dur, draw, caption = a, b, None
            n = int(round(dur * FPS))
            for i in range(n):
                im = draw(i / FPS)
                fade = min(ease(i / FPS, 0, 0.2), 1 - ease(i / FPS, dur - 0.2, 0.2))
                if fade < 1:
                    im = Image.blend(Image.new('RGB', size, BG), im, max(0.0, fade))
                p.stdin.write(im.tobytes())
                if i == int(n * 0.7):
                    stills_out.append(im)
        else:
            seg, compose = a, b
            hold = seg.get('hold', 0.0)                # the whole window held still first, rings and a label, then the zoom in
            stills = seg.get('stills')                 # held frames instead of the recording: [(frame, seconds, (box from, box to))]
            live = sum(s[1] for s in stills) if stills else seg['dur'] / seg['speed']
            dur = hold + live
            clip = None if stills else Clip(seg['ts'], seg['start'], live, seg['speed'])
            frames = still_frames(stills) if stills else None
            n_hold, n = int(round(hold * FPS)), int(round(dur * FPS))
            first = grab(seg['ts'], seg['start']) if n_hold else None
            area = SCREEN_WIDE if size == WIDE else SCREEN_SQ
            caption = seg['caption'] if size == WIDE else seg['headline']
            last = None
            for i in range(n):
                if i < n_hold:
                    im = compose(intro_overlay(first, seg, i / FPS, hold), seg, i / FPS - hold)
                elif stills:
                    last = next(frames, last)
                    fr, seg['fixed_box'] = last
                    im = compose(fr, seg, (i - n_hold) / FPS)
                else:
                    im = compose(clip.next(), seg, (i - n_hold) / FPS)
                if n_hold:
                    im = label_overlay(im, seg, i / FPS, hold, area)
                fade = min(ease(i / FPS, 0, 0.2), 1 - ease(i / FPS, dur - 0.2, 0.2))
                if fade < 1:
                    im = Image.blend(Image.new('RGB', size, BG), im, max(0.0, fade))
                p.stdin.write(im.tobytes())
                if i == int(n * 0.85) or (n_hold and i == int(n_hold * 0.55)):
                    stills_out.append(im)
            if clip:
                clip.close()
        if caption:
            srt.append((t0, t0 + dur, caption))
        t0 += dur
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f'ffmpeg failed on {path}')
    return t0, srt, stills_out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--film', default=str(CACHE / 'film-explorer'))
    ap.add_argument('--only', default='', help='wide, story or square')
    a = ap.parse_args()
    film = Path(a.film)
    S = plan(film)
    for s in S:
        s['ts'] = film / 'raw' / f"{s['role']}.ts"
    MEDIA.mkdir(parents=True, exist_ok=True)
    chk = MEDIA / 'explorer-check'
    chk.mkdir(exist_ok=True)
    for old in chk.glob('*.png'):
        old.unlink()
    by = {s['name']: s for s in S}

    def write(name, size, items, tag=None):
        total, srt, stills = render(MEDIA / f'{name}.mp4', size, items)
        (MEDIA / f'{name}.srt').write_text(''.join(f'{i}\n{srt_time(x)} --> {srt_time(y)}\n{t}\n\n' for i, (x, y, t) in enumerate(srt, 1)), encoding='utf-8')
        tag = tag or ('wide' if size == WIDE else 'square')
        for i, im in enumerate(stills):
            im.save(chk / f'{tag}-{i:02d}.png')
        print(f'{name}.mp4: {total:.1f} s')

    if a.only in ('', 'wide'):
        items = [('card', 4.0, lambda tau: card_frame(WIDE, HOOK, 'Not really. Windows has had a door for this since Windows 7, a search '
                                                       'connector, and almost nobody uses it. I went through it.',
                                                       'A prototype. Contoso, its people and its files are made up.', tau, 76))]
        holds = {'old-search': 1.9, 'connector': 2.1, 'lina': 1.9, 'hers': 1.5}   # the window held still first: rings, a label, then the zoom in
        for n in ('old-search', 'connector', 'found', 'open', 'lina', 'hers'):
            s = dict(by[n])
            if n == 'old-search':                  # who is on the screen, and what they may open, before their first scene
                items.append(('card', 2.8, lambda tau: person_card(WIDE, tau, 'CL', 'He is looking for the CCTV camera drawing. First, the way everyone does it.')))
            if n == 'lina':
                items.append(('card', 3.0, lambda tau: person_card(WIDE, tau, 'CL3', 'Now the same words, from Lina’s PC. Windows decides what she gets.')))
            if s.get('kind') == 'callout':
                items.append(('callout', 6.0, (s, lambda tau, s=s: callout_frame(WIDE, tau, s['frame'], s['role'], s['typed'], s['found']))))
            else:
                s['hold'] = holds.get(n, 0.0)
                if n == 'open':                    # the scan: two held frames, the drawing pushed in on, instead of the stalled footage
                    s['stills'] = s['open_stills']
                items.append(('clip', s, wide_frame))
        items.append(('card', 16.0, lambda tau: how_card(WIDE, tau)))          # the diagram, animated (demo/diagram.py)
        items.append(('card', 4.0, lambda tau: card_frame(WIDE, 'Ask Contoso', 'A prototype by Ahmad Fareed.', '', tau)))
        write('explorer-showcase', WIDE, items)

    if a.only in ('', 'story'):                    # the story cut: the screen fills the frame, the story in big lines on the picture
        items = [('card', 4.0, lambda tau: card_frame(WIDE, HOOK, 'Not really. Windows has had a door for this since Windows 7, a search '
                                                       'connector, and almost nobody uses it. I went through it.',
                                                       'A prototype. Contoso, its people and its files are made up.', tau, 76))]
        holds = {'old-search': 1.9, 'connector': 2.1}
        for n in ('old-search', 'connector', 'found', 'open'):  # the second person lives in the "how", as the permissions proof
            s = dict(by[n])
            s.pop('intro', None)                   # the rings stay; the label's job is done by the story line
            if s.get('kind') == 'callout':
                items.append(('callout', 6.0, (s, lambda tau, s=s: story_callout(tau, s['frame'], s['role'], s['typed'], s['found']))))
                continue
            H = holds.get(n, 0.0)
            s['hold'], s['full'], s['box'] = H, FULL16, BOX16
            end = H + s['dur']
            Z = H + (s['zoom'] or 0.0) + PULL      # when the whole window is back after the search
            s['lines'] = {
                'old-search': [(0.2, H + 1.8, 'Every company has a file server. Finding anything on it is a hunt.'),
                               (Z + 0.4, end, 'The drawing you need is called Scan_0042.pdf. Search by name: nothing.')],
                'connector': [(0.2, H + 1.8, 'So I put a search that understands the question where people already are: Explorer’s own search box.'),
                              (Z + 0.4, end, 'Same words. The scanned drawing comes back, as a file.')],
                'open': [(0.8, 3.4, 'A real file. It opens.')],
            }[n]
            if n == 'open':
                fa, fb = s['open_stills'][0][0], s['open_stills'][1][0]
                s['stills'] = [(fa, 0.5, (FULL16, FULL16)), (fb, 5.0, (FULL16, PDF16))]
            items.append(('clip', s, story_frame))
        items += step_items(by['assets'])          # how it works, one phase at a time (demo/howsteps.py)
        items.append(('card', 4.0, lambda tau: card_frame(WIDE, 'Ask Contoso', 'A prototype by Ahmad Fareed.', '', tau)))
        write('explorer-story', WIDE, items, 'story')

    if a.only in ('', 'square'):
        cut = {'old-search': 5.5, 'connector': 7.0, 'found': 5.0, 'open': 3.0, 'lina': 5.0, 'hers': 4.0}
        items = [('card', 2.4, lambda tau: card_frame(SQUARE, HOOK, 'Windows’ own search box. Now by meaning.', '', tau, 66))]
        for n, dur in cut.items():
            s = dict(by[n])
            if s.get('kind') == 'callout':
                items.append(('callout', dur, (s, lambda tau, s=s: callout_frame(SQUARE, tau, s['frame'], s['role'], s['typed'], s['found']))))
                continue
            if n == 'open':                        # the tail: the scan takes two seconds to draw, and the short cut wants it drawn
                s['start'] += max(0.0, s['dur'] - dur)
            s['dur'] = min(s['dur'], dur)
            items.append(('clip', s, square_frame))
        items.append(('card', 15.0, lambda tau: how_card(SQUARE, tau)))        # the diagram, animated: the cut grows to about 47 s
        items.append(('card', 2.5, lambda tau: card_frame(SQUARE, 'Ask Contoso', 'A prototype by Ahmad Fareed. Contoso and its files are made up.', '', tau, 80)))
        write('linkedin-explorer-30s', SQUARE, items)


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
