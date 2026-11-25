# -*- coding: utf-8 -*-
"""Cuts the film: the three PCs' own recordings (demo/film.ps1) into the demo video, two short clips, stills and
captions. Cards and captions are drawn with Pillow; ffmpeg (the one imageio-ffmpeg brings) does the video.

    python demo/edit.py [--film <cache>\\film] [--out demo\\media]

Outputs (demo/media, not in git):
    ask-contoso-demo.mp4         the whole demo, about three and a half minutes, 1920x1080
    ask-contoso-demo.srt         its captions, for players and platforms that take a caption file
    clip-same-question.mp4       the same question on three PCs, about 40 s
    clip-before-after.mp4        the old way against Ask Contoso, about a minute
    stills/*.png                 frames for the post and the article"""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from fileask.config import CACHE  # noqa: E402
import explainer  # noqa: E402            the animated "How it works", "And it's code" and "What is RAG?"

FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1920, 1080, 30
ROLES = ['CL', 'CL2', 'CL3']
FONTS = Path(r'C:\Windows\Fonts')
BG, INK, SOFT, MUTE, ACCENT = (11, 18, 32), (241, 245, 249), (203, 213, 225), (148, 163, 184), (96, 165, 250)
COLOR = {'CL': (47, 91, 234), 'CL2': (194, 65, 12), 'CL3': (180, 35, 122)}          # the badges' own colours
PEOPLE = {'CL': ('Yousef Nasser', 'Project Manager · CLIENT1'),
          'CL2': ('Mike Turner', 'Site Engineer, contractor · CLIENT2'),
          'CL3': ('Lina Saleh', 'Marketing Intern · CLIENT3')}
CROP = 'crop=1280:976:0:0'                       # the PC's screen without its taskbar
PANE_W, PANE_H, PANE_Y, PANE_X = 620, 473, 150, [15, 650, 1285]
VID_X, VID_Y, VID_W, VID_H = 19, 19, 1366, 1042
ENC = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p', '-r', str(FPS),
       '-video_track_timescale', '15360', '-an']


def font(size, weight='regular'):
    name = {'regular': 'segoeui.ttf', 'bold': 'segoeuib.ttf', 'semi': 'seguisb.ttf', 'light': 'segoeuil.ttf'}[weight]
    return ImageFont.truetype(str(FONTS / name), size)


def lines_of(draw, text, fnt, width):
    out, cur = [], ''
    for word in text.split():
        t = (cur + ' ' + word).strip()
        if draw.textlength(t, font=fnt) <= width:
            cur = t
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


def block(draw, x, y, text, fnt, fill, width, gap=1.28):
    for para in text.split('\n'):
        for line in lines_of(draw, para, fnt, width):
            draw.text((x, y), line, font=fnt, fill=fill)
            y += int(fnt.size * gap)
        y += int(fnt.size * 0.45)
    return y


