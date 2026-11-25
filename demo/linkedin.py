# -*- coding: utf-8 -*-
"""The 30-second cut for LinkedIn: "I was sick of hunting for files. So I built this. Now you just ask."
Square (1080x1080) for the feed, captions burned in (it plays muted), real footage only:
    the old way   Yousef's search in the real File Explorer, replayed at a person's pace (the film's take, demo/film.ps1)
    the turn      "So I built this."
    the answer    the same question in Ask Contoso, filmed on CLIENT1 (demo/journey-capture.ps1 -Record)
    the wall      Lina, an intern, asks the same on CLIENT3, filmed the same way: nothing
    how, the end  two cards
The stopwatch is measured on the footage: from the frame the app starts searching to the frame the answer appears.

    python demo/linkedin.py               # demo/media/linkedin-30s.mp4 and .srt, and a few stills to check"""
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
import edit  # noqa: E402

S, FPS = 1080, 30
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-r', str(FPS), '-movflags', '+faststart', '-an']
VX, VY, VW, VH = 40, 268, 1000, 762               # where the PC's screen sits
YOUSEF, LINA, GREY = (47, 91, 234), (180, 35, 122), (71, 85, 105)
FILM = CACHE / 'film'                              # the take with the old-way replay
SHOOT = CACHE / 'linkedin'                         # journey-capture.ps1 -Record -Out <here>
MEDIA = HERE / 'media'
A = VW / VH                                        # every crop box keeps the screen area's shape
FULL = (0, 0, 1280, 1280 / A)
HOOK = (0, 0, 650, 650 / A)                        # Explorer's window: the search box and its empty result
QBOX, RESULTS = '1030:66:60:375', '1190:230:40:670'   # the app's question box and its first answer card, on a 1280x1024 PC


# --- the footage --------------------------------------------------------------------------------------------------------------
class Clip:
    """A recording's frames (the PC's screen without its taskbar), at the film's rate, from start, at speed."""

    def __init__(self, ts, start, dur, speed=1.0):
        vf = f'crop=1280:976:0:0,setpts=(PTS-STARTPTS)/{speed},fps={FPS}'
        self.p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-ss', f'{max(0.0, start):.3f}', '-t',
                                   f'{dur * speed + 1:.3f}', '-i', str(ts), '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                                  stdout=subprocess.PIPE)
        self.last = None

    def next(self):
        n = 1280 * 976 * 3
        buf = self.p.stdout.read(n)
        if len(buf) == n:
            self.last = Image.frombytes('RGB', (1280, 976), buf)
        return self.last

    def close(self):
        self.p.kill()


def gray(ts, start, dur, crop, size=(160, 24)):
    p = subprocess.run([FF, '-hide_banner', '-loglevel', 'error', '-ss', f'{max(0.0, start):.3f}', '-t', f'{dur:.3f}', '-i', str(ts),
                        '-vf', f'crop={crop},scale={size[0]}:{size[1]},format=gray', '-r', '15', '-f', 'rawvideo', '-'],
                       capture_output=True, check=True)
    a = np.frombuffer(p.stdout, np.uint8)
    n = a.size // (size[0] * size[1])
    return a[:n * size[0] * size[1]].reshape(n, size[1], size[0]).astype(np.int16)


def changes(ts, start, dur, crop):
    fr = gray(ts, start, dur, crop)
    d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
    return start + (np.arange(len(d)) + 1) / 15.0, d


def moments(ts, typing, answered):
    """On the footage itself: when typing starts, when the app starts searching (its waiting card appears), when the
    answer replaces it."""
    w0, w1 = typing - 4.0, answered + 4.0
    tq, dq = changes(ts, w0, w1 - w0, QBOX)
    tr, dr = changes(ts, w0, w1 - w0, RESULTS)
    t_type = float(tq[np.argmax(dq > 3)]) if (dq > 3).any() else typing
    thr = max(3.0, 0.2 * float(dr.max()))
    spin = (tr > t_type + 0.3) & (dr > thr)
    t_spin = float(tr[np.argmax(spin)])
    ans = (tr > t_spin + 0.3) & (dr > thr)
    t_ans = float(tr[np.argmax(ans)])
    return t_type, t_spin, t_ans


