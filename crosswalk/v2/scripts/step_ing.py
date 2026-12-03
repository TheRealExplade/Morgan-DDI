import sys;sys.path.insert(0,'.')
from xwlib import *
from concurrent.futures import ThreadPoolExecutor
db,syn,drugs,byrx=store()
rxs=sorted({str(v['rxcui']) for v in drugs.values() if v['rxcui']})
def f(r):
    j=get(f'https://rxnav.nlm.nih.gov/REST/rxcui/{r}/related.json?tty=IN')
    ing=[]
    for g in ((j or {}).get('relatedGroup') or {}).get('conceptGroup') or []:
        for c in g.get('conceptProperties') or []: ing.append(c['rxcui'])
    return r,ing
with ThreadPoolExecutor(8) as ex: out=dict(ex.map(f,rxs))
json.dump(out,open('store_ingredients.json','w')); print(len(out),sum(1 for v in out.values() if v))
