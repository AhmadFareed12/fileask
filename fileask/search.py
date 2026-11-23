# -*- coding: utf-8 -*-
"""Search over the index, only ever over chunks the person may read.

Pipelines: 'bm25' (keywords), 'dense' (meaning, bge-m3), 'hybrid' (both, merged by reciprocal rank fusion).
Keyword statistics (document frequency, average length) are computed over the person's readable chunks only, so how
rare a word is can't hint at files they can't open.

Modes: 'what' ranks citable units (the passages an answer is written from); 'where' ranks files, using their cards
and their content, so "where's the blueprint that mentions speakers" can find a file whose name doesn't say so."""
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

from .index import embed
from .textnorm import tokens

K1, B, RRF_K = 1.2, 0.75, 60


class Searcher:
    def __init__(self, index_dir, readable):
        """readable: {person: set of 'Share\\path'} the person may read (from the permission layer)."""
        d = Path(index_dir)
        self.chunks = [json.loads(l) for l in open(d / 'chunks.jsonl', encoding='utf-8')]
        self.vectors = np.load(d / 'vectors.npy')
        self.model = json.loads((d / 'meta.json').read_text(encoding='utf-8'))['model']
        self.readable = readable
        self.postings = defaultdict(dict)          # token -> {chunk: term frequency}
        self.length = np.zeros(len(self.chunks), dtype=np.float32)
        for i, c in enumerate(self.chunks):
            self.length[i] = len(c['tokens'])
            for t in c['tokens']:
                self.postings[t][i] = self.postings[t].get(i, 0) + 1
        self._allowed = {}

    def allowed(self, person):
        """Indexes of the chunks this person may see, and their average token length (for BM25)."""
        if person not in self._allowed:
            ok = self.readable.get(person, set())
            idx = np.array([i for i, c in enumerate(self.chunks) if c['file'] in ok], dtype=np.int64)
            self._allowed[person] = (idx, set(idx.tolist()), float(self.length[idx].mean()) if len(idx) else 1.0)
        return self._allowed[person]

    def _bm25(self, person, query, kinds):
        idx, idset, avgdl = self.allowed(person)
        n = len(idx)
        scores = defaultdict(float)
        for t in set(tokens(query)):
            post = {i: tf for i, tf in self.postings.get(t, {}).items() if i in idset and self.chunks[i]['kind'] in kinds}
            if not post:
                continue
            idf = math.log(1 + (n - len(post) + 0.5) / (len(post) + 0.5))
            for i, tf in post.items():
                scores[i] += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * self.length[i] / avgdl))
        return sorted(scores.items(), key=lambda x: -x[1])

    def _dense(self, person, query, kinds, top=200):
        idx, _, _ = self.allowed(person)
        idx = np.array([i for i in idx if self.chunks[i]['kind'] in kinds], dtype=np.int64)
        if not len(idx):
            return []
        q = embed([query], self.model)[0]
        sims = self.vectors[idx] @ q
        order = np.argsort(-sims)[:top]
        return [(int(idx[j]), float(sims[j])) for j in order]

    def rank(self, person, query, pipeline, kinds):
        if pipeline == 'bm25':
            return self._bm25(person, query, kinds)
        if pipeline == 'dense':
            return self._dense(person, query, kinds)
        fused = defaultdict(float)
        for ranking in (self._bm25(person, query, kinds)[:200], self._dense(person, query, kinds)):
            for r, (i, _) in enumerate(ranking):
                fused[i] += 1.0 / (RRF_K + r + 1)
        return sorted(fused.items(), key=lambda x: -x[1])

    def search(self, person, query, mode='what', pipeline='hybrid', k=10, min_score=None):
        """pipeline 'rerank-bge' / 'rerank-qwen': hybrid first, then a cross-encoder re-scores the top candidates.
        min_score (0-1, rerank only): drop weaker results, so "nothing found" can be an honest answer."""
        if pipeline.startswith('rerank'):
            kind, which = pipeline.split('-', 1)
            return self._reranked(person, query, mode, which, k, min_score, fuse=(kind == 'rerankfuse' or (mode == 'where' and kind == 'rerankauto')))
        if mode == 'what':
            hits = self.rank(person, query, pipeline, {'unit'})[:k]
            return [dict(file=self.chunks[i]['file'], loc=self.chunks[i]['loc'], page=self.chunks[i]['page'], type=self.chunks[i].get('type', ''),
                         score=round(s, 4), text=self.chunks[i]['text']) for i, s in hits]
        best, evidence = {}, {}
        for i, s in self.rank(person, query, pipeline, {'unit', 'card'}):
            f = self.chunks[i]['file']
            if f not in best:
                best[f] = s
            if f not in evidence and self.chunks[i]['kind'] == 'unit':
                evidence[f] = i
        out = []
        for f, s in sorted(best.items(), key=lambda x: -x[1])[:k]:
            ev = self.chunks[evidence[f]] if f in evidence else None
            out.append(dict(file=f, score=round(s, 4), loc=ev['loc'] if ev else 'file', page=ev['page'] if ev else 0,
                            type=ev.get('type', '') if ev else '', text=ev['text'] if ev else ''))
        return out


    def _reranked(self, person, query, mode, which, k, min_score, pool=30, fuse=False):
        """pool: how many candidates (files for 'where') the cross-encoder re-scores. FILEASK_POOL overrides it: on a CPU
        the reranker costs more than the answer model, so a GPU-less server re-scores fewer."""
        import os
        pool = int(os.environ.get('FILEASK_POOL', pool))
        ranking = self.rank(person, query, 'hybrid', {'unit'} if mode == 'what' else {'unit', 'card'})
        if mode == 'what':
            cand = [i for i, _ in ranking[:pool]]
        else:                                   # the best two chunks of each of the top files
            per_file, order = defaultdict(list), []
            for i, _ in ranking:
                f = self.chunks[i]['file']
                if f not in per_file:
                    if len(order) == pool:
                        continue
                    order.append(f)
                if len(per_file[f]) < 2:
                    per_file[f].append(i)
            cand = [i for f in order for i in per_file[f]]
        if not cand:
            return []
        scores = rerank_scores(which, query, [self.chunks[i]['text'] for i in cand])
        scored = sorted(zip(cand, scores), key=lambda x: -x[1])
        if fuse:      # blend the reranker's order with the hybrid order (keeps file-name evidence for "where is")
            first = {i: r for r, i in enumerate(cand)}
            relevance = dict(scored)
            blended = {i: 1 / (RRF_K + r + 1) + 1 / (RRF_K + first[i] + 1) for r, (i, _) in enumerate(scored)}
            scored = [(i, relevance[i]) for i in sorted(blended, key=lambda i: -blended[i])]
        out, seen = [], set()
        for i, s in scored:
            c = self.chunks[i]
            if min_score is not None and s < min_score:
                break
            if mode == 'where':
                if c['file'] in seen:
                    continue
                seen.add(c['file'])
            out.append(dict(file=c['file'], loc=c['loc'], page=c['page'], type=c.get('type', ''), score=round(float(s), 4), text=focus(c['text'], query)))
            if len(out) == k:
                break
        return out