def shoot():
    """The new footage: CLIENT1 and CLIENT3 filming their own screens while Yousef and Lina ask, with the moments."""
    tl = json.loads((SHOOT / 'rec' / 'timeline.json').read_text(encoding='utf-8-sig'))
    rec = tl['recordings']
    marks = {}
    for m in tl['marks']:
        marks[(m['scene'], m['edge'])] = edit.unix(m['utc'])          # the last attempt's, if there were several
    out = {'question': tl['question']}
    for who, role in (('yousef', 'CL'), ('lina', 'CL3')):
        def rt(u, role=role):
            return u + rec[role]['offset_s'] - rec[role]['first_frame_unix']
        ts = SHOOT / 'rec' / f'{role}.ts'
        t_type, t_spin, t_ans = moments(ts, rt(marks[(who, 'typing')]), rt(marks[(who, 'answered')]))
        out[who] = {'ts': ts, 'type': t_type, 'spin': t_spin, 'ans': t_ans, 'secs': t_ans - t_spin}
        print(f'{who}: typing {t_type:.2f}, searching {t_spin:.2f}, answer {t_ans:.2f}: {t_ans - t_spin:.2f} s on screen')
    for who in ('yousef', 'lina'):
        p = SHOOT / f'trace-{who}.json'
        if p.exists():
            out[who]['server_s'] = json.loads(p.read_text(encoding='utf-8-sig'))['reply']['timings']['server_total_s']
    return out


def old_way():
    """The film's take: when the replay starts (its raw time) on CLIENT1."""
    tk = edit.Take(FILM)
    return tk.raw / 'CL.ts', tk.at('CL', 'before-t3', 'start'), tk.at('CL', 'before-t3', 'replayed')


# --- drawing --------------------------------------------------------------------------------------------------------------------
def text(d, xy, s, size, weight='regular', fill=INK, anchor=None):
    d.text(xy, s, font=font(size, weight), fill=fill, anchor=anchor)


def headline(d, s, a=1.0, size=54):
    """The caption, big, above the screen: what a muted viewer reads."""
    if a <= 0 or not s:
        return
    lines = lines_of(d, s, font(size, 'bold'), S - 100)[:3]
    h = len(lines) * int(size * 1.22)
    y = 40 + (200 - h) // 2
    for ln in lines:
        d.text((50, y), ln, font=font(size, 'bold'), fill=mix(INK, a))
        y += int(size * 1.22)


