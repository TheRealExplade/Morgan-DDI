import sys;sys.path.insert(0,'.')
from xwlib import *; from classmap import *
from concurrent.futures import ThreadPoolExecutor
rs=set()
for specs in CLASS_MAP.values():
    for s,c in specs:
        j=get(f"https://rxnav.nlm.nih.gov/REST/rxclass/classMembers.json?classId={c}&relaSource={'ATC' if s=='ATC' else 'DailyMed'}") or {}
        for x in (j.get('drugMemberGroup') or {}).get('drugMember') or []: rs.add(x['minConcept']['rxcui'])
for v in json.load(open('rx_resolve.json')).values():
    for r in v: rs.add(r['rxcui'])
print(len(rs),flush=True)
def f(r):
    j=get(f'https://rxnav.nlm.nih.gov/REST/rxcui/{r}/related.json?tty=IN')
    return r,[c['rxcui'] for g in ((j or {}).get('relatedGroup') or {}).get('conceptGroup') or [] for c in g.get('conceptProperties') or []]
with ThreadPoolExecutor(8) as ex: out=dict(ex.map(f,sorted(rs)))
json.dump(out,open('member_ingredients.json','w')); print('done',len(out))
