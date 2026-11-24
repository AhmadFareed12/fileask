# -*- coding: utf-8 -*-
"""Scores the new-employee runs against targets.json, adds the tool's times (runs/after.json), and audits the agents'
transcripts: every Bash command must be the task's own `ex`, and every Read one of the pictures `ex` showed.

python demo/newcomer/summarize.py [T1=<transcript.jsonl> ...]     (prints the tables for RESULTS.md)"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
EX = re.compile(r"^/c/Products/fileask/demo/newcomer/ex (T\d) (open|search|view|find|found|giveup)\b")


def mmss(s):
    s = int(round(s))
    return f'{s // 60} min {s % 60:02d} s' if s >= 60 else f'{s} s'


def tool_uses(obj, seen):
    if isinstance(obj, dict):
        if obj.get('type') == 'tool_use' and obj.get('id') not in seen:
            seen.add(obj.get('id'))
            yield obj
        for v in obj.values():
            yield from tool_uses(v, seen)
    elif isinstance(obj, list):
        for v in obj:
            yield from tool_uses(v, seen)


def commands(line):
    """A shell line split into its commands at ; && || | and newlines, outside quotes."""
    out, cur, q, i = [], '', None, 0
    while i < len(line):
        c = line[i]
        if q:
            q = None if c == q else q
            cur += c
        elif c in '\'"':
            q = c
            cur += c
        elif line.startswith(('&&', '||'), i):
            out.append(cur)
            cur, i = '', i + 2
            continue
        elif c in ';|\n':
            out.append(cur)
            cur = ''
        else:
            cur += c
        i += 1
    out.append(cur)
    return [p.strip() for p in out if p.strip()]


def audit(task, transcript):
    """(calls, violations): the agent's tool calls, and the ones outside the rules."""
    seen, calls, bad = set(), 0, []
    for line in open(transcript, encoding='utf-8', errors='replace'):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        for u in tool_uses(d, seen):
            calls += 1
            name, inp = u.get('name'), u.get('input') or {}
            if name == 'Bash':
                for p in commands(inp.get('command', '')):
                    m = EX.match(p)
                    if not m or m.group(1) != task:
                        bad.append(f'Bash: {p[:160]}')
            elif name == 'Read':
                fp = (inp.get('file_path') or '').replace('/', '\\')
                if not re.search(rf'\\demo\\newcomer\\runs\\{task}\\view-\d+\.png$', fp, re.I):
                    bad.append(f'Read: {fp}')
            else:
                bad.append(f'{name}: {json.dumps(inp, ensure_ascii=False)[:160]}')
    return calls, bad


def main(argv):
    tasks = json.loads((HERE / 'tasks.json').read_text(encoding='utf-8'))
    key = json.loads((HERE / 'targets.json').read_text(encoding='utf-8'))
    after_f = HERE / 'runs' / 'after.json'
    after = json.loads(after_f.read_text(encoding='utf-8')) if after_f.exists() else {}
    transcripts = dict(a.split('=', 1) for a in argv if '=' in a)
    out = []
    for tid, t in tasks.items():
        f = HERE / 'runs' / tid / 'actions.jsonl'
        if not f.exists():
            out.append({'task': tid, 'missing': True})
            continue
        rows = [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines()]
        if 'answer' not in key[tid]:
            # README's rule: reading the page is charged only when the answer is a figure or a rule. explore.py also
            # charged it when a drawing was found (T1); the scorer applies the rule as written: M only.
            for r in rows:
                if r['action'] == 'found':
                    r['est'] = {'typical': 1.35, 'brisk': 1.35}
        acts = [r for r in rows if r['action'] in ('open', 'search', 'view', 'find')]
        end = next((r for r in rows if r['action'] in ('found', 'giveup')), None)
        est = {k: sum(r.get('est', {}).get(k, 0) for r in rows) for k in ('typical', 'brisk')}
        t0 = datetime.fromisoformat(rows[0]['t'])
        t1 = datetime.fromisoformat(rows[-1]['t'])
        want = key[tid].get('file')
        if end and end['action'] == 'found':
            right = bool(want) and end['path'].lower() == want.lower()
            if right and tid == 'T4':
                right = key['T4']['answer'].replace(',', '') in end.get('answer', '').replace(',', '')
        else:
            right = want is None
        files_opened = len({r['path'] for r in acts if r['action'] in ('view', 'find')})
        res = {'task': tid, 'person': t['person'], 'outcome': end['action'] if end else 'unfinished',
               'path': (end or {}).get('path', ''), 'answer': (end or {}).get('answer', (end or {}).get('note', '')),
               'right': right, 'actions': len(acts),
               'opens': sum(r['action'] == 'open' for r in acts), 'searches': sum(r['action'] == 'search' for r in acts),
               'views': sum(r['action'] == 'view' for r in acts), 'finds': sum(r['action'] == 'find' for r in acts),
               'files_opened': files_opened, 'over_budget': any(r['action'] == 'over-budget' for r in rows),
               'est_typical': round(est['typical'], 1), 'est_brisk': round(est['brisk'], 1),
               'agent_s': (t1 - t0).total_seconds(), 'after': after.get(tid)}
        if tid in transcripts:
            res['calls'], res['violations'] = audit(tid, transcripts[tid])
        out.append(res)
    (HERE / 'runs' / 'summary.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')

    print('| Task | Person | Old way: outcome | Right? | Folders opened | Searches | Files opened | A person\'s time (brisk to typical) | The tool | Right? |')
    print('|---|---|---|---|---|---|---|---|---|---|')
    for r in out:
        if r.get('missing'):
            print(f"| {r['task']} | (no run) |")
            continue
        a = r['after'] or {}
        tool = f"{a['seconds']:.1f} s" if a else '-'
        print(f"| {r['task']} | {r['person']} | {r['outcome']} | {'yes' if r['right'] else 'no'} | {r['opens']} | "
              f"{r['searches']} | {r['files_opened']} | {mmss(r['est_brisk'])} to {mmss(r['est_typical'])} | {tool} | "
              f"{('yes' if a.get('right') else 'no') if a else '-'} |")
    print()
    for r in out:
        if r.get('missing'):
            continue
        v = r.get('violations')
        audit_s = '' if v is None else (f"; audit: {r['calls']} tool calls, " + ('all within the rules' if not v else f'{len(v)} outside: ' + ' | '.join(v[:5])))
        print(f"- {r['task']}: {r['actions']} actions, agent's own time {mmss(r['agent_s'])}{', hit the budget' if r['over_budget'] else ''}{audit_s}")
        print(f"  - {r['outcome']}: {r['path']} :: {r['answer'][:300]}")


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main(sys.argv[1:]))