def pill(draw, x, y, text, fnt, bg, fg):
    w = draw.textlength(text, font=fnt)
    draw.rounded_rectangle([x, y, x + w + 36, y + fnt.size + 22], radius=(fnt.size + 22) // 2, fill=bg)
    draw.text((x + 18, y + 8), text, font=fnt, fill=fg)


def card(path, title, sub='', lines=(), foot=''):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    y = 300 if lines else 380
    d.rectangle([150, y + 12, 162, y + 100], fill=ACCENT)
    d.text((190, y), title, font=font(84, 'bold'), fill=INK)
    y += 140
    if sub:
        y = block(d, 190, y, sub, font(40), SOFT, 1520) + 16
    for ln in lines:
        y = block(d, 190, y, ln, font(40, 'semi'), INK, 1560) + 4
    if foot:
        d.text((190, H - 110), foot, font=font(28), fill=MUTE)
    im.save(path)


def tri_bg(path, title, caption):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((40, 36), title, font=font(54, 'bold'), fill=INK)
    for x, r in zip(PANE_X, ROLES):
        d.rectangle([x - 4, PANE_Y - 4, x + PANE_W + 3, PANE_Y + PANE_H + 3], fill=COLOR[r])
        name, role = PEOPLE[r]
        d.text((x, PANE_Y + PANE_H + 16), name, font=font(32, 'bold'), fill=INK)
        d.text((x, PANE_Y + PANE_H + 58), role, font=font(24), fill=MUTE)
    block(d, 40, 760, caption, font(34), SOFT, 1840)
    im.save(path)


def solo_bg(path, role, title, caption, badge=''):
    im = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([VID_X - 4, VID_Y - 4, VID_X + VID_W + 3, VID_Y + VID_H + 3], fill=COLOR[role])
    px = VID_X + VID_W + 34
    pw = W - px - 30
    name, rl = PEOPLE[role]
    d.text((px, 56), name, font=font(34, 'bold'), fill=INK)
    block(d, px, 100, rl, font(22), MUTE, pw)
    y = block(d, px, 200, title, font(44, 'bold'), INK, pw)
    block(d, px, y + 18, caption, font(30), SOFT, pw)
    if badge:
        pill(d, px, H - 110, badge, font(28, 'semi'), (30, 41, 59), INK)
    im.save(path)


def ffmpeg(args):
    subprocess.run([FF, '-hide_banner', '-loglevel', 'error', '-y'] + args, check=True)


def seg_card(png, dur, out):
    ffmpeg(['-loop', '1', '-t', f'{dur:.3f}', '-i', str(png), '-vf', f'fps={FPS},format=yuv420p'] + ENC + [str(out)])


def seg_tri(bg, starts, dur, out, raw, speed=1.0):
    args = ['-loop', '1', '-t', f'{dur:.3f}', '-i', str(bg)]
    for r in ROLES:
        args += ['-ss', f'{max(0, starts[r]):.3f}', '-t', f'{dur * speed + 1:.3f}', '-i', str(raw / f'{r}.ts')]
    f = ';'.join(f'[{i + 1}:v]{CROP},scale={PANE_W}:{PANE_H},setpts=(PTS-STARTPTS)/{speed}[p{i}]' for i in range(3))
    f += (f';[0:v][p0]overlay={PANE_X[0]}:{PANE_Y}:eof_action=repeat[a];[a][p1]overlay={PANE_X[1]}:{PANE_Y}:eof_action=repeat[b]'
          f';[b][p2]overlay={PANE_X[2]}:{PANE_Y}:eof_action=repeat,fps={FPS},format=yuv420p[v]')
    ffmpeg(args + ['-filter_complex', f, '-map', '[v]', '-t', f'{dur:.3f}'] + ENC + [str(out)])


def seg_solo(bg, role, start, dur, out, raw, speed=1.0):
    args = ['-loop', '1', '-t', f'{dur:.3f}', '-i', str(bg),
            '-ss', f'{max(0, start):.3f}', '-t', f'{dur * speed + 1:.3f}', '-i', str(raw / f'{role}.ts')]
    f = (f'[1:v]{CROP},scale={VID_W}:{VID_H},setpts=(PTS-STARTPTS)/{speed}[p];'
         f'[0:v][p]overlay={VID_X}:{VID_Y}:eof_action=repeat,fps={FPS},format=yuv420p[v]')
    ffmpeg(args + ['-filter_complex', f, '-map', '[v]', '-t', f'{dur:.3f}'] + ENC + [str(out)])


def still(raw, role, t, out):
    ffmpeg(['-ss', f'{max(0, t):.3f}', '-i', str(raw / f'{role}.ts'), '-frames:v', '1', str(out)])


def gray_frames(raw, role, start, dur):
    """The question box of a PC's screen, small and grey, 15 frames a second: enough to see typing begin."""
    p = subprocess.run([FF, '-hide_banner', '-loglevel', 'error', '-ss', f'{max(0, start):.3f}', '-t', f'{dur:.3f}',
                        '-i', str(raw / f'{role}.ts'), '-vf', 'crop=640:52:60:380,scale=160:13,format=gray', '-r', '15',
                        '-f', 'rawvideo', '-'], capture_output=True, check=True)
    a = np.frombuffer(p.stdout, np.uint8)
    n = a.size // (160 * 13)
    return a[:n * 160 * 13].reshape(n, 13, 160).astype(np.int16)


def calibrate(raw, rec, mark):
    """How late (+) or early (-) each recording runs against the timeline, measured on the pictures themselves. In the app
    scenes the typing starts about 0.25 s after the scene's mark on every PC, so the first change in the question box
    is a moment all three share. The median over the scenes is that recording's correction."""
    fix = {}
    own = {'CL': [('before-t3', 'typing')], 'CL3': [('before-t6', 'typing')]}     # a PC's own typing in a before scene
    for r in ROLES:
        found = []
        for key in [(s, 'start') for s in ('speakers', 'wall', 'pictures')] + own.get(r, []):
            if key not in mark:
                continue
            p = mark[key] + rec[r]['offset_s'] - rec[r]['first_frame_unix']
            fr = gray_frames(raw, r, p - 4, 10)
            if len(fr) < 3:
                continue
            d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))
            if d.max() < 3:
                continue
            found.append((p - 4) + (int(np.argmax(d >= 3)) + 1) / 15.0 - (p + 0.25))
        fix[r] = float(np.median(found)) if found else 0.0
        print(f'sync {r}: {fix[r]:+.2f} s (scenes: {", ".join(f"{x:+.2f}" for x in found)})')
    return fix


