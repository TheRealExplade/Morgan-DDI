import sys,hashlib;sys.path.insert(0,'.')
from xwlib import *
db,syn,drugs,byrx=store(); m,occ=tokens()
raw=open(META+'/crosswalk_v1/crosswalk.json').read(); X=json.loads(raw); res=X['tokens']; CL=X['class_defs']
sha=hashlib.sha256(raw.encode()).hexdigest()
def side_kind(side):
    ks=[res[t]['kind'] for t in side]
    if 'out_of_scope' in ks: return 'out_of_scope',None
    rel=[(t,k) for t,k in zip(side,ks) if k not in('composite','non_entity')]
    if not rel: return 'non_entity',None
    bad=[(t,k) for t,k in rel if k not in('drug','class')]
    if bad: return 'unmapped',bad
    return ('drug' if any(k=='drug' for t,k in rel) else 'class'),None
cnt=collections.Counter(); blk=collections.Counter(); tokn=collections.Counter()
for v in m.values():
    if len(v['sides'])!=2: cnt['single_side_headings']+=1; continue
    kinds=[];
    for s in v['sides']:
        k,b=side_kind(s); kinds.append(k)
        if b:
            for t,kk in b: blk[t]+=1
    ks=tuple(sorted(kinds))
    nm={('drug','drug'):'drug_drug',('class','drug'):'class_drug',('class','class'):'class_class'}
    if ks in nm: cnt[nm[ks]]+=1
    elif 'non_entity' in ks: cnt['non_entity_involved']+=1
    elif 'out_of_scope' in ks: cnt['out_of_scope_involved']+=1
    else: cnt['unmapped_involved']+=1
print('crosswalk sha256',sha); print(dict(cnt), sum(cnt.values()))
# unmapped by token: tokens (kind unmapped/rxnorm_only) blocking pairs
kinds=collections.Counter(res[t]['kind'] for t in blk)
print('blocking tokens by kind',dict(kinds),'distinct',len(blk))
print('top blocking',[(t,res[t]['kind'],n) for t,n in blk.most_common(25)])
print('token kinds',collections.Counter(r['kind'] for r in res.values()))
print('via',collections.Counter(r.get('via') for r in res.values() if r['kind']=='drug'))
print('lithium',res['lithium'])
print('store lithium-ish', [(k,v['name']) for k,v in drugs.items() if 'lith' in v['name'].lower()], [n for n in syn if 'lithium' in n])
chars={r[0] for r in db.execute('select distinct drug_key from property_claims')}
print('class members in store/characterised',{k:(len(v['members']),len(set(v['members'])&chars)) for k,v in list(CL.items())[:0]})
print('classes zero store members',[k for k,v in CL.items() if not v['members']], 'zero characterised',[k for k,v in CL.items() if not set(v['members'])&chars])
json.dump(dict(sha=sha,pairs=cnt,blocking=blk.most_common()),open('summary2.json','w'),indent=1)
