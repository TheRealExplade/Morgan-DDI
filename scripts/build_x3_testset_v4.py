"""Build the v4 50-report X3 test set. Run once; the output is frozen (see eval/x3/PASS_CRITERIA_v4.md).

    python scripts/build_x3_testset_v4.py     # writes eval/x3/testset_v4.csv and eval/x3/testset_v4.sha256; refuses to overwrite

Same design as v1/v2, new seed. Excludes the 813 Stockley's pairs, every v1 and v2 pair, and every pair inside a multi-drug QA list,
because all of those were development data for the v4 changes. Refuses to run unless PASS_CRITERIA_v4.md matches its frozen hash.

Strata S1, S2 and S4 are defined only by the upstream engine (DDInter lookup, rules, DrugBank presence), never by literature retrieval or X3.
S3 is a hand-written list of interacting drug classes. No pair may be one of the 813 Stockley's pairs used by the earlier retrieval labels.
"""
import csv, hashlib, itertools, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "eval" / "x3" / "testset_v4.csv"
_crit = ROOT / "eval" / "x3" / "PASS_CRITERIA_v4.md"
if hashlib.sha256(_crit.read_bytes()).hexdigest() != (ROOT / "eval" / "x3" / "PASS_CRITERIA_v4.sha256").read_text().split()[0]:
    sys.exit("PASS_CRITERIA_v4.md does not match its frozen hash; refusing to build.")
if OUT.exists():
    sys.exit(f"{OUT} exists; the test set is frozen. Build a v2 under a new name instead.")

SEED = 20261209
QUOTA = {"S1_documented": 14, "S2_mechanism": 12, "S3_class_level": 12, "S4_no_evidence": 12}
POOL = """warfarin aspirin clopidogrel apixaban rivaroxaban dabigatran heparin simvastatin atorvastatin rosuvastatin pravastatin lovastatin
clarithromycin erythromycin azithromycin fluconazole ketoconazole itraconazole voriconazole posaconazole rifampicin phenytoin carbamazepine
phenobarbital digoxin amiodarone verapamil diltiazem amlodipine nifedipine metoprolol propranolol atenolol lisinopril enalapril losartan
spironolactone furosemide hydrochlorothiazide metformin glibenclamide gliclazide insulin sitagliptin fluoxetine sertraline paroxetine citalopram
venlafaxine amitriptyline tramadol codeine morphine oxycodone fentanyl methadone diazepam midazolam triazolam alprazolam zolpidem haloperidol
clozapine olanzapine risperidone quetiapine theophylline ciprofloxacin levofloxacin omeprazole pantoprazole ibuprofen naproxen diclofenac
celecoxib paracetamol allopurinol colchicine methotrexate tamoxifen ritonavir darunavir cyclosporine tacrolimus sildenafil econazole""".split()

POOL += """lithium tizanidine pimozide ergotamine lamotrigine valproic bupropion duloxetine mirtazapine trazodone buspirone lorazepam gabapentin pregabalin prednisone dexamethasone levothyroxine finasteride tadalafil apixaban ticagrelor prasugrel ranolazine ivabradine""".split()
# S3 (v1 list, kept; pairs already used in v1 are excluded below).
S3_V1 = [("simvastatin", "clarithromycin"), ("lisinopril", "spironolactone"), ("diazepam", "morphine"), ("sertraline", "tramadol"),
    ("ibuprofen", "warfarin"), ("metoprolol", "verapamil"), ("ciprofloxacin", "theophylline"), ("digoxin", "verapamil"), ("methotrexate", "ibuprofen"),
    ("carbamazepine", "erythromycin"), ("fluoxetine", "amitriptyline"), ("atorvastatin", "itraconazole"), ("omeprazole", "clopidogrel"),
    ("enalapril", "losartan"), ("alprazolam", "oxycodone"), ("phenytoin", "fluconazole"), ("rivaroxaban", "ketoconazole"), ("glibenclamide", "ciprofloxacin"),
    ("sildenafil", "diltiazem"), ("naproxen", "lisinopril"), ("paroxetine", "tamoxifen"), ("rosuvastatin", "cyclosporine"), ("haloperidol", "citalopram"),
    ("furosemide", "gentamicin"), ("midazolam", "erythromycin"), ("amlodipine", "simvastatin"), ("quetiapine", "ketoconazole"), ("pravastatin", "gemfibrozil")]
