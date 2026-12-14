"""Scenario stress harness: runs ddiplus.analyse over 222 drug scenarios (known interactions, direction, intended co-administration,
controls, name handling, multi-drug, new drugs) and records outcomes plus invariant checks.

    python scripts/scenario_stress.py results/scenario_stress.json     (run from the repo root)
"""
import json, sys, time, re, warnings, os
warnings.filterwarnings("ignore")
sys.path.insert(0, ".")
from ddiplus import analyse as A
from ddiplus.ground import violates_phrase_guard

S = []  # (group, names, expect dict)
def add(g, names, **kw): S.append((g, names, kw))

# A. Well-known clinically significant interactions: expect SOME signal (documented tier 1 or a derived finding).
A_PAIRS = """warfarin fluconazole|warfarin aspirin|warfarin amiodarone|warfarin rifampin|warfarin ciprofloxacin|warfarin metronidazole
simvastatin clarithromycin|simvastatin itraconazole|simvastatin gemfibrozil|atorvastatin clarithromycin|lovastatin ketoconazole|simvastatin amiodarone
digoxin amiodarone|digoxin verapamil|digoxin quinidine|digoxin clarithromycin
sildenafil nitroglycerin|sildenafil ritonavir|tadalafil isosorbide mononitrate|sildenafil ketoconazole
fluoxetine tramadol|sertraline linezolid|phenelzine fluoxetine|selegiline sertraline|paroxetine tamoxifen|fluoxetine codeine
clopidogrel omeprazole|clopidogrel fluconazole|clopidogrel ticlopidine
methotrexate trimethoprim|methotrexate ibuprofen|methotrexate probenecid
lithium ibuprofen|lithium hydrochlorothiazide|lithium lisinopril
theophylline ciprofloxacin|theophylline fluvoxamine|theophylline erythromycin
tacrolimus ketoconazole|cyclosporine ketoconazole|tacrolimus rifampin|cyclosporine rifampin
carbamazepine erythromycin|carbamazepine verapamil|carbamazepine fluoxetine|phenytoin fluconazole|valproic acid carbamazepine|phenytoin isoniazid
midazolam ketoconazole|midazolam ritonavir|triazolam itraconazole|diazepam omeprazole|alprazolam ketoconazole
morphine diazepam|oxycodone alprazolam|fentanyl ritonavir|oxycodone ketoconazole|methadone fluconazole
amiodarone sotalol|haloperidol amiodarone|quinidine sotalol|ondansetron haloperidol|citalopram clarithromycin
spironolactone lisinopril|enalapril potassium chloride|losartan spironolactone|lisinopril ibuprofen|furosemide gentamicin
ibuprofen aspirin|naproxen warfarin|ketorolac aspirin|diclofenac warfarin
metformin cimetidine|glipizide fluconazole|glyburide ciprofloxacin|insulin propranolol|rosiglitazone gemfibrozil
verapamil metoprolol|diltiazem metoprolol|verapamil simvastatin|amlodipine simvastatin
allopurinol azathioprine|allopurinol mercaptopurine|azathioprine febuxostat
isoniazid rifampin|rifampin oral contraceptive|ethinyl estradiol rifampin
levothyroxine calcium carbonate|levothyroxine omeprazole|ciprofloxacin calcium carbonate|tetracycline calcium carbonate
tamoxifen fluoxetine|colchicine clarithromycin|colchicine cyclosporine|apixaban ketoconazole|rivaroxaban ritonavir|dabigatran verapamil
ergotamine ritonavir|pimozide clarithromycin|terfenadine ketoconazole|cisapride erythromycin""".replace("\n", "|").split("|")
for p in A_PAIRS:
    a = p.split()
    # two-word drug names
    if p.startswith("valproic acid"): names = ["valproic acid", "carbamazepine"]
    elif p.startswith("isosorbide"): names = a
    elif "isosorbide mononitrate" in p: names = ["tadalafil", "isosorbide mononitrate"]
    elif "oral contraceptive" in p: names = ["rifampin", "ethinyl estradiol"]
    elif "calcium carbonate" in p: names = [a[0], "calcium carbonate"]
    elif "potassium chloride" in p: names = [a[0], "potassium chloride"]
    else: names = a[:2]
    add("A_known", names, expect="signal")

