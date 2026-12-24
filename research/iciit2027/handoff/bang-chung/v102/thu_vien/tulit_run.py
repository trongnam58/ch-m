"""Run TULIT offline on FORMEX zips / XHTML and compare with counts taken straight from the source.
usage: python -I tulit_run.py <src dir> <work dir>"""
import sys, os, re, json, zipfile, socket, difflib, traceback
from collections import Counter
from pathlib import Path
def _no(*a, **k): raise OSError('network blocked')
socket.socket.connect = _no
from lxml import etree
from tulit.parser.registry import get_parser_registry
src, work = Path(sys.argv[1]), Path(sys.argv[2]); reg = get_parser_registry()
words = lambda s: re.findall(r'\w+', s or '')
def alltext(o):
    if isinstance(o, dict): return ' '.join(alltext(v) for k, v in o.items() if k in ('text','heading','num','children','conclusion_text','signature','place','date','signatory','title','signatories'))
    if isinstance(o, list): return ' '.join(map(alltext, o))
    return str(o) if isinstance(o, str) else ''
def summary(p):
    arts = p.articles or []
    ch = [c for a in arts for c in a['children']]
    keys = Counter(k for a in arts for k in a) + Counter('child.'+k for c in ch for k in c)
    print('  articles', len(arts), '| children', len(ch), '| par_', sum(str(c['eId']).startswith('par_') for c in ch),
          '| unp_', sum(str(c['eId']).startswith('unp_') for c in ch))
    print('  separate nodes for point/subpoint:', sum(bool(c.get('children')) for c in ch), '| nested keys', dict(keys))
    print('  recitals', len(p.recitals or []), 'citations', len(p.citations or []), 'chapters', len(p.chapters or []), 'annexes', len(p.annexes or []), [(a['eId'], a['num'], len(a['children'])) for a in p.annexes or []])
    return arts
def body_text(p): return ' '.join(alltext(a['children']) for a in p.articles or [])
def miss(a, b):
    return sum((Counter(words(a)) - Counter(words(b))).values()), sum((Counter(words(b)) - Counter(words(a))).values()), len(words(a))
for z in sorted(src.glob('*.fmx4.zip')):
    if not zipfile.is_zipfile(z): print("\nSKIP, not a zip:", z.name, z.stat().st_size); continue
    d = work / z.name[:-9]; d.mkdir(parents=True, exist_ok=True)
    zf = zipfile.ZipFile(z)
    for i in zf.infolist():
        (d / Path(i.filename).name).write_bytes(zf.read(i))
    print('\n#### FORMEX', z.name)
    act = next(f for f in d.glob('*.xml') if etree.parse(str(f)).getroot().tag in ('ACT', 'CONS.ACT'))
    r = etree.parse(str(act)).getroot(); en = r.find('.//ENACTING.TERMS')
    q = '[not(ancestor::QUOT.S)]'
    n = lambda x: len(en.xpath(x))
    print('  SOURCE articles', n('.//ARTICLE'+q), 'PARAG', n('.//PARAG'+q), 'ITEM', n('.//ITEM'+q), 'ITEM depth1', n('.//ITEM[not(ancestor::ITEM)]'+q), 'depth2+', n('.//ITEM[ancestor::ITEM]'+q),
          'NOTE in body', n('.//NOTE'), 'REF.DOC.OJ body', n('.//REF.DOC.OJ'), 'LIST types', dict(Counter(l.get('TYPE') for l in en.iter('LIST'))))
    try:
        p = reg.create('formex'); p.parse(str(d)); summary(p)
        e2 = etree.fromstring(etree.tostring(en))
        for nt in e2.findall('.//NOTE'):
            par, prev = nt.getparent(), nt.getprevious()
            if prev is not None: prev.tail = (prev.tail or '') + (nt.tail or '')
            else: par.text = (par.text or '') + (nt.tail or '')
            par.remove(nt)
        for t in e2.xpath('.//TI.ART | .//STI.ART | .//DIVISION/TITLE'): t.getparent().remove(t)
        lost, extra, tot = miss(' '.join(e2.itertext()), body_text(p))
        print(f'  body words (notes and titles removed) {tot}, missing {lost}, extra {extra}')
        notes = [' '.join(' '.join(x.itertext()).split()) for x in en.iter('NOTE')]
        out = json.dumps({'a': p.articles}, ensure_ascii=False)
        print('  footnotes kept in article text:', sum(x in out for x in notes), 'of', len(notes))
        json.dump({k: getattr(p, k) for k in ('articles','annexes','recitals','chapters')}, open(d/'tulit.json','w',encoding='utf-8'), ensure_ascii=False, indent=1)
        print('  JSON valid:', getattr(p, 'valid', None))
    except Exception: traceback.print_exc()
for x in sorted(src.glob('*.xhtml')):
    print('\n#### XHTML', x.name)
    try:
        p = reg.create('xhtml'); p.parse(str(x)); summary(p)
        (work/(x.stem+'.xh.json')).write_text(json.dumps(p.articles, ensure_ascii=False, indent=1), encoding='utf-8')
        fx = work/x.stem/'tulit.json'
        if fx.exists():
            f = json.loads(fx.read_text(encoding='utf-8'))
            lost, extra, tot = miss(' '.join(alltext(a['children']) for a in f['articles']), body_text(p))
            print(f'  against FORMEX result: words {tot}, missing {lost}, extra {extra}')
            A = {re.sub(r"\D*(\d+[a-z]*)$", r"\1", a["eId"]): len(a["children"]) for a in f["articles"]}
            B = {a['eId'].replace('art_',''): len(a['children']) for a in p.articles}
            print('  articles whose child count differs:', [(k, A.get(k), B.get(k)) for k in B if A.get(k) != B[k]][:12])
    except Exception: traceback.print_exc()