# S3 additions for v2: written from pharmacology on 2026-12-06 before any v2 retrieval ran, without opening any monograph title.
S3_V2 = [("simvastatin", "verapamil"), ("simvastatin", "diltiazem"), ("atorvastatin", "clarithromycin"), ("tacrolimus", "fluconazole"),
    ("cyclosporine", "ketoconazole"), ("methotrexate", "naproxen"), ("losartan", "spironolactone"), ("tramadol", "fluoxetine"),
    ("tramadol", "paroxetine"), ("clozapine", "ciprofloxacin"), ("theophylline", "erythromycin"), ("carbamazepine", "clarithromycin"),
    ("digoxin", "amiodarone"), ("digoxin", "clarithromycin"), ("midazolam", "ketoconazole"), ("triazolam", "itraconazole"),
    ("alprazolam", "ketoconazole"), ("quetiapine", "clarithromycin"), ("sildenafil", "ritonavir"), ("rivaroxaban", "ritonavir"),
    ("warfarin", "celecoxib"), ("diclofenac", "lisinopril"), ("haloperidol", "fluoxetine"), ("metoprolol", "paroxetine"),
    ("glibenclamide", "fluconazole"), ("phenytoin", "omeprazole"), ("clopidogrel", "fluoxetine"), ("venlafaxine", "tramadol")]
# S3 additions for v4: written from pharmacology on 2026-12-06 before any v4 retrieval ran, without opening any monograph title.
S3_V3 = [("theophylline", "fluvoxamine"), ("clozapine", "fluvoxamine"), ("tizanidine", "ciprofloxacin"), ("lithium", "lisinopril"),
    ("lithium", "ibuprofen"), ("methotrexate", "trimethoprim"), ("allopurinol", "azathioprine"), ("simvastatin", "gemfibrozil"),
    ("colchicine", "clarithromycin"), ("ergotamine", "clarithromycin"), ("pimozide", "clarithromycin"), ("tacrolimus", "clarithromycin"),
    ("cyclosporine", "rifampicin"), ("warfarin", "rifampicin"), ("phenytoin", "isoniazid"), ("carbamazepine", "fluoxetine"),
    ("lamotrigine", "valproic acid"), ("sildenafil", "isosorbide mononitrate"), ("quetiapine", "carbamazepine"), ("haloperidol", "carbamazepine"),
    ("atorvastatin", "cyclosporine"), ("dabigatran", "verapamil")]
# S3 additions for v4: written from pharmacology on 2026-12-07 before any v4 retrieval ran, without opening any monograph title.
S3_V4 = [("lithium", "hydrochlorothiazide"), ("lithium", "naproxen"), ("tizanidine", "fluvoxamine"), ("pimozide", "ketoconazole"),
    ("ergotamine", "itraconazole"), ("lamotrigine", "carbamazepine"), ("bupropion", "tamoxifen"), ("duloxetine", "ciprofloxacin"),
    ("trazodone", "ketoconazole"), ("mirtazapine", "fluoxetine"), ("buspirone", "erythromycin"), ("lorazepam", "morphine"),
    ("prednisone", "ketoconazole"), ("dexamethasone", "itraconazole"), ("tadalafil", "ritonavir"), ("ticagrelor", "ketoconazole"),
    ("apixaban", "ritonavir"), ("simvastatin", "itraconazole"), ("lovastatin", "erythromycin"), ("clozapine", "carbamazepine"),
    ("olanzapine", "fluvoxamine"), ("methadone", "fluconazole"), ("fentanyl", "ritonavir"), ("oxycodone", "clarithromycin"),
    ("verapamil", "atorvastatin"), ("amiodarone", "warfarin"), ("metformin", "furosemide"), ("spironolactone", "enalapril")]