# B. Direction checks: (perpetrator, victim) must match a derived PK finding if one is reported.
for perp, vic in [("ketoconazole","simvastatin"),("fluconazole","warfarin"),("rifampin","warfarin"),("clarithromycin","simvastatin"),
                  ("fluvoxamine","theophylline"),("ritonavir","midazolam"),("carbamazepine","warfarin"),("itraconazole","midazolam"),
                  ("ciprofloxacin","theophylline"),("amiodarone","warfarin"),("quinidine","digoxin"),("rifampin","midazolam"),
                  ("paroxetine","codeine"),("fluoxetine","metoprolol"),("erythromycin","carbamazepine"),("phenytoin","warfarin"),
                  ("gemfibrozil","simvastatin"),("omeprazole","clopidogrel"),("cimetidine","theophylline"),("verapamil","digoxin")]:
    add("B_direction", [vic, perp], expect="direction", perp=perp, vic=vic)  # victim typed first on purpose (order must not matter)

# C. Deliberate co-administration: framing should be intended_effect where curated.
for names in [["ritonavir","lopinavir"],["ritonavir","nirmatrelvir"],["cobicistat","atazanavir"],["carbidopa","levodopa"],
              ["amoxicillin","clavulanic acid"],["ritonavir","darunavir"],["cobicistat","elvitegravir"],["probenecid","penicillin g"]]:
    add("C_intended", names, expect="intended_check")

# D. Pairs with no strong reason to interact: absence must use a permitted phrasing; any signal is flagged for review.
D = [("metformin","amoxicillin"),("acetaminophen","cetirizine"),("loratadine","pantoprazole"),("montelukast","metformin"),
     ("atenolol","cetirizine"),("amoxicillin","loratadine"),("pantoprazole","cetirizine"),("levothyroxine","cetirizine"),
     ("sertraline","amoxicillin"),("amlodipine","amoxicillin"),("metformin","loratadine"),("atorvastatin","cetirizine"),
     ("ranitidine","loratadine"),("albuterol","amoxicillin"),("prednisone","loratadine"),("gabapentin","amoxicillin"),
     ("lisinopril","cetirizine"),("hydrochlorothiazide","loratadine"),("escitalopram","cetirizine"),("tamsulosin","amoxicillin"),
     ("famotidine","loratadine"),("zolpidem","amoxicillin"),("doxycycline","cetirizine"),("fexofenadine","metformin"),
     ("rosuvastatin","cetirizine"),("meloxicam","loratadine"),("cephalexin","cetirizine"),("benzonatate","amoxicillin"),
     ("levocetirizine","pantoprazole"),("simvastatin","cetirizine")]
for a, b in D: add("D_unlikely", [a, b], expect="absence_ok")

# E. Name handling and robustness.
E = [(["Coumadin","fluconazole"],"brand"),(["Lipitor","clarithromycin"],"brand"),(["Bactrim","warfarin"],"combo-brand"),(["Zocor","itraconazole"],"brand"),
     (["warfarin","fluconazol"],"typo"),(["warfarine","aspirin"],"typo"),(["simvastatine","clarithromycin"],"typo"),(["amiodaron","digoxin"],"typo"),
     (["Warfarin","ASPIRIN"],"case"),(["  warfarin  ","aspirin"],"whitespace"),(["warfarin sodium","aspirin"],"salt"),(["metoprolol tartrate","verapamil"],"salt"),
     (["warfarin","warfarin"],"duplicate"),(["warfarin"],"single"),([],"empty"),(["warfarin",""],"blank-name"),(["asdfghjk","warfarin"],"nonsense"),
     (["xyz123","qwerty"],"both-nonsense"),(["warfarin","aspirin; DROP TABLE drugs;--"],"sqli"),(["<script>alert(1)</script>","warfarin"],"xss"),
     (["warfarin","a"*200],"very-long"),(["warfarin","aspirín"],"accent"),(["ibuprofen","paracetamol"],"alias-paracetamol"),(["adrenaline","propranolol"],"alias-adrenaline"),
     (["acetaminophen","warfarin"],"us-name"),(["paracetamol","warfarin"],"uk-name"),(["rifampicin","warfarin"],"alias-rifampicin"),(["frusemide","gentamicin"],"alias-frusemide"),
     (["st john's wort","cyclosporine"],"herb"),(["grapefruit juice","simvastatin"],"food"),(["alcohol","metronidazole"],"ethanol"),(["ethanol","diazepam"],"ethanol2"),
     (["adalimumab","methotrexate"],"biologic"),(["infliximab","azathioprine"],"biologic"),(["insulin glargine","propranolol"],"biologic-insulin"),(["heparin","warfarin"],"macro")]
for names, tag in E: add("E_names", names, expect="robust", tag=tag)

