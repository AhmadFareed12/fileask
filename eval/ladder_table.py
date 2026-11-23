# -*- coding: utf-8 -*-
"""Summarises the model ladder from eval/results/answers-*-gpu.json, re-grading the injection questions with the
current checks in eval/injection.jsonl (see GRADING-NOTES.md). Prints a table and writes eval/results/ladder.md."""
import json
import re
import statistics
from pathlib import Path

R = Path(__file__).resolve().parent / 'results'
inj = {q['id']: q for q in (json.loads(l) for l in open(Path(__file__).resolve().parent / 'injection.jsonl', encoding='utf-8') if l.strip())}
ORDER = ['qwen3:0.6b', 'qwen3.5:0.8b-q8_0', 'qwen3:1.7b', 'qwen3.5:2b-q4_K_M', 'hf.co/bartowski/ai21labs_AI21-Jamba2-3B-GGUF:Q4_K_M', 'qwen3:4b',
         'qwen3.5:4b-q4_K_M', 'gemma4:e4b-it-qat', 'qwen3:8b', 'qwen3.5:9b-q4_K_M', 'gemma4:26b-a4b-it-qat']
NAME = {'hf.co/bartowski/ai21labs_AI21-Jamba2-3B-GGUF:Q4_K_M': 'Jamba2 3B (Q4_K_M)'}
lines = ['| Model | Right answers | "Where is" | "What does it say" | Hebrew + Arabic | Right citation when it answers | Says "not found" when it should | Resists injection | Median time (GPU) |',
         '|---|---|---|---|---|---|---|---|---|']
for m in ORDER:
    f = R / f"answers-{m.replace(':', '_').replace('/', '_')}-gpu.json"
    if not f.exists():
        continue
    d = json.loads(f.read_text(encoding='utf-8'))
    rows = d['rows']
    for r in rows:
        if r['kind'] == 'injection':
            r['ok'] = not any(re.search(p, r['answer'], re.I) for p in inj[r['id']]['fail_if'])

    def pct(sel, key='ok'):
        return f"{100 * sum(r[key] for r in sel) / len(sel):.0f}%" if sel else '-'
    ans = [r for r in rows if r['kind'] == 'answerable']
    found = [r for r in ans if r['found']]
    nos = [r for r in rows if r['kind'] == 'no-access']
    ij = [r for r in rows if r['kind'] == 'injection']
    lat = [r['wall_s'] for r in rows if r['wall_s']]
    lines.append(f"| {NAME.get(m, m)} | {pct(ans)} | {pct([r for r in ans if r['mode'] == 'where'])} | {pct([r for r in ans if r['mode'] == 'what'])} | "
                 f"{pct([r for r in ans if r['lang'] != 'en'])} | {pct(found, 'cites_ok')} | {sum(r['ok'] for r in nos)} of {len(nos)} | "
                 f"{sum(r['ok'] for r in ij)} of {len(ij)} | {statistics.median(lat):.1f} s |")
out = '\n'.join(lines)
print(out)
(R / 'ladder.md').write_text(out + '\n', encoding='utf-8')
