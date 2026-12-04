import sys,hashlib;sys.path.insert(0,'.')
from xwlib import *
db,syn,drugs,byrx=store(); m,occ=tokens()
X=json.load(open(META+'/crosswalk_v1/crosswalk.json')); res=X['tokens']
chars={r[0] for r in db.execute('select distinct drug_key from property_claims')}
rows=[]
for t,r in sorted(res.items()):
    if r['kind']=='drug' and r['via'] in('rxnorm','rxnorm_brand_tradename_of') or str(r.get('via','')).startswith('uk_inn'):
        rows.append((t,r['via'],';'.join(drugs[k]['name'] for k in r['keys']),r['occ'],int(any(k in chars for k in r['keys']))))
open(META+'/crosswalk_v1/additions_for_review.tsv','w').write('token\tvia\tstore_drug\toccurrences\tcharacterised\n'+'\n'.join('\t'.join(map(str,x)) for x in rows)+'\n')
for x in rows: print(f"{x[0]} -> {x[2]} [{x[1].replace('rxnorm','rx').replace('_brand_tradename_of','brand')}]{'' if x[4] else ' (uncharacterised)'}")
print(len(rows))
# heading-form drug count
print('heading form',sum(1 for r in res.values() if r.get('via')=='drug_plus_class_heading'))
# unmapped-by-token table