# F. Multi-drug lists (3-8): pair enumeration only; no combined score.
F = [["warfarin","fluconazole","aspirin"],["simvastatin","clarithromycin","amlodipine","digoxin"],
     ["fluoxetine","tramadol","ondansetron","linezolid"],["lithium","lisinopril","ibuprofen","hydrochlorothiazide","furosemide"],
     ["tacrolimus","ketoconazole","rifampin","prednisone"],["midazolam","ritonavir","fentanyl","ketoconazole","diazepam"],
     ["metformin","lisinopril","atorvastatin","aspirin","metoprolol","amlodipine"],
     ["warfarin","amiodarone","digoxin","furosemide","spironolactone","carvedilol","atorvastatin","omeprazole"],
     ["carbamazepine","phenytoin","valproic acid","lamotrigine"],["clopidogrel","omeprazole","aspirin","warfarin"],
     ["sertraline","tramadol","ondansetron"],["methotrexate","trimethoprim","ibuprofen","omeprazole"],
     ["amoxicillin","cetirizine","loratadine"],["verapamil","metoprolol","digoxin","simvastatin"],
     ["citalopram","haloperidol","ondansetron","amiodarone","clarithromycin"]]
for names in F: add("F_multi", names, expect="multi")

# G. Newer / sparsely documented drugs: exercises the cold-start (P1) route.
G = [("sotorasib","ketoconazole"),("tezacaftor","rifampin"),("lemborexant","fluconazole"),("ubrogepant","ketoconazole"),
     ("lasmiditan","fluoxetine"),("voxelotor","rifampin"),("selpercatinib","omeprazole"),("pexidartinib","itraconazole"),
     ("tucatinib","rifampin"),("maribavir","carbamazepine"),("belumosudil","omeprazole"),("avacopan","itraconazole")]
for a, b in G: add("G_newdrug", [a, b], expect="any")

BAD = re.compile(r"\bno interaction(?! record)\b|\bsafe\b|no interaction expected|\bno known interaction", re.I)
ENGINE_FIELDS = ("absence", "why", "template", "summary", "tier_meaning", "direction_notes", "disagreements")

def eng_text(p):
    out = []
    for k in ENGINE_FIELDS:
        v = p.get(k)
        if v: out.append(json.dumps(v, default=str))
    return " ".join(out)

def invariants(r):
    issues = []
    for p in r.get("pairs", []):
        names = p.get("names") or []
        if len(names) == 2 and names[0] > names[1] and p.get("pair_key") and list(p["pair_key"]) != sorted(p["pair_key"]):
            issues.append("pair_key unsorted")
        for t in p.get("tiers", []):
            if t not in (1, 2, 3, 4): issues.append(f"bad tier {t}")
        txt = eng_text(p)
        m = BAD.search(txt)
        if m: issues.append(f"forbidden phrasing '{m.group(0)}'")
        if "dk_unresolved" in json.dumps(p.get("pair_key", ""), default=str): issues.append("unresolved key in pair")
        for f in p.get("findings") or []:
            if not f.get("citation") or "TODO" in str(f.get("citation")).upper() or "placeholder" in str(f.get("citation")).lower():
                issues.append(f"finding {f.get('rule_id')} lacks real citation")
            if not f.get("premises"): issues.append(f"finding {f.get('rule_id')} has no premises")
    return issues

def summarise(names, r, secs):
    pairs = []
    for p in r.get("pairs", []):
        d = p.get("documented") or {}
        pairs.append({"names": p.get("names"), "tiers": p.get("tiers"), "doc": d.get("status"), "doc_tier": d.get("tier"),
                      "findings": [{"rule": f.get("rule_id"), "mech": f.get("mechanism"), "perp": f.get("perpetrator"), "vic": f.get("victim"),
                                    "framing": f.get("framing")} for f in (p.get("findings") or [])],
                      "p1": len(p.get("p1") or []), "absence": p.get("absence"), "overall": p.get("overall_status"),
                      "supplement": bool((p.get("supplement") or {}).get("documented") or (p.get("supplement") or {}).get("routes")),
                      "lit": len((p.get("literature") or {}).get("passages") or []),
                      "disagreements": p.get("disagreements")})
    return {"names": names, "error": r.get("error"), "inputs": [(i.get("typed"), i.get("status"), i.get("canonical")) for i in r.get("inputs", [])],
            "pairs": pairs, "issues": invariants(r), "secs": round(secs, 2)}

if __name__ == "__main__":
    out = []
    t0 = time.time()
    for i, (g, names, kw) in enumerate(S):
        t = time.time()
        try:
            r = A.analyse(names)
            res = summarise(names, r, time.time() - t)
        except Exception as e:
            res = {"names": names, "exception": f"{type(e).__name__}: {e}", "pairs": [], "issues": ["EXCEPTION"], "secs": round(time.time() - t, 2)}
        res.update(group=g, expect=kw, idx=i)
        out.append(res)
        if i % 20 == 0: print(i, len(S), round(time.time() - t0), "s", flush=True)
    json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)
    print("done", len(out), "scenarios", round(time.time() - t0), "s")
