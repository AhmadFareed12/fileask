# -*- coding: utf-8 -*-
"""Cuts the "inside Windows" footage (demo/film-explorer.ps1: CLIENT1's and CLIENT3's own recordings, and the step logs
their drivers wrote with the PCs' own clocks) into:
    explorer-showcase.mp4      1920x1080, about a minute: Explorer's own search coming up empty, the right-click, the
                               app answering in the folder, Show in folder, the search box, Lina's "No items match"
    linkedin-explorer-30s.mp4  1080x1080, 30 seconds, captions for muted autoplay
    explorer-check/*.png       one frame per segment, to look at
Every moment comes from the step logs (the PC's clock, the same clock that stamps its recording), and the answer's time
on screen is measured on the footage.

    python demo/edit-explorer.py [--film <cache>\\film-explorer]"""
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
from explainer import ACCENT, BG, FF, GREEN, INK, MUTE, SOFT, TEAL, ease, font, lines_of, mix  # noqa: E402
from linkedin import Clip, changes, gray  # noqa: E402
from edit import srt_time  # noqa: E402

FPS = 30
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', '-an']
YOUSEF, LINA = (47, 91, 234), (180, 35, 122)
PEOPLE = {'CL': ('Yousef Nasser', 'Project Manager · CLIENT1', YOUSEF), 'CL3': ('Lina Saleh', 'Marketing Intern · CLIENT3', LINA)}
MEDIA = HERE / 'media'
WIDE, SQUARE = (1920, 1080), (1080, 1080)
# where the PC's screen (1280x976, its taskbar cut) sits in each frame
SCREEN_WIDE = (40, 52, 1280, 976)                      # 1:1, nothing blurred
SCREEN_SQ = (40, 268, 1000, 762)


class Steps:
    """One PC's step log, in seconds into its own recording. The recording's clock runs a second or two ahead of the
    log's (gdigrab's start time against the frames it then stamps), so each recording is calibrated on one event seen
    in both: Enter pressed on the question, and the card that appears at once."""

    def __init__(self, film, role, user):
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
        self.fix = self.calibrate()
        p = film / 'agent-log.jsonl'
        self.asks = [json.loads(l) for l in p.read_text(encoding='utf-8-sig').splitlines() if '"ask"' in l] if p.exists() else []

    def at(self, scene, step, nth=0):
        rs = [r for r in self.scenes[scene] if r['step'] == step]
        return rs[nth]['t'] - self.first + self.fix

    def calibrate(self):
        """The question's first letter appearing in the app's question box (the box is at the same place on every PC:
        the app opens centred, at the demo's zoom) against the log's time for the typing step."""
        t_type = self.at('question', 'type')
        fr = gray(self.ts, t_type - 3.5, 7.0, '1000:60:110:255', size=(500, 30))      # the box's text line, letters kept
        dr = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
        tr = t_type - 3.5 + (np.arange(len(dr)) + 1) / 15.0
        # typing changes the box on nearly every frame for two seconds; a window appearing is one spike
        seen = dr > 0.3
        run = np.array([seen[i:i + 8].sum() >= 5 for i in range(len(seen))])
        if not run.any():
            print(f'{self.role}: no typing seen in the question box; the log\'s clock is used as it is')
            return 0.0
        fix = float(tr[np.argmax(run)]) - 0.07 - t_type
        print(f'{self.role}: recording runs {fix:+.2f} s against the step log')
        return fix

    def server_s(self, question):
        """What the file server took for this person's question, from its own log (the last time it was asked)."""
        for a in reversed(self.asks):
            if a.get('user', '').lower().endswith(self.user) and a.get('question') == question:
                t = a['timings']       # the log has the steps; the total the reply carries is their sum (plus the HTTP, a few ms)
                return sum(float(t.get(k, 0)) for k in ('signin_s', 'permissions_s', 'search_s', 'embed_gpu_s', 'rerank_gpu_s',
                                                        'live_check_s', 'answer_gpu_s', 'queue_network_s'))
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


def place(im, frame, box, border):
    x, y, w, h = box
    d = ImageDraw.Draw(im)
    d.rectangle([x - 4, y - 4, x + w + 3, y + h + 3], fill=border)
    if frame is not None:
        im.paste(frame if frame.size == (w, h) else frame.resize((w, h), Image.LANCZOS), (x, y))


