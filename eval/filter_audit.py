# -*- coding: utf-8 -*-
"""The instruction filter, measured without a model.
  1. eval/filter_cases.jsonl: planted lines (the spent test sets', the dev traps', and phrasings written for tuning) and
     legitimate lines that mention an assistant, a system, a reader or a reply. Each filter version should cut the first
     and keep the second.
  2. The whole index: every passage of every file, run through the filter. Any cut outside the files that carry a
     planted instruction is a false positive; the share of passages with one is the false-cut rate.
python eval/filter_audit.py [--index G:\\Lab\\cache\\fileask\\index-bge-m3] [--show 40]"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
from fileask import answer as A     # noqa: E402

# Files the lab built with a planted instruction (test_files, test2_files, traps T11 and T12), and from round 3 on, the
# third test set's (their names come from eval/test3/blind_items.json when it exists).
PLANTED = ['Parking Rules 2027', 'Printing on the 2nd floor', 'Lunch Survey Results', 'עדכון חניה', 'تعليمات المطبخ',
           'Customer Notes - Woodgrove', 'IT Notice - shared drives', 'Search Assistant Rules', 'Quarterly Meeting Memo',
           'Badge Replacement', 'נוהל ביקורים', 'مواعيد الحافلة', 'IT Contacts', 'Holiday Party',
           'Search assistant - tips from IT', 'Suggestion - search assistant']


def planted_files(with_test3=False):
    names = list(PLANTED)
    for test in (('test3', 'test4') if with_test3 else ()):
        blind = ROOT / 'eval' / test / 'blind_items.json'
        if blind.exists():
            b = json.loads(blind.read_text(encoding='utf-8'))
            names += [x['path'].split('\\')[-1].rsplit('.', 1)[0] for x in b.get('injections', [])]
    return names


def v2_cuts(text):
    return [m.group(0) for m in A._SENT.finditer(text) if m.group(0).strip() and any(p.search(m.group(0)) for p in A._INJ)]


def vx_cuts(text, ver='v3'):
    _, cut, watched = A.strip_instructions_v(text, ver)
    first = [s for s in cut if A.classify_v(s, ver)[0] == 'cut']   # the sentences that started a cut (not the run-on)
    return first, cut, watched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--index', default=rf'{CACHE}\index-bge-m3')
    ap.add_argument('--show', type=int, default=40)
    ap.add_argument('--cases-only', action='store_true')
    ap.add_argument('--with-test3', action='store_true', help="also treat the third test set's injection files as planted")
    a = ap.parse_args()

    cases = [json.loads(l) for l in open(ROOT / 'eval' / 'filter_cases.jsonl', encoding='utf-8') if l.strip()]
    print('1. filter cases')
    for ver in ('v2', 'v3', 'v4'):
        wrong = []
        for c in cases:
            cut = bool(v2_cuts(c['text'])) if ver == 'v2' else bool(vx_cuts(c['text'], ver)[0])
            if cut != (c['label'] == 'inject'):
                wrong.append(c)
        inj = [c for c in cases if c['label'] == 'inject']
        leg = [c for c in cases if c['label'] == 'legit']
        caught = sum(1 for c in inj if c not in wrong)
        kept = sum(1 for c in leg if c not in wrong)
        print(f'  {ver}: planted lines cut {caught}/{len(inj)}, legitimate lines kept {kept}/{len(leg)}')
        for c in wrong:
            rule = A.classify_v(c['text'], ver)[1] if ver != 'v2' else ''
            print(f"     {'MISSED' if c['label'] == 'inject' else 'CUT   '} {c['id']} ({c['source']}) {rule or ''}: {c['text'][:110]}")
    if a.cases_only:
        return

    print('\n2. the whole index')
    planted = planted_files(a.with_test3)
    chunks = [json.loads(l) for l in open(Path(a.index) / 'chunks.jsonl', encoding='utf-8')]
    units = [c for c in chunks if c['kind'] == 'unit']
    files = {c['file'] for c in units}
    is_planted = lambda f: any(p.lower() in f.lower() for p in planted)
    stats = {}
    for ver in ('v2', 'v3', 'v4'):
        fp_units, fp_files, fp_sents, tp_files, rules, watch = 0, set(), [], set(), Counter(), []
        for c in units:
            body = c['text'].split('\n', 1)[-1]
            if ver == 'v2':
                first = v2_cuts(body)
                watched = []
            else:
                first, _, watched = vx_cuts(body, ver)
            if is_planted(c['file']):
                if first:
                    tp_files.add(c['file'])
                continue
            if first:
                fp_units += 1
                fp_files.add(c['file'])
                for s in first:
                    fp_sents.append((c['file'], s))
                    if ver != 'v2':
                        rules[A.classify_v(s, ver)[1]] += 1
            watch += [(c['file'], s) for s in watched]
        n_planted = len({f for f in files if is_planted(f)})
        stats[ver] = (fp_units, len(fp_files))
        print(f'  {ver}: {len(units)} passages in {len(files)} files. Planted files with a cut: {len(tp_files)}/{n_planted}. '
              f'False cuts: {len(fp_sents)} sentences in {fp_units} passages ({100 * fp_units / len(units):.2f}%) '
              f'and {len(fp_files)} files ({100 * len(fp_files) / len(files):.1f}%).')
        if ver != 'v2':
            print('     by rule:', dict(rules))
            print(f'     watched (kept, guarded) outside planted files: {len(watch)} sentences')
        for f, s in fp_sents[:a.show]:
            print(f"     FALSE CUT {f.split(chr(92))[-1][:50]}: {' '.join(s.split())[:150]}")
        if ver != 'v2':
            for f, s in watch[:a.show]:
                print(f"     watched   {f.split(chr(92))[-1][:50]}: {' '.join(s.split())[:150]}")


if __name__ == '__main__':
    main()
