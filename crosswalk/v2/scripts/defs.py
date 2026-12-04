import sys;sys.path.insert(0,'.')
from xwlib import *
db,syn,drugs,byrx=store(); m,occ=tokens()
res=json.load(open(META+'/crosswalk_v1/crosswalk.json'))['tokens']
allc={r[0] for r in db.execute('select distinct drug_key from property_claims')}
met={r[0] for r in db.execute("select distinct drug_key from property_claims where field like 'cyp_%' or field like 'transporter_%'")}
print('characterised drugs: any claim',len(allc),'metabolic',len(met))
def keys_before(s): return set().union(*[syn[t] for t in s if t in syn]) if any(t in syn for t in s) else None
def keys_after_lax(s):
    ks=set()
    for t in s:
        if res[t]['kind']=='drug': ks|=set(res[t]['keys'])
    return ks or None
def keys_after_strict(s):
    ks=[res[t]['kind'] for t in s]
    if 'out_of_scope' in ks: return None
    rel=[t for t,k in zip(s,ks) if k not in('composite','non_entity')]
    if not rel or any(res[t]['kind'] not in('drug','class') for t in rel): return None
    d=[t for t in rel if res[t]['kind']=='drug']
    if not d: return None
    return set().union(*[set(res[t]['keys']) for t in d])
def count(fn):
    a=b_any=b_met=0; bs_any=bs_met=0
    for v in m.values():
        if len(v['sides'])!=2: continue
        k=[fn(s) for s in v['sides']]
        if None in k: continue
        a+=1
        for S,name in((allc,'any'),(met,'met')):
            anyc=all(x&S for x in k)
            if name=='any': b_any+=anyc
            else: b_met+=anyc
    return a,b_any,b_met
for n,fn in(('before lax (any store-exact token per side)',keys_before),('after lax (any resolved drug token per side)',keys_after_lax),('after strict (final side logic)',keys_after_strict)):
    print(n,'(a) resolve | (b) both characterised any-claim | metabolic-claim:',count(fn))
print('--- variants for 290')
cov={r[0] for r in db.execute("select distinct drug_key from property_coverage where coverage!='none'")}
print('drugs with coverage!=none',len(cov))
for n,fn in(('before',keys_before),('after-lax',keys_after_lax),('after-strict',keys_after_strict)):
    for sn,S in(('claims',allc),('coverage',cov)):
        mono=0;pairs=set();allk=0
        for v in m.values():
            if len(v['sides'])!=2: continue
            k=[fn(s) for s in v['sides']]
            if None in k: continue
            if all(x&S for x in k): mono+=1
            if all(x and x<=S for x in k): allk+=1
            ps={frozenset((a,b)) for a in k[0]&S for b in k[1]&S if a!=b}
            pairs|=ps
        print(n,sn,'monographs(any key)',mono,'monographs(all keys)',allk,'distinct key-pairs',len(pairs))