def unix(iso):
    iso = re.sub(r'(\.\d{6})\d+', r'\1', iso).replace('Z', '+00:00')
    return datetime.fromisoformat(iso).timestamp()


def srt_time(s):
    ms = int(round(s * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


class Take:
    """One filming run: its recordings, its timeline, and each recording's measured correction."""

    def __init__(self, folder):
        self.raw = Path(folder) / 'raw'
        tl = json.loads((Path(folder) / 'timeline.json').read_text(encoding='utf-8-sig'))
        self.rec = tl['recordings']
        self.mark = {(m['scene'], m['edge']): unix(m['utc']) for m in tl['marks']}
        print(f'take {folder}:')
        self.fix = calibrate(self.raw, self.rec, self.mark)

    def rt(self, role, host_unix):                 # a moment on this PC's clock, in that PC's recording
        return host_unix + self.rec[role]['offset_s'] - self.rec[role]['first_frame_unix'] + self.fix[role]

    def at(self, role, scene, edge, plus=0.0):
        return self.rt(role, self.mark[(scene, edge)] + plus)

    def span(self, scene, a='start', b='end'):
        return self.mark[(scene, b)] - self.mark[(scene, a)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--film', default=str(CACHE / 'film'), help='the take for the before scenes (and the rest, by default)')
    ap.add_argument('--app-film', default='', help='another take for the app scenes (badges ... revoke), if that one is better')
    ap.add_argument('--out', default=str(HERE / 'media'))
    ap.add_argument('--reuse', action='store_true', help='keep segments already cut (work\\<name>.mp4) unless named in --redo')
    ap.add_argument('--redo', default='', help='comma-separated segments to cut again, with --reuse')
    a = ap.parse_args()
    redo = {x.strip() for x in a.redo.split(',') if x.strip()}
    film, out = Path(a.film), Path(a.out)
    work, stills = film / 'work', out / 'stills'
    for p in (work, out, stills):
        p.mkdir(parents=True, exist_ok=True)
    before = Take(film)
    app = Take(a.app_film) if a.app_film else before
    APP_SCENES = {'badges', 'speakers', 'wall', 'pictures', 'languages', 'revoke'}

    def take_of(scene):
        return app if scene in APP_SCENES else before

    plan = []                                      # (name, kind, spec)
    plan.append(('intro', 'card', dict(title='Ask Contoso', dur=4.5,
                 sub="Ask the company's file server in plain words, and get answers only from files you're allowed to open.",
                 foot='A prototype. Everything runs on one PC: local models, no cloud, no API keys. Contoso is fictional.')))
    plan.append(('journey', 'anim', dict(fn='short', mod='journey')))   # one real question, in a minute (demo/journey.py)
    plan.append(('code', 'anim', dict(fn='code')))
    plan.append(('demo', 'card', dict(title='The demo', dur=3.5,
                 sub='Three real Windows PCs in a test company, each signed in as a different employee, asking the same file server.')))
    plan.append(('badges', 'tri', dict(scene='badges', title='Three employees. Three PCs.',
                 caption='Each one signed in with their own Windows account. The badge comes from Active Directory: who they are, '
                         'and how many of the 503 files on the server they may open.')))
    plan.append(('speakers', 'tri', dict(scene='speakers', title='The same question, three answers',
                 caption='"Hey, where is that blueprint that was referring to speakers?" Yousef and Mike get the drawing, E-301, page 1. '
                         'Its name never says "speaker". Lina gets: "I couldn\'t find that in the files you can open."')))
    plan.append(('lina', 'solo', dict(role='CL3', scene='speakers', tail=6.0, title='Nothing, and no hint',
                 caption="The tool doesn't say whether such a file exists. It answers only from what Windows lets Lina open.")))
    plan.append(('wall', 'tri', dict(scene='wall', title='The wall',
                 caption='"What minimum margin did the board approve for the Ashdod bid?" Only Yousef may open the confidential memo: 28%. '
                         'Mike is a contractor, Lina an intern: nothing.')))
    plan.append(('pictures', 'tri', dict(scene='pictures', title='Scans, photos, policies',
                 caption='Yousef: a scanned drawing with no text in it, read by a local model. Mike: the photo of the horn speakers. '
                         'Lina: what the travel policy says about business class.')))
    plan.append(('languages', 'tri', dict(scene='languages', title='One question, three languages',
                 caption="The travel policy is written in English. Yousef asks in English, Mike in Hebrew, Lina in Arabic: the same "
                         "file, the same page, and each answer in the asker's language. The embeddings hold meaning, not words.")))
    plan.append(('revoke', 'solo', dict(role='CL', scene='revoke', speed=1.5, title='Access changes, live',
                 caption="IT takes Yousef's access to the drawing away. His next answer drops it: Windows is asked at question time, "
                         "not just at indexing. Access back, drawing back.", badge='1.5x speed')))
    plan.append(('old-way', 'card', dict(title='The old way', dur=4.0,
                 sub='An AI agent played a new employee with only File Explorer. Its search, replayed in the real Explorer '
                     "at a person's pace. The clock is a person's estimated time.")))
    plan.append(('t3-explorer', 'solo', dict(role='CL', scene='before-t3', to=('replayed', -2.0), target=36, title='Find the CCTV drawing',
                 caption='Name searches for "CCTV", "camera", "security": nothing. The drawing is a scan called Scan_0042.pdf, so he '
                         "opens the scans one by one. About a minute of a person's time.", badge='{speed}x speed')))
    plan.append(('t3-ask', 'solo', dict(role='CL', scene='before-t3', **{'from': ('asked', -3.5)}, title='Ask Contoso',
                 caption='The same question: the scan, found by what is drawn in it. About 4 seconds in this take: the 8 GB '
                         "graphics card also runs this PC's busy desktop, so a model had to come back onto it first. "
                         'Measured on a free card: 1.2-1.6 seconds.')))
    plan.append(('t6-explorer', 'solo', dict(role='CL3', scene='before-t6', to=('replayed', -2.0), target=32,
                 title='The blueprint, without access',
                 caption='Lina tries every share: "Windows cannot access". Name searches find nothing. Seven minutes of a person\'s '
                         'time, then she gives up and asks her manager. Fast-forwarded: the clock shows the person\'s time.',
                 badge='Fast-forward')))
    plan.append(('t6-ask', 'solo', dict(role='CL3', scene='before-t6', **{'from': ('asked', -3.5)}, title='Ask Contoso',
                 caption='The same question: "I couldn\'t find that in the files you can open." 3.9 seconds on the server, '
                         'for the same reason: a busy, shared graphics card.')))
    plan.append(('numbers', 'card', dict(title='Six everyday requests', dur=7.0, lines=(
        "The old way: 12-16 minutes of a person's time, estimated, on a small, tidy file server.",
        'Ask Contoso: under 10 seconds for all six.',
        "0 answers from files the person can't open, in 2,198 answers over four test rounds."),
        foot='Method and limits: demo/newcomer/RESULTS.md and eval/.')))
    plan.append(('rag', 'anim', dict(fn='rag')))
    plan.append(('outro', 'card', dict(title='Ask Contoso', dur=5.0,
                 sub='Windows decides who sees what. Local models on one 8 GB GPU. English, Hebrew and Arabic. Photos and scans read by a local model.',
                 foot='A prototype by Ahmad Fareed. Contoso, its people and its documents are made up.')))

    made, srt, t = {}, [], 0.0
    for name, kind, s in plan:
        png, mp4, side = work / f'{name}.png', work / f'{name}.mp4', work / f'{name}.json'
        if a.reuse and name not in redo and mp4.exists() and side.exists():      # cut before: keep it
            meta = json.loads(side.read_text(encoding='utf-8'))
            dur, text = meta['dur'], meta['text']
        elif kind == 'anim':
            if s.get('mod') == 'journey':
                import journey                     # drawn from the traced question (<cache>/journey)
                mod = journey
            else:
                mod = explainer
            dur, text = getattr(mod, s['fn'])(mp4)
        elif kind == 'card':
            card(png, s['title'], s.get('sub', ''), s.get('lines', ()), s.get('foot', ''))
            dur = s['dur']
            seg_card(png, dur, mp4)
            text = s['title'] + (': ' + s['sub'] if s.get('sub') else '') + (' ' + ' '.join(s.get('lines', ())) if s.get('lines') else '')
        elif kind == 'tri':
            tk = take_of(s['scene'])
            tri_bg(png, s['title'], s['caption'])
            dur = tk.span(s['scene'])
            seg_tri(png, {r: tk.at(r, s['scene'], 'start') for r in ROLES}, dur, mp4, tk.raw)
            text = s['title'] + '. ' + s['caption']
        else:
            role, scene = s['role'], s['scene']
            tk = take_of(scene)
            if 'tail' in s:
                h0, h1 = tk.mark[(scene, 'end')] - s['tail'], tk.mark[(scene, 'end')]
            else:
                (fe, fo), (te, to) = s.get('from', ('start', 0.0)), s.get('to', ('end', 0.0))
                h0, h1 = tk.mark[(scene, fe)] + fo, tk.mark[(scene, te)] + to
            length = h1 - h0
            speed = s.get('speed', 1.0)
            if 'target' in s:                      # fast enough to last about this long, in half steps
                speed = max(1.0, round(length / s['target'] * 2) / 2)
            badge = s.get('badge', '').format(speed=f'{speed:g}')
            solo_bg(png, role, s['title'], s['caption'], badge)
            dur = length / speed
            seg_solo(png, role, tk.rt(role, h0), dur, mp4, tk.raw, speed)
            text = s['title'] + '. ' + s['caption']
        side.write_text(json.dumps({'dur': dur, 'text': text}, ensure_ascii=False), encoding='utf-8')
        made[name] = (mp4, dur)
        srt.append((t, t + dur, text))
        t += dur
        print(f'{name:<12} {kind:<5} {dur:6.1f} s')

    def join(names, path):
        lst = work / (path.stem + '.txt')
        lst.write_text(''.join(f"file '{made[n][0].as_posix()}'\n" for n in names), encoding='utf-8')
        ffmpeg(['-f', 'concat', '-safe', '0', '-i', str(lst), '-c', 'copy', '-movflags', '+faststart', str(path)])
        print(f'{path.name}: {sum(made[n][1] for n in names):.0f} s')

    join([p[0] for p in plan], out / 'ask-contoso-demo.mp4')
    join(['intro', 'badges', 'speakers', 'lina', 'outro'], out / 'clip-same-question.mp4')
    join(['old-way', 't3-explorer', 't3-ask', 'numbers'], out / 'clip-before-after.mp4')
    join(['journey', 'code', 'rag', 'outro'], out / 'clip-how-it-works.mp4')
    (out / 'ask-contoso-demo.srt').write_text(
        ''.join(f'{i}\n{srt_time(a_)} --> {srt_time(b_)}\n{txt}\n\n' for i, (a_, b_, txt) in enumerate(srt, 1)), encoding='utf-8')

    # stills: each PC full size at the end of the app scenes, and one frame of the three side by side
    for scene in ('badges', 'speakers', 'wall', 'pictures', 'languages'):
        for r in ROLES:
            still(app.raw, r, app.at(r, scene, 'end', -1.0), stills / f'{scene}-{PEOPLE[r][0].split()[0].lower()}.png')
    still(app.raw, 'CL', app.at('CL', 'revoke', 'allowed', -1.5), stills / 'revoke-yousef-denied.png')
    still(app.raw, 'CL', app.at('CL', 'revoke', 'end', -1.0), stills / 'revoke-yousef-back.png')
    still(before.raw, 'CL', before.at('CL', 'before-t3', 'replayed', -12.0), stills / 'old-way-yousef-explorer.png')
    still(before.raw, 'CL3', before.at('CL3', 'before-t6', 'replayed', -60.0), stills / 'old-way-lina-explorer.png')
    still(before.raw, 'CL', before.at('CL', 'before-t3', 'end', -2.0), stills / 'old-way-yousef-ask-contoso.png')
    ffmpeg(['-sseof', '-1', '-i', str(made['speakers'][0]), '-frames:v', '1', str(stills / 'three-pcs-same-question.png')])
    ffmpeg(['-sseof', '-1', '-i', str(made['languages'][0]), '-frames:v', '1', str(stills / 'three-pcs-three-languages.png')])
    print(f'stills: {len(list(stills.glob("*.png")))} in {stills}')


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
