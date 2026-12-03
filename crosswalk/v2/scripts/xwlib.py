import json,re,sqlite3,collections,urllib.parse,urllib.request,os,time,hashlib
META=os.path.expanduser('~/stockleys-meta'); CACHE=META+'/.cache'
DB='file:/home/banu/Morgan-DDI/data/ddi.sqlite?mode=ro'
def norm(s): return re.sub(r'[^a-z0-9]+',' ',s.lower()).strip()
def get(url):
    key=re.sub(r'[^A-Za-z0-9]+','_',url.split('://')[1] if '://' in url else url).strip('_')
    p=f'{CACHE}/{key}.json'
    if os.path.exists(p):
        try: return json.load(open(p))
        except Exception: pass
    for i in range(4):
        try:
            with urllib.request.urlopen(url,timeout=30) as r: txt=r.read().decode()
            j=json.loads(txt) if txt.strip() else {}
            json.dump(j,open(p,'w')); time.sleep(0.06); return j
        except Exception as e:
            time.sleep(1+i)
    return None
def store():
    db=sqlite3.connect(DB,uri=True)
    syn=collections.defaultdict(set)
    for n,k in db.execute('select name_norm,drug_key from drug_synonyms'): syn[n].add(k)
    drugs={}
    for k,n,rx,st,mod,ids in db.execute('select drug_key,canonical_name,rxcui,structure_status,modality,identity_status from drugs'):
        syn[norm(n)].add(k); drugs[k]=dict(name=n,rxcui=rx,structure=st,modality=mod,identity=ids)
    byrx=collections.defaultdict(set)
    for k,v in drugs.items():
        if v['rxcui']: byrx[str(v['rxcui'])].add(k)
    return db,syn,drugs,byrx
def tokens():
    d=json.load(open(META+'/lookup_index.json'));m=d['monographs']
    occ=collections.Counter(t for v in m.values() for side in v['sides'] for t in side)
    return m,occ