S3_CANDIDATES = S3_V4 + S3_V1 + S3_V2 + S3_V3


excluded = set()
for r in csv.DictReader(open(ROOT / "results" / "stockley-validation" / "pairs.csv")):
    excluded.add(frozenset((r["name_a"].lower(), r["name_b"].lower())))
n813 = len(excluded)
for v in ("v1", "v2", "v3"):                                                            # earlier sets were development data for v4
    for r in csv.DictReader(open(ROOT / "eval" / "x3" / f"testset_{v}.csv")):
        excluded.add(frozenset((r["drug_a"].lower(), r["drug_b"].lower())))
sys.path.insert(0, str(ROOT / "eval" / "qa_multidrug"))
from expected import LISTS as _QA                                                  # every pair inside a QA list was looked at
for _names in _QA.values():
    for _a, _b in itertools.combinations(_names, 2):
        excluded.add(frozenset((_a.lower(), _b.lower())))
print("excluded pairs: Stockley's", n813, "+ v1/v2/v3/QA", len(excluded) - n813, flush=True)

from ddiplus import analyse as A

def probe(a, b):
    try:
        d = A.analyse([a, b])
    except Exception as e:
        return None
    if d.get("error") or not d.get("pairs"): return None
    p = d["pairs"][0]
    sup = bool(p["supplement"]["documented"] or p["supplement"]["routes"])
    return dict(tiers=sorted(p["tiers"]), sup=sup)

rng = random.Random(SEED)
rows, used = [], set()
# S3 first (hand-listed)
s3 = [(a, b) for a, b in S3_CANDIDATES if frozenset((a, b)) not in excluded]
for a, b in s3:
    if sum(r["stratum"] == "S3_class_level" for r in rows) == QUOTA["S3_class_level"]: break
    if probe(a, b) is None: continue
    rows.append(dict(stratum="S3_class_level", drug_a=a, drug_b=b, basis="hand-listed drug classes"))
    used.add(frozenset((a, b)))
pairs = [p for p in itertools.combinations(sorted(POOL), 2) if frozenset(p) not in excluded and frozenset(p) not in used]
rng.shuffle(pairs)
cnt = {k: 0 for k in QUOTA}
for a, b in pairs:
    if all(cnt[k] >= QUOTA[k] for k in ("S1_documented", "S2_mechanism", "S4_no_evidence")): break
    info = probe(a, b)
    if info is None: continue
    t = info["tiers"]
    s = "S1_documented" if 1 in t else "S2_mechanism" if any(x in t for x in (2, 3, 4)) else "S4_no_evidence" if not info["sup"] else None
    if s is None or cnt[s] >= QUOTA[s]: continue
    cnt[s] += 1
    rows.append(dict(stratum=s, drug_a=a, drug_b=b, basis={"S1_documented": "D2 documented", "S2_mechanism": "R2 rule fired, not documented", "S4_no_evidence": "no tier, no DrugBank annotation"}[s]))
    print(len(rows), s, a, b, flush=True)
order = ["S1_documented", "S2_mechanism", "S3_class_level", "S4_no_evidence"]
rows.sort(key=lambda r: (order.index(r["stratum"]), r["drug_a"], r["drug_b"]))
OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["id", "stratum", "drug_a", "drug_b", "selection_basis"])
    for i, r in enumerate(rows, 1): w.writerow([f"R{i:02d}", r["stratum"], r["drug_a"], r["drug_b"], r["basis"]])
(OUT.parent / "testset_v4.sha256").write_text(hashlib.sha256(OUT.read_bytes()).hexdigest() + "  testset_v4.csv\n")
print("strata:", {k: sum(r["stratum"] == k for r in rows) for k in order}, "| total", len(rows))