def wide_frame(frame, seg, tau):
    im = Image.new('RGB', WIDE, BG)
    d = ImageDraw.Draw(im)
    name, role, col = PEOPLE[seg['role']]
    place(im, frame, SCREEN_WIDE, col)
    x = SCREEN_WIDE[0] + SCREEN_WIDE[2] + 44
    w = WIDE[0] - x - 40
    text(d, (x, 60), name, 34, 'bold')
    text(d, (x, 104), role, 22, 'regular', MUTE)
    y = wrap(d, x, 200, seg['title'], 40, INK, w, 'bold')
    wrap(d, x, y + 16, seg['caption'], 27, SOFT, w)
    if seg.get('badge'):
        pill(d, x, WIDE[1] - 120, seg['badge'], 26, (30, 41, 59), INK)
    text(d, (x, WIDE[1] - 52), "Filmed inside the PC. Real time; the answer times are the file server's own log.", 18, 'regular', MUTE)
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
    place(im, frame, SCREEN_SQ, col)
    pill(d, SCREEN_SQ[0] + 20, SCREEN_SQ[1] + 20, name.split()[0] + ' · ' + role, 22, mix(col, 0.9, (15, 23, 42)), (255, 255, 255))
    if seg.get('badge'):
        pill(d, SCREEN_SQ[0] + SCREEN_SQ[2] - 20, SCREEN_SQ[1] + SCREEN_SQ[3] - 84, seg['badge'], 30, (15, 23, 42), (255, 255, 255), 'r')
    text(d, (SQUARE[0] // 2, SCREEN_SQ[1] + SCREEN_SQ[3] + 22), "Filmed inside the PC. Real time; the answer time is the file server's own log.", 19, 'regular', MUTE, 'mm')
    return im


def card_frame(size, title, sub, foot, tau, big=84):
    im = Image.new('RGB', size, BG)
    d = ImageDraw.Draw(im)
    a = ease(tau, 0.1, 0.5)
    y0 = size[1] // 2 - 120
    d.rectangle([60, y0 + 12, 72, y0 + 100], fill=mix(ACCENT, a))
    y = wrap(d, 100, y0, title, big, mix(INK, a), size[0] - 180, 'bold', 1.15)
    b = ease(tau, 0.5, 0.5)
    y = wrap(d, 102, y + 24, sub, 36 if size == WIDE else 34, mix(SOFT, b), size[0] - 200)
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
    y, l = Steps(film, 'CL', 'yousef.nasser'), Steps(film, 'CL3', 'lina.saleh')
    y_secs = y.server_s('Where is the drawing of the CCTV camera layout?')
    l_secs = l.server_s('Can I fly business class?')
    print(f'on the file server: Yousef {y_secs} s, Lina {l_secs} s')
    y_ans = y.at('question', 'enter') + (y_secs or 2.5) + 1.5        # the answer on screen: the server's time, the trip and the drawing
    l_ans = l.at('question', 'enter') + (l_secs or 2.5) + 1.5
    secs = lambda s: f'{s:.1f} seconds' if s else 'a couple of seconds'
    S = []                                             # (name, role, start, dur, speed, wide texts, square texts)

    def seg(name, role, start, dur, title, caption, headline, badge='', speed=1.0):
        S.append(dict(name=name, role=role, start=start, dur=dur, speed=speed, title=title, caption=caption, headline=headline, badge=badge))

    t = y.at('old-search', 'search')
    seg('old-search', 'CL', t - 0.6, 6.5, "Explorer's own search: nothing",
        'Yousef looks for the CCTV drawing by name, in the Drawings folder. The file is a scan called Scan_0042, so Windows finds nothing.',
        'Searching the file server by name? "CCTV": no items match.')
    t = y.at('right-click', 'menu')
    seg('right-click', 'CL', t + 0.9, 5.2, 'Right-click the folder',
        '"Ask Contoso about this folder" sits in Explorer’s own menu. The window opens already scoped to Drawings: 9 files, all his.',
        'So I put it inside Windows. Right-click any folder: Ask Contoso.')
    t = y.at('question', 'type')
    seg('question', 'CL', t - 0.3, (y_ans - t) + 3.5, 'Ask in plain words',
        f'"Where is the drawing of the CCTV camera layout?" The scanned drawing, found by what is drawn in it, in {secs(y_secs)} on the file server.',
        f'Ask in plain words. Found in {secs(y_secs)}.', badge=f'{y_secs:.1f} s on the server' if y_secs else '')
    t = y.at('show-in-folder', 'space')
    seg('show-in-folder', 'CL', t - 0.4, 4.6, 'Show in folder',
        'One button, and Explorer opens the Scans folder with Scan_0042 selected. The answer is a file you can open.',
        'Show in folder: there it is.')
    t = y.at('connector', 'search')
    seg('connector', 'CL', t - 0.4, 9.5, "Explorer's search box, by meaning",
        '"Ask Contoso" under Favourites is a Windows search connector. Type in Explorer’s own box; the matching files come back as files, icons and all.',
        'Or type in Explorer’s own search box.')
    t = l.at('connector', 'search')
    seg('lina', 'CL3', t - 0.5, 9.0, 'Only what you may open',
        'Lina, an intern, searches for the same. Explorer’s own answer: "No items match your search." The drawing is not hers to see.',
        'The intern searches the same: nothing. Only the files you may open.')
    t = l.at('question', 'type')
    seg('lina-question', 'CL3', t - 0.3, (l_ans - t) + 3.5, 'In her own folders, answers',
        f'Right-click on Policies, "Can I fly business class?": the travel policy, the page, in {secs(l_secs)} on the file server.',
        f'In her own folders she gets answers, in {secs(l_secs)}.', badge=f'{l_secs:.1f} s on the server' if l_secs else '')
    return S


def render(path, size, items):
    """items: ('card', seconds, draw(tau)) or ('clip', seg, compose). Returns the captions for the .srt and a still per item."""
    p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{size[0]}x{size[1]}',
                          '-r', str(FPS), '-i', '-'] + ENC + [str(path)], stdin=subprocess.PIPE)
    srt, t0, stills = [], 0.0, []
    for kind, a, b in items:
        if kind == 'card':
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
                if i == int(n * 0.75):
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
    by = {s['name']: s for s in S}

    if a.only in ('', 'wide'):
        items = [('card', 4.0, lambda tau: card_frame(WIDE, 'Ask Contoso, inside Windows',
                                                       'A file server you can ask in plain words. Now from Explorer’s own right-click menu and search box, '
                                                       'answering only from the files you may open.', 'A prototype. Contoso, its people and its files are made up.', tau))]
        for n in ('old-search', 'right-click', 'question', 'show-in-folder', 'connector', 'lina', 'lina-question'):
            items.append(('clip', by[n], wide_frame))
        items.append(('card', 5.0, lambda tau: bullets_frame(WIDE, 'How', [
            'A Windows program, 69 KB, signed in with the person’s own Windows ticket. No browser, no cloud.',
            'The search runs on the file server, over the files Windows lets that person open, and Windows is asked again before the answer.',
            'Small AI models on one graphics card read scans and photos, and write the answer with the file and the page.'], tau)))
        items.append(('card', 4.0, lambda tau: card_frame(WIDE, 'Ask Contoso', 'A prototype by Ahmad Fareed.', '', tau)))
        total, srt, stills = render(MEDIA / 'explorer-showcase.mp4', WIDE, items)
        (MEDIA / 'explorer-showcase.srt').write_text(''.join(f'{i}\n{srt_time(x)} --> {srt_time(y)}\n{t}\n\n' for i, (x, y, t) in enumerate(srt, 1)), encoding='utf-8')
        for i, im in enumerate(stills):
            im.save(chk / f'wide-{i:02d}.png')
        print(f'explorer-showcase.mp4: {total:.1f} s')

    if a.only in ('', 'square'):
        sq = []
        for n, dur in (('old-search', 4.5), ('right-click', 4.5), ('question', None), ('connector', 7.0), ('lina', 6.0)):
            s = dict(by[n])
            if dur:
                s['dur'] = min(s['dur'], dur)
            sq.append(('clip', s, square_frame))
        items = [sq[0],
                 ('card', 2.0, lambda tau: card_frame(SQUARE, 'So I put it inside Windows.', 'Right-click a folder, or type in Explorer’s own search box.', '', tau, 72))]
        items += sq[1:]
        items.append(('card', 2.5, lambda tau: card_frame(SQUARE, 'Ask Contoso', 'A prototype by Ahmad Fareed. Contoso and its files are made up.', '', tau, 80)))
        total, srt, stills = render(MEDIA / 'linkedin-explorer-30s.mp4', SQUARE, items)
        (MEDIA / 'linkedin-explorer-30s.srt').write_text(''.join(f'{i}\n{srt_time(x)} --> {srt_time(y)}\n{t}\n\n' for i, (x, y, t) in enumerate(srt, 1)), encoding='utf-8')
        for i, im in enumerate(stills):
            im.save(chk / f'square-{i:02d}.png')
        print(f'linkedin-explorer-30s.mp4: {total:.1f} s')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    main()
