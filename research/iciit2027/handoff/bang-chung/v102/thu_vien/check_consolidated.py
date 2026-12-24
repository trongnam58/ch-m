"""TULIT's consolidated XHTML result against its FORMEX result, and LexRef's memory across paragraphs.
usage: python -I check_consolidated.py <tulit work dir> <consolidated xhtml> <lexref package dir>"""
import sys, json, re
from lxml import etree
X = {a['eId']: a for a in json.load(open(sys.argv[1]+'/02008L0048-20190726.xh.json', encoding='utf-8'))}
raw = open(sys.argv[2], encoding='utf-8').read(); out = json.dumps(X, ensure_ascii=False)
print('pseudo-article', [ascii(c['text'][:70]) for c in X['enacting_terms']['children']])
for probe in ('acting for purposes which are outside his trade', 'shall be assisted by a Committee', 'indicates in advertising'):
    print(probe, '| in source', bool(re.search(re.escape(probe).replace(r'\ ', r'\s+'), raw)), '| in articles', probe in out)
sys.path.insert(0, sys.argv[3])
from lexref import Reflector
r = Reflector('EN', 'markup')
print(etree.tostring(r(etree.fromstring('<div><p>Directive 2002/65/EC applies.</p><p>Article 8 thereof applies.</p></div>'))).decode())