def pill(d, x, y, s, size, bg, fg, anchor='l'):
    w = d.textlength(s, font=font(size, 'semi'))
    if anchor == 'r':
        x -= w + 32
    d.rounded_rectangle([x, y, x + w + 32, y + size + 20], radius=(size + 20) // 2, fill=bg)
    d.text((x + 16, y + 8), s, font=font(size, 'semi'), fill=fg)


def footnote(d, s, a=1.0):
    if a > 0:
        text(d, (S // 2, VY + VH + 22), s, 19, 'regular', mix(MUTE, a), 'mm')


def place(im, frame, box, border):
    d = ImageDraw.Draw(im)
    d.rectangle([VX - 4, VY - 4, VX + VW + 3, VY + VH + 3], fill=border)
    if frame is not None:
        x0, y0, x1, y1 = box
        im.paste(frame.crop((int(x0), int(y0), int(round(x1)), int(round(y1)))).resize((VW, VH), Image.LANCZOS), (VX, VY))


def lerp_box(a, b, p):
    return tuple(a[i] + (b[i] - a[i]) * p for i in range(4))


# --- the beats ------------------------------------------------------------------------------------------------------------------
class Beat:
    def __init__(self, name, dur, draw, caps):
        self.name, self.dur, self.draw, self.caps = name, dur, draw, caps      # caps: [(seconds into the beat, text)]


def build():
    ts_old, r0, r1 = old_way()
    sh = shoot()
    y, l = sh['yousef'], sh['lina']
    hook_at = r0 + 33.3                            # Explorer: "CCTV" typed, then "No items match your search"
    pain_from, pain_to = hook_at + 3.5, r1 - 1.2   # ... to "Found it: Scan_0042.pdf, after 1:00 of a person's time"
    pain_speed = (pain_to - pain_from) / 6.5
    ys = round(y['secs'], 1)
    ls = round(l['secs'], 1)

    def hook(im, d, tau, st):
        if 'c' not in st:
            st['c'] = Clip(ts_old, hook_at, 3.5)
        place(im, st['c'].next(), HOOK, GREY)
        pill(d, VX + 20, VY + 20, 'THE OLD WAY · File Explorer', 22, (30, 41, 59), INK)

    def pain(im, d, tau, st):
        if 'c' not in st:
            st['c'] = Clip(ts_old, pain_from, 6.5, pain_speed)
        place(im, st['c'].next(), lerp_box(HOOK, FULL, ease(tau, 0.0, 0.6)), GREY)   # the whole screen: the old-way clock too
        pill(d, VX + 20, VY + 20, f'THE OLD WAY · fast-forward ×{pain_speed:.0f}', 22, (30, 41, 59), INK)
        footnote(d, "Replayed in the real File Explorer. The clock is a person's estimated time.")

    def turn(im, d, tau, st):
        a = ease(tau, 0.1, 0.5)
        d.rectangle([60, 400, 72, 500], fill=mix(ACCENT, a))
        text(d, (100, 388), 'So I built this.', 92, 'bold', mix(INK, a))
        b = ease(tau, 0.6, 0.5)
        y_ = 530
        for ln in lines_of(d, 'Ask the file server in plain words. It answers from the files, with the file and the page.',
                           font(40), S - 160):
            text(d, (102, y_), ln, 40, 'regular', mix(SOFT, b))
            y_ += 54

    def ask(person, label, col, verdict, verdict_col):
        def draw(im, d, tau, st):
            if 'c' not in st:
                st['start'] = max(person['type'] - 0.4, person['ans'] + st['hold'] - st['dur'])
                st['c'] = Clip(person['ts'], st['start'], st['dur'])
            t = st['start'] + tau                  # time in the recording
            place(im, st['c'].next(), FULL, col)
            pill(d, VX + 20, VY + 20, label, 22, mix(col, 0.9, (15, 23, 42)), (255, 255, 255))
            if t >= person['spin']:
                secs = min(t, person['ans']) - person['spin']
                done = t >= person['ans']
                pill(d, VX + VW - 20, VY + VH - 92, f'{secs:.1f} s', 44, (15, 23, 42) if not done else mix(verdict_col, 0.85, (15, 23, 42)),
                     (255, 255, 255), anchor='r')
            if t >= person['ans']:
                a = ease(t, person['ans'], 0.25)
                pill(d, VX + 20, VY + VH - 86, verdict, 30, mix(verdict_col, a, (15, 23, 42)), mix((255, 255, 255), a, (15, 23, 42)))
            footnote(d, 'Filmed on the PC itself. The time is measured on the footage, from search to answer.')
        return draw

    def how(im, d, tau, st):
        text(d, (60, 150), 'How it works', 34, 'semi', mix(TEAL, ease(tau, 0.0, 0.4)))
        rows = ['Small AI models on one graphics card. No cloud: nothing leaves the company.',
                'Windows decides who sees what, at the moment of the question.',
                'Every answer shows the file and the page it came from.']
        y_ = 250
        for i, r in enumerate(rows):
            a = ease(tau, 0.2 + i * 0.5, 0.4)
            d.ellipse([62, y_ + 16, 86, y_ + 40], fill=mix(ACCENT, a))
            for ln in lines_of(d, r, font(46, 'semi'), S - 200):
                text(d, (112, y_), ln, 46, 'semi', mix(INK, a))
                y_ += 60
            y_ += 46

    def end(im, d, tau, st):
        a = ease(tau, 0.1, 0.5)
        d.rectangle([60, 392, 72, 498], fill=mix(ACCENT, a))
        text(d, (100, 380), 'Ask Contoso', 100, 'bold', mix(INK, a))
        text(d, (104, 520), 'A prototype by Ahmad Fareed', 44, 'regular', mix(SOFT, ease(tau, 0.4, 0.5)))
        text(d, (104, 960), 'Contoso, its people and its files are made up for the demo.', 24, 'regular', mix(MUTE, ease(tau, 0.6, 0.5)))

    yd, ld = 6.5, 5.0
    beats = [
        Beat('hook', 3.5, hook, [(0, 'I was sick of hunting for files on shared drives.')]),
        Beat('pain', 6.5, pain, [(0, 'Search by name: nothing.'), (3.2, 'Then open every scan, one by one. A minute, for one drawing.')]),
        Beat('turn', 2.5, turn, []),
        Beat('yousef', yd, ask(y, 'Yousef · Project Manager', YOUSEF, 'FOUND · Scan_0042.pdf, a scanned drawing', (22, 163, 74)),
             [(0, f'Now you just ask. Same question: found in {ys:.1f} seconds.')]),
        Beat('lina', ld, ask(l, 'Lina · Marketing Intern', LINA, 'NOT FOUND · not hers to open', (100, 116, 139)),
             [(0, 'The intern asks the same: nothing. It only answers from files Windows lets you open.')]),
        Beat('how', 3.5, how, []),
        Beat('end', 2.5, end, []),
    ]
    holds = {'yousef': (yd, 1.6), 'lina': (ld, 1.5)}
    return beats, holds, sh


def render(path, beats, holds):
    p = subprocess.Popen([FF, '-hide_banner', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{S}x{S}',
                          '-r', str(FPS), '-i', '-'] + ENC + [str(path)], stdin=subprocess.PIPE)
    srt, t0, stills = [], 0.0, {}
    for b in beats:
        st = {}
        if b.name in holds:
            st['dur'], st['hold'] = holds[b.name]
        n = int(round(b.dur * FPS))
        for i in range(n):
            tau = i / FPS
            im = Image.new('RGB', (S, S), BG)
            d = ImageDraw.Draw(im)
            b.draw(im, d, tau, st)
            cur = [(s, c) for s, c in b.caps if s <= tau + 1e-6]
            if cur:
                headline(d, cur[-1][1], ease(tau, cur[-1][0], 0.25))
            fade = min(ease(tau, 0, 0.18), 1 - ease(tau, b.dur - 0.18, 0.18))
            if fade < 1:
                im = Image.blend(Image.new('RGB', (S, S), BG), im, max(0.0, fade))
            p.stdin.write(im.tobytes())
            if i == int(n * 0.8):
                stills[b.name] = im
        if 'c' in st:
            st['c'].close()
        for k, (s, c) in enumerate(b.caps):
            end = b.caps[k + 1][0] if k + 1 < len(b.caps) else b.dur
            srt.append((t0 + s, t0 + end, c))
        t0 += b.dur
    p.stdin.close()
    if p.wait():
        raise RuntimeError('ffmpeg failed')
    return t0, srt, stills


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    beats, holds, sh = build()
    MEDIA.mkdir(parents=True, exist_ok=True)
    out = MEDIA / 'linkedin-30s.mp4'
    total, srt, stills = render(out, beats, holds)
    (MEDIA / 'linkedin-30s.srt').write_text(''.join(f'{i}\n{edit.srt_time(a)} --> {edit.srt_time(b)}\n{t}\n\n'
                                                    for i, (a, b, t) in enumerate(srt, 1)), encoding='utf-8')
    chk = MEDIA / 'linkedin-check'
    chk.mkdir(exist_ok=True)
    for k, im in stills.items():
        im.save(chk / f'{k}.png')
    print(f'{out.name}: {total:.1f} s; Yousef {sh["yousef"]["secs"]:.2f} s on screen'
          f' ({sh["yousef"].get("server_s", 0):.2f} s on the server), Lina {sh["lina"]["secs"]:.2f} s')


if __name__ == '__main__':
    main()
