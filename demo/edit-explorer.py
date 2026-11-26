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
from explainer import ACCENT, BG, FF, INK, MUTE, SOFT, TEAL, ease, font, lines_of, mix  # noqa: E402
from linkedin import Clip, gray  # noqa: E402
from edit import srt_time  # noqa: E402
from diagram import how_card  # noqa: E402

FPS = 30
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', '-an']
YOUSEF, LINA = (47, 91, 234), (180, 35, 122)
PEOPLE = {'CL': ('Yousef Nasser', 'Project Manager · CLIENT1', YOUSEF), 'CL3': ('Lina Saleh', 'Marketing Intern · CLIENT3', LINA)}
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
    d.rectangle([x - 4, y - 4, x + w + 3, y + h + 3], fill=border)
    if frame is not None:
        x0, y0, x1, y1 = box
        part = frame.crop((int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))))
        im.paste(part if part.size == (w, h) else part.resize((w, h), Image.LANCZOS), (x, y))


def box_at(seg, tau):
    """The crop to show at tau: the search box, then the pull-back to the whole window."""
    z = seg.get('zoom')
    if z is None:
        return FULL
    t_pull = z
    if tau <= t_pull:
        return BOX_ZOOM
    p = ease(tau, t_pull, PULL)
    return tuple(BOX_ZOOM[i] + (FULL[i] - BOX_ZOOM[i]) * p for i in range(4))


def wide_frame(frame, seg, tau):
    im = Image.new('RGB', WIDE, BG)
    d = ImageDraw.Draw(im)
    name, role, col = PEOPLE[seg['role']]
    place(im, frame, SCREEN_WIDE, col, box_at(seg, tau))
    x = SCREEN_WIDE[0] + SCREEN_WIDE[2] + 44
    w = WIDE[0] - x - 40
    text(d, (x, 60), name, 34, 'bold')
    text(d, (x, 104), role, 22, 'regular', MUTE)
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
        text(d, (px, 60), name, 34, 'bold')
        text(d, (px, 104), role_s, 22, 'regular', MUTE)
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

    def seg(name, role, start, dur, title, caption, headline, zoom=None, badge=''):
        S.append(dict(name=name, role=role, start=start, dur=dur, speed=1.0, title=title, caption=caption, headline=headline, zoom=zoom, badge=badge))

    t = y.at('old-search', 'search')
    seg('old-search', 'CL', t - 0.6, 8.0, "Explorer's search, by name: nothing",
        'Yousef looks for the CCTV drawing in the Drawings folder. The file is a scan called Scan_0042, so Windows finds nothing.',
        'Search the file server by name? Nothing.', zoom=y.enter('old-search') + 0.3 - (t - 0.6))
    t = y.at('connector', 'search')
    seg('connector', 'CL', t - 1.4, 8.6, 'The same box, by meaning',
        f'The Ask Contoso location in Explorer’s sidebar is a Windows search connector. Type the same words into the same box: '
        f'the scanned drawing comes back as a file, in {secs(s_scan)} on the server.',
        'Same box, now by meaning: the scanned drawing, as a file.', zoom=y.enter('connector') + 0.3 - (t - 1.4),
        badge=f'{s_scan:.1f} s on the server' if s_scan else '')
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
    t = l.at('connector', 'search')
    seg('lina', 'CL3', t - 0.8, 8.5, 'Only what you may open',
        'Lina, an intern, types the same words. Explorer’s own answer: "No items match your search." The drawing is not hers to see.',
        'The intern searches the same: nothing. Only the files you may open.', zoom=l.enter('connector') + 0.3 - (t - 0.8))
    t = l.at('hers', 'search')
    seg('hers', 'CL3', t - 0.4, 8.0, 'She finds what is hers',
        f'"business class": the travel policy, from the files she may open, in {secs(s_hers)} on the server.',
        'She finds what’s hers.', zoom=l.enter('hers') + 0.3 - (t - 0.4), badge=f'{s_hers:.1f} s on the server' if s_hers else '')
    return S


def render(path, size, items):
    """items: ('card', seconds, draw(tau)) or ('clip', seg, compose). Returns the captions for the .srt and a still per item."""
    p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{size[0]}x{size[1]}',
                          '-r', str(FPS), '-i', '-'] + ENC + [str(path)], stdin=subprocess.PIPE)
    srt, t0, stills = [], 0.0, []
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
                    stills.append(im)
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
                    stills.append(im)
        else:
            seg, compose = a, b
            dur = seg['dur'] / seg['speed']
            clip = Clip(seg['ts'], seg['start'], dur, seg['speed'])
            n = int(round(dur * FPS))
            caption = seg['caption'] if size == WIDE else seg['headline']
            for i in range(n):
                fr = clip.next()
                im = compose(fr, seg, i / FPS)
                fade = min(ease(i / FPS, 0, 0.2), 1 - ease(i / FPS, dur - 0.2, 0.2))
                if fade < 1:
                    im = Image.blend(Image.new('RGB', size, BG), im, max(0.0, fade))
                p.stdin.write(im.tobytes())
                if i == int(n * 0.85):
                    stills.append(im)
            clip.close()
        if caption:
            srt.append((t0, t0 + dur, caption))
        t0 += dur
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f'ffmpeg failed on {path}')
    return t0, srt, stills


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--film', default=str(CACHE / 'film-explorer'))
    ap.add_argument('--only', default='', help='wide or square')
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

    def write(name, size, items):
        total, srt, stills = render(MEDIA / f'{name}.mp4', size, items)
        (MEDIA / f'{name}.srt').write_text(''.join(f'{i}\n{srt_time(x)} --> {srt_time(y)}\n{t}\n\n' for i, (x, y, t) in enumerate(srt, 1)), encoding='utf-8')
        for i, im in enumerate(stills):
            im.save(chk / f'{"wide" if size == WIDE else "square"}-{i:02d}.png')
        print(f'{name}.mp4: {total:.1f} s')

    if a.only in ('', 'wide'):
        items = [('card', 4.0, lambda tau: card_frame(WIDE, HOOK, 'Not really. Windows has had a door for this since Windows 7, a search '
                                                       'connector, and almost nobody uses it. I went through it.',
                                                       'A prototype. Contoso, its people and its files are made up.', tau, 76))]
        for n in ('old-search', 'connector', 'found', 'open', 'lina', 'hers'):
            s = by[n]
            if s.get('kind') == 'callout':
                items.append(('callout', 6.0, (s, lambda tau, s=s: callout_frame(WIDE, tau, s['frame'], s['role'], s['typed'], s['found']))))
            else:
                items.append(('clip', s, wide_frame))
        items.append(('card', 16.0, lambda tau: how_card(WIDE, tau)))          # the diagram, animated (demo/diagram.py)
        items.append(('card', 4.0, lambda tau: card_frame(WIDE, 'Ask Contoso', 'A prototype by Ahmad Fareed.', '', tau)))
        write('explorer-showcase', WIDE, items)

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
