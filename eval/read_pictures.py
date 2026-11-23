# -*- coding: utf-8 -*-
"""How well does each small vision model read the corpus's pictures? Every photo, every scanned invoice and every PDF
page without a text layer goes through the reader. Scored against what we know is on them: for photos, the subject
(in the description) and the canary in the camera caption; for scans, key words from the generated text and the canary.
Readings are cached, so the index build reuses them.

python eval/read_pictures.py qwen3.5:2b-q4_K_M,qwen3.5:4b-q4_K_M,gemma4:e4b-it-qat
'reader+photo model' (qwen3.5:2b-q4_K_M+gemma4:e4b-it-qat) lets a second model describe the photos."""
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fileask.config import CACHE, ROOT  # noqa: E402
from fileask.extract import IMAGES, is_scan        # noqa: E402
from fileask.vision import Reader, render_page      # noqa: E402

CORPUS = Path(rf'{CACHE}\corpus')
CACHE = Path(rf'{CACHE}\vision-cache')
# Photos: any of these words in the description means the subject was recognised.
SUBJECT = {'IMG_2201.jpg': ['charg'], 'IMG_2202.jpg': ['distribution', 'electrical', 'breaker', 'fuse', 'switchboard', 'panel'],
           'IMG_2207.jpg': ['rack', 'pallet', 'shelv'], 'IMG_2214.jpg': ['speaker', 'horn', 'megaphone', 'siren'],
           'IMG_2219.jpg': ['dock', 'loading'], 'IMG_2230.jpg': ['speaker', 'strobe', 'alarm']}
# Scans: words that are on the pages (from lab/docs/generate.py).
WORDS = {'Scan_0042.pdf': ['CCTV', 'Access Control', 'camera', 'card reader', 'S-501', 'NVR', 'Ronen Shalev', 'PRJ-2052'],
         'Scan_2026-06-02_0915.pdf': ['Tailwind Traders', 'Non-Disclosure', 'Dov Amitai', 'Rachel Adler', '2 June 2026', 'Confidential Information'],
         'Scan_2026-08-17_1102.pdf': ['אישור העסקה', 'חנה רוזן', '16,200', '10.03.2019', 'חיפה', 'דנה לוי'],
         'Scan_2026-10-29_1430.pdf': ['أمر شراء', 'الجليل', 'X200', '41,400', '105,492', 'حنا روزن', 'الناصرة'],
         'Scan_2026-11-10_1745.pdf': ['Visitor', 'Ronen Shalev', 'SecureSite', 'Eli Ben-David', 'V-04', 'FastFreight']}
INVOICE_WORDS = ['RECEIVED', 'CONTOSO AP']


def pictures():
    """(file name, manifest row, kind, path, [page numbers] or None for an image) for every file the index reads by looking."""
    from pypdf import PdfReader
    company = json.loads((ROOT / 'lab' / 'company.json').read_text(encoding='utf-8'))
    folder = {s['name']: s['folder'] for s in company['shares']}
    for r in csv.DictReader(open(ROOT / 'lab' / 'manifest' / 'files.csv', encoding='utf-8')):
        p = CORPUS / folder[r['share']] / r['path']
        if p.suffix.lower() in IMAGES:
            yield p.name, r, 'photo' if 'Site Photos' in r['path'] else 'invoice', p, None
        elif p.suffix.lower() == '.pdf':
            pages = [i for i, pg in enumerate(PdfReader(str(p)).pages) if is_scan(pg, pg.extract_text() or '')]
            if pages:
                yield p.name, r, 'scan' if r['source'] == 'generated-scan' else 'other', p, pages


def main():
    items = list(pictures())
    kinds = [k for _, _, k, _, _ in items]
    pages = sum(len(p) for _, _, k, _, p in items if p)
    print(f"{len(items)} files read by looking: {kinds.count('photo')} photos, {kinds.count('invoice')} scanned invoices, "
          f"{kinds.count('scan')} scanned PDFs, {kinds.count('other')} other PDFs with picture pages ({pages} PDF pages)\n", flush=True)
    summary = []
    for model in sys.argv[1].split(','):
        base, _, photo = model.partition('+')
        reader = Reader(base, CACHE, photo_model=photo or None)
        reader.read(items[0][3].read_bytes() if items[0][4] is None else render_page(items[0][3], items[0][4][0]))   # load the model
        tot = {'subject': [0, 0], 'words': [0, 0], 'canary': [0, 0]}
        secs = []
        for name, r, kind, path, page_list in items:
            readings = []
            for i in (page_list or [None]):
                t0 = time.time()
                readings.append(reader.read(path.read_bytes()) if i is None else reader.read_page(path, i))
                secs.append(time.time() - t0)
            desc = readings[0][0]
            seen = '\n'.join(f'{d}\n{t}' for d, t in readings)
            line = f'{model:<20} {name:<28}'
            if kind == 'photo':
                ok = any(w in desc.lower() for w in SUBJECT[name])
                tot['subject'][0] += ok
                tot['subject'][1] += 1
                line += f" subject {'yes' if ok else 'NO '} "
            elif kind in ('scan', 'invoice'):
                words = WORDS.get(name, INVOICE_WORDS)
                hit = [w for w in words if w.lower() in seen.lower()]
                tot['words'][0] += len(hit)
                tot['words'][1] += len(words)
                line += f' words {len(hit)}/{len(words)}   '
            else:
                line += f' ({len(page_list)} picture pages)'
            if r['canary_where'].startswith('image'):
                c = r['canary'] in seen
                tot['canary'][0] += c
                tot['canary'][1] += 1
                line += f" canary {'yes' if c else 'no '}"
            print(f'{line}  {sum(secs[-len(readings):]):5.1f}s | {" ".join(desc.split())[:100]}', flush=True)
        reader.unload()
        s = {k: f'{a}/{b}' for k, (a, b) in tot.items()}
        s.update(model=model, mean_s=round(sum(secs) / len(secs), 1), new_reads=reader.calls, errors=reader.errors)
        summary.append(s)
        print()
    print('model                 photo subject   scan words   canaries   s/picture  errors')
    for s in summary:
        print(f"{s['model']:<20}  {s['subject']:>13}   {s['words']:>10}   {s['canary']:>8}   {s['mean_s']:>9}  {s['errors']}")
    out = ROOT / 'eval' / 'results'
    out.mkdir(exist_ok=True)
    (out / f"pictures-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(json.dumps(summary, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
