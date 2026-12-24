"""Run LexRef 1.1 (PyPI wheel, unpacked) offline on fixed sentences.
usage: python -I lexref_run.py <dir holding the lexref package>"""
import sys, socket
sys.path.insert(0, sys.argv[1])
def _no(*a, **k): raise OSError('network blocked')
socket.socket.connect = _no
from lexref import Reflector
S = ["points (a) to (c) of Article 4(2)",
"only Articles 1 to 4, 6, 7 and 9, Article 10(1), points (a) to (h) and (l) of Article 10(2), Article 10(4)",
"Article 2(2a)",
"Article 5a(1) to (4) and Article 7 of Decision 1999/468/EC",
"Article 8 thereof",
"Directive 2002/65/EC, and in particular Article 8 thereof",
"the second sentence of Article 18(1)",
"point (c) of Part II of Annex I",
"paragraph 1",
"the first subparagraph of paragraph 2",
"points (a)(i) and (b) of paragraph 2",
"Article 4(2)(a)(ii) of Directive 2008/48/EC",
"By way of derogation from Article 5(1), paragraphs 2 and 3 shall apply",
"this Article", "Articles 5 and 6 of Regulation (EU) 2016/679"]
CTX = dict(document_context='/eu/32008L0048', container_context=None)
for name, kw in [('no context', {}), ('context 32008L0048', dict(document_context='/eu/32008L0048'))]:
    print('=====', name)
    for s in S:
        Reflector.reset()
        try:
            r = Reflector('EN', 'annotate', **kw)
            out = r([s] if False else s)
            refs = out[0]['references']
            print('\n>', s)
            for x in refs: print('   ', x)
            if not refs: print('    (nothing)')
            if r.problematics: print('    PROBLEMATIC flagged')
        except Exception as e:
            print('\n>', s, '\n    CRASH', type(e).__name__, e)
