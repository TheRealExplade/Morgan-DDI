import sys,hashlib;sys.path.insert(0,'.')
from xwlib import *; from classmap import *
OUTDIR=os.path.expanduser('~/stockleys-meta/crosswalk_v2')  # v1 is frozen; never written here
db,syn,drugs,byrx=store(); m,occ=tokens(); rxr=json.load(open('rx_resolve.json'))
ING=collections.defaultdict(set)
_si=json.load(open('store_ingredients.json'))
for k,v in drugs.items():
    if v['rxcui'] and v['modality']!='mixture':
        for ing in _si.get(str(v['rxcui']),[]): ING[ing].add(k)
INOF=json.load(open('member_ingredients.json'))
def kfr(r):
    ks=set()
    for x in {r}|set(INOF.get(r,[])): ks|=byrx.get(x,set())|ING.get(x,set())
    return ks
characterised={r[0] for r in db.execute('select distinct drug_key from property_claims')}
REJECT_RX={'insulin'}  # generic token matched to one specific product: not exact
def plural_artifact(t): return t.endswith('s') and not t.endswith(('ss','us','is','os','ous'))
def rx_store(t):
    """keys via RxNorm; returns (keys, rxinfo)"""
    v=rxr.get(t) or []
    ks=set()
    for r in v:
        if r['tty']=='BN': continue
        ks|=kfr(r['rxcui']); ks|=syn.get(norm(r['name'] or ''),set())
    return ks,v
def brand_keys(t):
    ks=set()
    for r in rxr.get(t) or []:
        if r['tty']!='BN' or norm(r['name'] or '')!=t: continue
        j=get(f"https://rxnav.nlm.nih.gov/REST/rxcui/{r['rxcui']}/related.json?tty=IN")
        for g in ((j or {}).get('relatedGroup') or {}).get('conceptGroup') or []:
            for c in g.get('conceptProperties') or []:
                ks|=kfr(c['rxcui'])|syn.get(norm(c['name']),set())
    return ks
def uk_key(t):
    cands=[]
    if t in UK_US_CURATED and UK_US_CURATED[t]!=t: cands.append(('curated',UK_US_CURATED[t]))
    for a,b in ORTHO:
        if a in t: cands.append(('orthography',t.replace(a,b)))
    for kind,u in cands:
        if syn.get(norm(u)): return kind,u,syn[norm(u)]
    return None
# class members
COMBO_DROPPED=[]   # {class,spec,product,ingredient}: reported, never silently lost
COMBO_SPEC={'C09B','C09D','G03AA','G03AB','G03A'}   # class codes that ARE combination groups
import csv
RESCUE=[r for r in csv.DictReader(open(OUTDIR+'/rescue_list.csv'))]
def spec_members(system,cid):
    rela='ATC' if system=='ATC' else 'DailyMed'
    j=get(f'https://rxnav.nlm.nih.gov/REST/rxclass/classMembers.json?classId={cid}&relaSource={rela}') or {}
    single=set();combo=[];n=0
    for x in (j.get('drugMemberGroup') or {}).get('drugMember') or []:
        c=x['minConcept']; n+=1; ks=kfr(c['rxcui'])|syn.get(norm(c['name']),set())
        if c.get('tty')=='MIN' or len(INOF.get(c['rxcui'],[]))>1: combo.append((c,ks))
        else: single|=ks
    return single,combo,n
def class_members(tok,specs):
    # rule B (approved 2026-12-02): only single-ingredient entries define membership. A combination entry
    # keeps an ingredient only if (a) the class code is itself a combination group and the token has no plain
    # sibling, or (b) the ingredient is also a single-ingredient member of the class (any spec of the token).
    S={c:spec_members(s,c) for s,c in specs}
    single=set().union(*[v[0] for v in S.values()]); n=sum(v[2] for v in S.values())
    has_plain=any(c not in COMBO_SPEC for s,c in specs); ks=set(single)
    for s,c in specs:
        for prod,pk in S[c][1]:
            keep=pk if (c in COMBO_SPEC and not has_plain) else pk&single
            ks|=keep
            for k in pk-keep: COMBO_DROPPED.append(dict(klass=tok,spec=c,product=prod['name'],ingredient=drugs[k]['name'],drug_key=k,rescued=False))
    return ks,n
CL={}
for tok,specs in CLASS_MAP.items():
    ks,n=class_members(tok,specs)
    CL[tok]=dict(classes=[f'{s}:{c}' for s,c in specs],n_rxnorm_members=n,members=sorted(ks))
for r in RESCUE:   # reviewed rescue list: pharmacologically a member, listed only via combinations
    ks=syn.get(norm(r['drug']),set())&set(drugs); assert ks,('rescue drug not in store',r)
    assert r['class'] in CL,('rescue class unknown',r)
    CL[r['class']]['members']=sorted(set(CL[r['class']]['members'])|ks)
    for d in COMBO_DROPPED:
        if d['klass']==r['class'] and d['ingredient'].lower()==r['drug'].lower(): d['rescued']=True