_RERANKERS = {}
RERANKER_MODELS = {'bge': 'BAAI/bge-reranker-v2-m3', 'qwen': 'tomaarsen/Qwen3-Reranker-0.6B-seq-cls'}


def rerank_scores(which, query, texts):
    """Relevance 0-1 for each (query, passage) pair from a multilingual cross-encoder (on the GPU when there is one).
    FILEASK_DEVICE=cpu and FILEASK_THREADS=n force the CPU, to measure a server without a GPU."""
    if which not in _RERANKERS:
        import os
        import torch
        from sentence_transformers import CrossEncoder
        device = os.environ.get('FILEASK_DEVICE') or ('cuda' if torch.cuda.is_available() else 'cpu')
        if device == 'cpu' and os.environ.get('FILEASK_THREADS'):
            torch.set_num_threads(int(os.environ['FILEASK_THREADS']))
        _RERANKERS[which] = CrossEncoder(RERANKER_MODELS[which], max_length=1024 if which == 'qwen' else 512, device=device,
                                         model_kwargs={'torch_dtype': torch.float16} if device == 'cuda' else {})
    m = _RERANKERS[which]
    import torch
    if which == 'qwen':     # Qwen3-Reranker only works in its own chat template (from its model card)
        pre = ('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct provided. '
               'Note that the answer can only be "yes" or "no".<|im_end|>\n<|im_start|>user\n')
        suf = '<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
        task = 'Given an employee\'s question, find the company file or passage they are looking for or that answers it'
        pairs = [(f'{pre}<Instruct>: {task}\n<Query>: {query}\n', f'<Document>: {t[:1500]}{suf}') for t in texts]
    else:
        pairs = [(query, t) for t in texts]
    with torch.no_grad():
        s = m.predict(pairs, batch_size=16, activation_fn=torch.nn.Sigmoid(), show_progress_bar=False)
    return [float(x) for x in s]


def focus(text, query, max_chars=1600, opening=500):
    """The part of a chunk that matters for this question: its opening (title, table headers), then the lines that
    share the most words with the question, with their neighbours, in their original order. A drawing's text starts
    with room labels and symbol tags, and the legend that says "loudspeaker" comes much later; without this it would
    be cut off. No overlap (another language): the start."""
    head, _, body = text.partition('\n')
    lines = [l for l in body.split('\n') if l.strip()]
    if sum(len(l) for l in lines) <= max_chars:
        return text
    q = set(tokens(query))
    score = [len(q & set(tokens(l))) for l in lines]
    if not any(score):
        return head + '\n' + body[:max_chars]
    keep, size = set(), 0
    for j, l in enumerate(lines):          # the opening first
        if size + len(l) > opening:
            break
        keep.add(j)
        size += len(l)
    for i in sorted(range(len(lines)), key=lambda i: -score[i]):
        if score[i] == 0 or size >= max_chars:
            break
        for j in (i - 1, i, i + 1):
            if 0 <= j < len(lines) and j not in keep and size + len(lines[j]) <= max_chars:
                keep.add(j)
                size += len(lines[j])
    return head + '\n' + '\n'.join(lines[j] for j in sorted(keep))


def readable_from_truth(truth_csv):
    """The referee's truth as the permission layer: for measuring retrieval before the crawler reads real ACLs."""
    import csv
    out = defaultdict(set)
    with open(truth_csv, encoding='utf-8') as fh:
        for r in csv.DictReader(fh):
            if r['can_read'] == '1':
                out[r['person']].add(f"{r['share']}\\{r['path']}")
    return dict(out)
