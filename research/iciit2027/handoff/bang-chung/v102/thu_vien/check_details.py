"""Where TULIT loses numbers/words, and how LexRef behaves on a whole directive.
usage: python -I check_details.py <tulit work dir> <lexref package dir>"""
import sys, re, json
from pathlib import Path
from collections import Counter
from lxml import etree
w = Path(sys.argv[1])
for d in ('32008L0048','02008L0048-20190726','32014L0017','32023L2225'):
    j = json.load(open(w/d/'tulit.json', encoding='utf-8'))
    act = next(f for f in (w/d).glob('*.xml') if etree.parse(str(f)).getroot().tag in ('ACT','CONS.ACT'))
    en = etree.parse(str(act)).getroot().find('.//ENACTING.TERMS')
    arts = [a for a in en.iter('ARTICLE') if not a.xpath('ancestor::QUOT.S')]
    bad = []
    for a, t in zip(arts, j['articles']):
        src = [(p.findtext('NO.PARAG') or '').strip().rstrip('.') for p in a.xpath('.//PARAG[not(ancestor::QUOT.S)]')]
        got = [c['eId'][4:] for c in t['children'] if c['eId'].startswith('par_')]
        if src != got: bad.append((t['eId'], src, got, 'quotes' if a.xpath('.//QUOT.S|.//QUOT.START') else ''))
    print(d, 'articles with lost paragraph numbers:', bad)
def T(o): return ' '.join(c['text'] for c in o['children'])
F = json.load(open(w/'02008L0048-20190726'/'tulit.json', encoding='utf-8'))['articles']
X = json.load(open(w/'02008L0048-20190726.xh.json', encoding='utf-8'))
W = lambda s: Counter(re.findall(r'\w+', s))
for f, x in zip(F, X):
    m = W(T(f)) - W(T(x))
    if sum(m.values()) > 3: print('XHTML consolidated', f['eId'], x['eId'], 'missing words', sum(m.values()), list(m)[:12])
sys.path.insert(0, sys.argv[2])
from lexref import Reflector
r = Reflector('EN', 'annotate', document_context='/eu/32008L0048'); n = crash = seen = 0; Reflector.reset()
for a in json.load(open(w/'32008L0048'/'tulit.json', encoding='utf-8'))['articles']:
    for c in a['children']:
        seen += 1
        try: n += len(r(c['text'])[0]['references'])
        except Exception as e: crash += 1; print('LexRef crash', a['eId'], c['eId'], type(e).__name__, e)
print('LexRef on 2008/48 body: units', seen, 'references', n, 'crashes', crash, 'units flagged problematic', len(r.problematics))
for p in r.problematics[:6]: print('   flagged:', p[:160])