SUFFIXES=[' and related drugs',' or related drugs']
def class_of(t):
    for s in SUFFIXES:
        if t.endswith(s) and t[:-len(s)] in CL: return t[:-len(s)],'suffix:and related drugs'
    if t in CL: return t,'exact'
    return None
res={};additions=[]
for t in sorted(occ):
    r={'occ':occ[t]}
    if t in OUT_OF_SCOPE: r['kind']='out_of_scope'
    elif t in NON_ENTITY: r['kind']='non_entity'
    elif t in syn: r.update(kind='drug',via='store_exact',keys=sorted(syn[t]))
    else:
        done=False
        ks,v=rx_store(t)
        if ks and not plural_artifact(t) and t not in CL and t not in REJECT_RX:
            r.update(kind='drug',via='rxnorm',keys=sorted(ks),rxnorm=[x['name'] for x in v][:2]); done=True
        elif (t in rxr) and rxr[t] and any(x['tty']=='BN' for x in rxr[t]):
            bk=brand_keys(t)
            if bk: r.update(kind='drug',via='rxnorm_brand_tradename_of',keys=sorted(bk)); done=True
        if not done:
            u=uk_key(t)
            if u and not plural_artifact(t) and t not in CL:
                r.update(kind='drug',via='uk_inn:'+u[0],us_name=u[1],keys=sorted(u[2])); done=True
        if not done:
            c=class_of(t)
            if c: r.update(kind='class',class_key=c[0],how=c[1]); done=True
        if not done:
            # "<drug> <class>" heading form: longest class suffix whose prefix resolves to a drug
            for i in range(1,len(t.split())):
                pre=' '.join(t.split()[:i]); suf=' '.join(t.split()[i:])
                if suf in CL or suf in {k for k in CL}:
                    pk=syn.get(pre) or (rx_store(pre)[0] if pre in rxr else set()) or (uk_key(pre) and uk_key(pre)[2])
                    if pk: r.update(kind='drug',via='drug_plus_class_heading',keys=sorted(pk),class_key=suf); done=True;break
        if not done:
            if ' or ' in t or ' and ' in t or ' with ' in t: r['kind']='composite'
            elif plural_artifact(t) and rxr.get(t): r['kind']='class_like_undefined'
            elif rxr.get(t): r['kind']='rxnorm_only_not_in_store'; r['rxnorm']=[x['name'] for x in rxr[t]][:1]
            else: r['kind']='unmapped'
    if r.get('via') in ('rxnorm','rxnorm_brand_tradename_of') or str(r.get('via','')).startswith('uk_inn'): additions.append((t,r))
    res[t]=r
# monograph pair classification
def side_kind(tokens_):
    ks=[res[t]['kind'] for t in tokens_]
    return ks
cnt=collections.Counter(); pair_unmapped_tok=collections.Counter()
for mid,v in m.items():
    if len(v['sides'])!=2: cnt['single_side']+=1; continue
    kinds=[]
    for side in v['sides']:
        ks=[res[t]['kind'] for t in side]
        if any(k in('out_of_scope',) for k in ks): kinds.append('out_of_scope')
        elif all(k=='drug' for k in ks): kinds.append('drug')
        elif all(k=='class' for k in ks): kinds.append('class')
        elif ks and all(k in('drug','class') for k in ks): kinds.append('mixed_drug_class_tokens')
        else:
            kinds.append('unmapped')
            for t,k in zip(side,ks):
                if k not in('drug','class'): pair_unmapped_tok[(t,k)]+=1
    kk=tuple(sorted(kinds))
    cnt[{('drug','drug'):'drug_drug',('class','drug'):'class_drug',('class','class'):'class_class'}.get(kk,'other:'+'+'.join(kk))]+=1
out=dict(tokens=res,class_defs=CL)
os.makedirs(OUTDIR,exist_ok=True)
json.dump(COMBO_DROPPED,open(OUTDIR+'/combo_dropped.json','w'),indent=1)
blob=json.dumps(out,sort_keys=True,separators=(',',':'))
open(OUTDIR+'/crosswalk.json','w').write(blob)
sha=hashlib.sha256(blob.encode()).hexdigest()
json.dump(dict(adds=[(t,r) for t,r in additions]),open('additions.json','w'),indent=1)
json.dump({'sha':sha,'pairs':cnt,'tok':{k:sum(1 for r in res.values() if r['kind']==k) for k in set(r['kind'] for r in res.values())},
 'tok_occ':{k:sum(r['occ'] for r in res.values() if r['kind']==k) for k in set(r['kind'] for r in res.values())},
 'unmapped_by_tok':[[t,k,n] for (t,k),n in pair_unmapped_tok.most_common()]},open('summary.json','w'),indent=1)
print(sha); print(dict(cnt)); print({k:sum(1 for r in res.values() if r['kind']==k) for k in set(r['kind'] for r in res.values())})
print('classes with 0 store members',[k for k,v in CL.items() if not v['members']])
