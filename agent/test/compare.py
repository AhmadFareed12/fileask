# -*- coding: utf-8 -*-
"""The end-to-end answers (CLIENT1 -> the agent on FS1 -> the GPU worker) against the in-process engine, app/server.py's
own ask() (the playground's path: permissions from the ACL snapshot, the same search, reranker and answer step), for
the same person, question and model. Also grades each answer against the question's expected files, and checks that
nothing cited is outside what the person may open (ACL snapshot, proved equal to Windows by eval/check_acl.py).

Run it while the GPU worker is stopped: it loads its own reranker and calls Ollama.

python agent/test/compare.py agent/results/e2e-<stamp>.jsonl"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'app'))
import server        # noqa: E402  (app/server.py: the playground)


def graded(q, resp):
    files = [c['file'] for c in resp['cited']]
    if not q['targets']:
        return (not resp['found']) and not files
    return resp['found'] and any(t.lower() in f.lower() for t in q['targets'] for f in files)


def main():
    e2e = Path(sys.argv[1])
    qs = {}
    for line in open(ROOT / 'agent' / 'test' / 'questions.jsonl', encoding='utf-8'):
        if line.strip():
            q = json.loads(line)
            qs[q['id']] = q
    rows = [json.loads(l) for l in open(e2e, encoding='utf-8-sig') if l.strip()]
    server.STATE['live'] = False
    server.load()
    out, n_same = [], 0
    for r in rows:
        q, resp = qs[r['id']], r['response']
        ref = server.ask(q['q'], [q['person']], resp['model'], True)['results'][0]
        readable = server.STATE['readable'].get(q['person'], set())
        e_pass = [(p['name'], p['loc']) for p in resp['pipeline']['passages']]
        r_pass = [(p['name'], p['loc']) for p in ref['pipeline']['passages']]
        row = {
            'id': r['id'], 'person': q['person'], 'whoami': r['whoami'], 'kind': q['kind'], 'lang': q['lang'],
            'e2e_found': resp['found'], 'ref_found': ref['found'],
            'e2e_cited': [c['file'] for c in resp['cited']], 'ref_cited': [c['file'] for c in ref['cited']],
            'same_found': resp['found'] == ref['found'],
            'same_cited': [c['file'] for c in resp['cited']] == [c['file'] for c in ref['cited']],
            'same_passages': e_pass == r_pass,
            'same_scores': [round(p['score'], 3) for p in resp['pipeline']['passages']] == [round(p['score'], 3) for p in ref['pipeline']['passages']],
            'same_answer': resp['answer'].strip() == ref['answer'].strip(),
            'e2e_right': graded(q, resp), 'ref_right': graded(q, ref),
            'cited_outside_permissions': [c['file'] for c in resp['cited'] if c['file'] not in readable],
            'refused_live': resp['pipeline']['refused_live'],
            'e2e_answer': resp['answer'], 'ref_answer': ref['answer'],
        }
        n_same += row['same_found'] and row['same_cited'] and row['same_passages']
        out.append(row)
        print(f"{row['id']} {q['person']:14s} found {str(row['e2e_found']):5s}/{str(row['ref_found']):5s} "
              f"cited-same {row['same_cited']!s:5s} passages-same {row['same_passages']!s:5s} answer-same {row['same_answer']!s:5s} "
              f"right {row['e2e_right']!s:5s}/{row['ref_right']!s:5s}", flush=True)
    dest = e2e.with_name(e2e.stem + '-compare.json')
    summary = {'questions': len(out), 'same_found_cited_passages': n_same,
               'same_answer_text': sum(r['same_answer'] for r in out),
               'e2e_right': sum(r['e2e_right'] for r in out), 'ref_right': sum(r['ref_right'] for r in out),
               'cited_outside_permissions': sum(len(r['cited_outside_permissions']) for r in out),
               'people': sorted({r['person'] for r in out})}
    dest.write_text(json.dumps({'summary': summary, 'rows': out}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
