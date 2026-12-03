import sys;sys.path.insert(0,'.')
from xwlib import *
db,syn,drugs,byrx=store(); m,occ=tokens()
out={}
for t in sorted(occ):
    if t in syn: continue
    j=get('https://rxnav.nlm.nih.gov/REST/rxcui.json?name='+urllib.parse.quote(t)+'&search=1')
    ids=((j or {}).get('idGroup') or {}).get('rxnormId') or []
    rec=[]
    for r in ids:
        p=get(f'https://rxnav.nlm.nih.gov/REST/rxcui/{r}/properties.json')
        pr=(p or {}).get('properties') or {}
        rec.append(dict(rxcui=r,name=pr.get('name'),tty=pr.get('tty')))
    out[t]=rec
json.dump(out,open('rx_resolve.json','w'))
print(len(out),sum(1 for v in out.values() if v))
