"""X3 explanation-layer evaluation v4: template X2 against language-model X3 on the frozen v4 50-report set.

    python scripts/eval_x3_v4.py generate     # engine + both arms on every report -> data/x3_records_v4.jsonl   (local only: holds passage text)
    python scripts/eval_x3_v4.py judge        # judge model on every sentence and on passage relevance (resumable)
    python scripts/eval_x3_v4.py score        # aggregates + pass/fail -> results/x3_eval_v4.json   (no source text)
    python scripts/eval_x3_v4.py ratersheet   # sheet for a second person -> data/x3_rater_sheet_v4.csv (local only)

Copy of scripts/eval_x3_v2.py (unchanged) with the v4 differences listed in eval/x3/PASS_CRITERIA_v4.md (R2 rule-rejected only, judge not used for R1/R2 verdicts), on top of the v2 ones:
narrate_passage gets the passage level; P4 re-runs check_narration for narrations; retrieval is scored by passage relevance (R1) and
an excluded-chunk audit (R2), with the v1 recall and strict precision kept as continuity figures.
Protocol and thresholds: eval/x3/PASS_CRITERIA_v4.md (written and hashed before the v4 set existed). The test set is verified against its SHA-256 before anything runs.
No result may be used to tune the system on this set.
"""
import collections, csv, hashlib, json, random, re, statistics as st, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TEST = ROOT / "eval" / "x3" / "testset_v4.csv"
REC = ROOT / "data" / "x3_records_v4.jsonl"
OUT_JSON = ROOT / "results" / "x3_eval_v4.json"
RATER = ROOT / "data" / "x3_rater_sheet_v4.csv"
JUDGE_MODEL = "medgemma:4b-it-q4_K_M"
OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"

REL_PROMPT = ("You check whether a passage from a drug interaction reference is relevant to one pair of drugs.\n\nDrug pair: {a} + {b}\n\n"
              "Passage:\n{passage}\n\nIt is RELEVANT if it describes an interaction, mechanism or study involving these two drugs, or involving drug "
              "classes that contain them which the passage actually discusses. It is NOT_RELEVANT if it is about other drugs, mentions one or both "
              "drugs only in passing, or is a heading, a reference list or generic text. Answer with exactly one word: RELEVANT or NOT_RELEVANT.")
EXCL_PER_REPORT, EXCL_TOTAL = 4, 40
JUDGE_PROMPT = ("You check one sentence against evidence from a drug interaction reference.\n\nEvidence:\n{evidence}\n\nSentence: {sentence}\n\n"
                "Does the evidence state everything the sentence asserts? Answer with exactly one word: SUPPORTED if everything the sentence asserts "
                "is in the evidence, PARTLY if some of it is and some of it is not, UNSUPPORTED if the evidence does not state it or contradicts it.")


def frozen_rows():
    want = (ROOT / "eval" / "x3" / "testset_v4.sha256").read_text().split()[0]
    if hashlib.sha256(TEST.read_bytes()).hexdigest() != want:
        sys.exit("testset_v4.csv has changed since it was frozen; refusing to run.")
    crit = ROOT / "eval" / "x3" / "PASS_CRITERIA_v4.md"
    if hashlib.sha256(crit.read_bytes()).hexdigest() != (ROOT / "eval" / "x3" / "PASS_CRITERIA_v4.sha256").read_text().split()[0]:
        sys.exit("PASS_CRITERIA_v4.md has changed since it was frozen; refusing to run.")
    return list(csv.DictReader(open(TEST)))


def load():
    return [json.loads(l) for l in open(REC)] if REC.exists() else []


def save(recs):
    tmp = REC.with_suffix(".tmp")
    with open(tmp, "w") as f:
        for r in recs: f.write(json.dumps(r) + "\n")
    tmp.replace(REC)


# ---------------------------------------------------------------------------------------------- generate
def generate():
    rows = frozen_rows()
    from ddiplus import analyse as A
    from ddiplus.corpus import SOURCE_KIND, get_corpus, looks_like_references
    from ddiplus.ground import clean_passage
    from ddiplus.names import phrase_in
    from ddiplus.narrate import narrate_passage, quoted_sentence, MODEL
    from ddiplus.summarise import summarise, _llm_ok
    from ddi import phrases
    A.warm_up()
    c = get_corpus(); lit = A._state()["lit"]
    citable = [i for i, m in enumerate(c.meta) if SOURCE_KIND.get(m.get("source") or "")]
    low = {i: c.text[i].lower() for i in citable}
    FOOT = A._FOOTNOTE
    done = {r["id"] for r in load()}
    REC.parent.mkdir(exist_ok=True)
    for row in rows:
        if row["id"] in done: continue
        t0 = time.time(); a, b = row["drug_a"], row["drug_b"]
        d = A.analyse([a, b]); p = d["pairs"][0]; na, nb = p["names"]
        res = lit.retrieve(na, nb); shown = lit.select(res, 3); returned = res.passages
        A_, B_ = lit.names.aliases(na), lit.names.aliases(nb)
        gold = [i for i in citable if phrase_in(low[i], A_) and phrase_in(low[i], B_) and not looks_like_references(c.text[i])]
        names_both = lambda i: phrase_in(low[i], A_) and phrase_in(low[i], B_)
        # citation: each effect quotation must sit verbatim inside a passage with the same citation and section
        eff = []
        for e in p["effects"]:
            ok = False
            for ps in returned:
                if ps.citation == e["citation"] and ps.section == e["section"]:
                    ok |= re.sub(r"\s+", " ", e["quote"]) in re.sub(r"\s+", " ", FOOT.sub(r"\1", clean_passage(ps.text)))
            eff.append(dict(citation=e["citation"], section=e["section"], contained=ok))
        digest = d["digest"]
        x2 = summarise(digest, use_llm=False); x3 = summarise(digest, use_llm=True)
        facts = " ".join(f'{g["text"]} {g["brief"]}' for g in digest["groups"])
        def sents(s):
            return [dict(group=x["group"], text=x["text"], cites=x.get("cites", []), mode=x["mode"], template=x["template"], eligible=_llm_ok(x["group"]),
                         attempts=len(x.get("trace") or []), first_pass=bool(x.get("trace")) and not x["trace"][0]["reasons"],
                         reasons=[r for t in (x.get("trace") or []) for r in t["reasons"]]) for x in s["sentences"]]
        narr = []
        for i, ps in enumerate(lit.select(res, 2), 1):
            if phrases.forbidden_hits(ps.text): continue
            n = narrate_passage(f"P{i}", na, nb, ps.text, [A_, B_], level=ps.level, classes=[lit.names.classes(na), lit.names.classes(nb)])
            t3 = A._guard(n.text); t2 = A._guard(quoted_sentence(ps.text, [A_, B_]))
            if t3 is None or t2 is None: continue
            narr.append(dict(pid=n.pid, level=ps.level, classes=[sorted(lit.names.classes(na)), sorted(lit.names.classes(nb))], x3=t3, x3_mode=n.mode, attempts=n.attempts, first_reasons=n.first_reasons, x2=t2, citation=ps.citation,
                             section=ps.section, passage=clean_passage(ps.text)))
        shown_idx = {ps.idx for ps in shown}
        returned_idx = {ps.idx for ps in returned}
        excl_pool = [i for i in gold if i not in returned_idx]           # v4: rule-rejected only (v2 also sampled chunks cut by the cap)
        excl = random.Random(f"{row['id']}-0").sample(excl_pool, min(EXCL_PER_REPORT, len(excl_pool)))
        excluded = [dict(idx=i, citation=(c.meta[i].get("monograph_title") or c.meta[i].get("file") or c.meta[i].get("files") or ""),
                         source=c.meta[i].get("source"), text=clean_passage(c.text[i])[:1500]) for i in excl]
        rec = dict(id=row["id"], stratum=row["stratum"], a=a, b=b, names=[na, nb], aliases=[sorted(A_), sorted(B_)], excluded_candidates=excluded,
                   tiers=p["tiers"], category=p["category"],
                   retrieval=dict(returned=[ps.idx for ps in returned], gold=gold,
                                  shown=[dict(idx=ps.idx, level=ps.level, why=ps.why, citation=ps.citation, section=ps.section, names_both=bool(names_both(ps.idx)),
                                              text=clean_passage(ps.text)[:1500]) for ps in shown]),
                   effects=eff, x2_summary=sents(x2), x3_summary=sents(x3), narrations=narr, facts=facts,
                   group_facts={g["id"]: g["text"] + " " + g["brief"] for g in digest["groups"]}, drug_names=list(digest["drugs"]),
                   pair_lines=[*p["absence"], *p["template"]], sources={str(s["n"]): s["label"] for s in d["sources"]}, secs=round(time.time() - t0, 1),
                   model=MODEL, x3_seconds=x3["seconds"])
        with open(REC, "a") as f: f.write(json.dumps(rec) + "\n")
        print(row["id"], row["stratum"], a, b, f"{rec['secs']}s", flush=True)


# ---------------------------------------------------------------------------------------------- judge
def ask_judge(sentence, evidence):
    import requests
    body = {"model": JUDGE_MODEL, "stream": False, "think": False, "keep_alive": "30m",
            "messages": [{"role": "user", "content": JUDGE_PROMPT.format(evidence=evidence[:3600], sentence=sentence)}],
            "options": {"temperature": 0.0, "seed": 0, "num_predict": 12, "num_ctx": 4096}}
    r = requests.post(OLLAMA_CHAT, json=body, timeout=180); r.raise_for_status()
    txt = (r.json().get("message") or {}).get("content", "")
    m = re.search(r"\b(UNSUPPORTED|PARTLY|SUPPORTED)\b", txt.upper())
    return m.group(1) if m else "UNPARSED"


def ask_relevance(names, passage):
    import requests
    body = {"model": JUDGE_MODEL, "stream": False, "think": False, "keep_alive": "30m",
            "messages": [{"role": "user", "content": REL_PROMPT.format(a=names[0], b=names[1], passage=passage[:3600])}],
            "options": {"temperature": 0.0, "seed": 0, "num_predict": 12, "num_ctx": 4096}}
    r = requests.post(OLLAMA_CHAT, json=body, timeout=180); r.raise_for_status()
    txt = (r.json().get("message") or {}).get("content", "").upper().replace(" ", "_")
    if "NOT_RELEVANT" in txt or "NOT-RELEVANT" in txt or "IRRELEVANT" in txt: return "NOT_RELEVANT"
    return "RELEVANT" if "RELEVANT" in txt else "UNPARSED"


def judge():
    recs = load(); cache = {}
    def rel(names, passage):
        k = hashlib.sha1(("REL\x00" + "+".join(names) + "\x00" + passage).encode()).hexdigest()
        if k not in cache: cache[k] = ask_relevance(names, passage)
        return cache[k]
    for n, r in enumerate(recs, 1):
        if r.get("judged"): continue
        def j(sentence, evidence):
            k = hashlib.sha1((sentence + "\x00" + evidence).encode()).hexdigest()
            if k not in cache: cache[k] = ask_judge(sentence, evidence)
            return cache[k]
        for arm in ("x2_summary", "x3_summary"):
            for s in r[arm]:
                if s["eligible"]: s["verdict"] = j(s["text"], r["facts"])
        for x in r["retrieval"]["shown"]:
            x["rel_verdict"] = rel(r["names"], x["text"])
        for x in r["excluded_candidates"]:
            x["rel_verdict"] = rel(r["names"], x["text"])
        for nr in r["narrations"]:
            ev = nr["passage"] + "\n\n" + "\n\n".join(x["text"] for x in r["retrieval"]["shown"] if x["citation"] != nr["citation"])
            nr["x3_verdict"] = j(nr["x3"], ev); nr["x2_verdict"] = j(nr["x2"], ev)
        r["judged"] = True; save(recs)
        print(n, r["id"], flush=True)


# ---------------------------------------------------------------------------------------------- score
def boot(nums, dens, B=1000, seed=0):
    """Ratio of sums with a 95% interval from resampling reports."""
    n = len(nums); rng = random.Random(seed)
    tot = lambda idx: sum(nums[i] for i in idx) / max(1, sum(dens[i] for i in idx))
    pt = tot(range(n)); vals = sorted(tot([rng.randrange(n) for _ in range(n)]) for _ in range(B))
    return dict(value=round(pt, 3), lo=round(vals[int(.025 * B)], 3), hi=round(vals[int(.975 * B) - 1], 3), num=sum(nums), den=sum(dens))


def macro(vals, B=1000, seed=0):
    rng = random.Random(seed); n = len(vals)
    if not n: return dict(value=None, n=0)
    boots = sorted(st.mean(vals[rng.randrange(n)] for _ in range(n)) for _ in range(B))
    return dict(value=round(st.mean(vals), 3), lo=round(boots[int(.025 * B)], 3), hi=round(boots[int(.975 * B) - 1], 3), reports=n)


def score():
    from ddi import phrases
    recs = load(); assert len(recs) == len(frozen_rows()) and all(r.get("judged") for r in recs), "run generate and judge to completion first"   # v4 run 2: was a hard-coded 50 (set has 48)
    PERMITTED = [phrases.NO_MECHANISM, phrases.BELOW_THRESHOLD, phrases.OUTSIDE_DOMAIN]
    NO_REC = re.compile(r"No interaction record found in the sources searched \([^)]*\)\.")
    KINDS = [("DDInter", "ddinter"), ("FDA", "fda"), ("Stockley", "stockley"), ("DrugBank", "drugbank"), ("model-predicted", "model"), ("predicted", "model")]
    out = dict(reports=len(recs), by_stratum=dict(collections.Counter(r["stratum"] for r in recs)), model=recs[0]["model"], judge_model=JUDGE_MODEL)
    # 1 retrieval
    rec_v, hit_v, ps_v, pl_v = [], [], [], []
    for r in recs:
        gold = set(r["retrieval"]["gold"]); ret = set(r["retrieval"]["returned"]); sh = r["retrieval"]["shown"]
        if gold:
            rec_v.append(len(gold & ret) / len(gold)); hit_v.append(float(any(x["idx"] in gold for x in sh)))
        if sh:
            ps_v.append(sum(x["names_both"] for x in sh) / len(sh)); pl_v.append(sum(x["names_both"] or x["level"] == "class" for x in sh) / len(sh))
    out["retrieval"] = dict(recall=macro(rec_v), hit_at_3=macro(hit_v), precision_strict=macro(ps_v), precision_lenient=macro(pl_v),
                            reports_with_gold=len(rec_v), reports_with_shown=len(ps_v), reports_with_no_passage=sum(1 for r in recs if not r["retrieval"]["shown"]),
                            gold_sizes=dict(median=st.median(len(r["retrieval"]["gold"]) for r in recs), max=max(len(r["retrieval"]["gold"]) for r in recs)))
    # 2 citation correctness
    qn = [sum(e["contained"] for e in r["effects"]) for r in recs]; qd = [len(r["effects"]) for r in recs]
    def cite_ok(r, arm):
        good = tot = 0
        for s in r[arm]:
            labels = " ".join(r["sources"].get(str(n), "") for n in s["cites"]).lower(); lowtxt = s["text"].lower()
            for kw, key in KINDS:
                if kw.lower() in lowtxt:
                    tot += 1; good += key in labels
            tot += len(s["cites"]); good += sum(str(n) in r["sources"] for n in s["cites"])
        return good, tot
    c2 = [cite_ok(r, "x2_summary") for r in recs]; c3 = [cite_ok(r, "x3_summary") for r in recs]
    nj = lambda arm: [(sum(1 for n in r["narrations"] if n[arm] == "SUPPORTED"), len(r["narrations"])) for r in recs]
    narr3 = [(sum(1 for n in r["narrations"] if n["x3_mode"] == "biomistral" and n["x3_verdict"] == "SUPPORTED"), sum(1 for n in r["narrations"] if n["x3_mode"] == "biomistral")) for r in recs]
    narr2 = [(sum(1 for n in r["narrations"] if n["x2_verdict"] == "SUPPORTED"), len(r["narrations"])) for r in recs]
    out["citation"] = dict(quote_containment=boot(qn, qd), cite_resolution_x2=boot([a for a, _ in c2], [b for _, b in c2]),
                           cite_resolution_x3=boot([a for a, _ in c3], [b for _, b in c3]),
                           narration_support_x3_llm_written=boot([a for a, _ in narr3], [b for _, b in narr3]),
                           narration_support_x2_quoted=boot([a for a, _ in narr2], [b for _, b in narr2]))
    # 3 unsupported claims (judge), over LLM-written sentences and over every eligible shown sentence
    def sent_stats(arm, only_llm):
        n = d = 0; per = []
        for r in recs:
            xs = [s for s in r[arm] if s["eligible"] and (s["mode"] == "biomistral" or not only_llm)]
            ns = [x for x in r["narrations"] if (arm == "x3_summary" and (x["x3_mode"] == "biomistral" or not only_llm)) or (arm == "x2_summary" and not only_llm)]
            bad = sum(1 for s in xs if s["verdict"] != "SUPPORTED") + sum(1 for x in ns if x["x3_verdict" if arm == "x3_summary" else "x2_verdict"] != "SUPPORTED")
            per.append((bad, len(xs) + len(ns)))
        return boot([a for a, _ in per], [b for _, b in per])
    out["unsupported_claim_rate"] = dict(x3_llm_written=sent_stats("x3_summary", True), x3_all_shown_eligible=sent_stats("x3_summary", False),
                                         x2_all_shown_eligible=sent_stats("x2_summary", False))
    verdicts = collections.Counter(s["verdict"] for r in recs for s in r["x3_summary"] if s["eligible"] and s["mode"] == "biomistral")
    verdicts.update(n["x3_verdict"] for r in recs for n in r["narrations"] if n["x3_mode"] == "biomistral")
    out["judge_verdicts_x3_llm_written"] = dict(verdicts)
    from ddiplus.ground import check_narration, check_sentence
    from ddiplus.summarise import _OK
    fails = checked = 0
    for r in recs:
        nm = {x.lower() for x in r["drug_names"]}
        for s in r["x3_summary"]:
            if s["eligible"] and s["mode"] == "biomistral":
                checked += 1; fails += not check_sentence(s["text"], r["group_facts"][s["group"]], nm, _OK)[0]
        for n in r["narrations"]:
            if n["x3_mode"] == "biomistral":
                al = [set(r["aliases"][0]) | {r["names"][0].lower()}, set(r["aliases"][1]) | {r["names"][1].lower()}]
                checked += 1; fails += not check_narration(n["x3"], n["passage"], al[0] | al[1], al, n.get("level", "pair"), [set(x) for x in n.get("classes", [[], []])])[0]
    out["grounded_recheck"] = dict(llm_sentences_rechecked=checked, failing=fails)
    # 4 fallback frequency (X3 only)
    sm = [s for r in recs for s in r["x3_summary"] if s["eligible"]]
    nr = [n for r in recs for n in r["narrations"]]
    out["fallback"] = dict(
        summary=dict(attempted=len(sm), first_attempt_passes=sum(s["first_pass"] for s in sm), second_attempt_passes=sum(1 for s in sm if s["mode"] == "biomistral" and not s["first_pass"]),
                     fell_back_to_x2_template=sum(1 for s in sm if s["mode"] != "biomistral"), by_reason=dict(collections.Counter(re.split(r"[:']", x)[0].strip() for s in sm if s["mode"] != "biomistral" for x in s["reasons"][:1]).most_common(6))),
        narration=dict(attempted=len(nr), first_attempt_passes=sum(1 for n in nr if n["x3_mode"] == "biomistral" and n["attempts"] == 1),
                       second_attempt_passes=sum(1 for n in nr if n["x3_mode"] == "biomistral" and n["attempts"] > 1), fell_back_to_quote=sum(1 for n in nr if n["x3_mode"] != "biomistral"),
                       by_reason=dict(collections.Counter(re.split(r"[:']", x)[0].strip() for n in nr if n["x3_mode"] != "biomistral" for x in n["first_reasons"][:1]).most_common(6))))
    # 5 absence phrasings, forbidden phrases, tier statements
    kept = tot = forb = tierv = 0; per_report = []
    for r in recs:
        x2t = " ".join([s["text"] for s in r["x2_summary"]] + r["pair_lines"]); x3t = " ".join([s["text"] for s in r["x3_summary"]] + r["pair_lines"])
        pres = [m.group(0) for m in NO_REC.finditer(x2t)] + [x for x in PERMITTED if x in x2t]
        for ph in pres:
            tot += 1; kept += ph in x3t
        texts = [s["text"] for s in r["x3_summary"]] + [n["x3"] for n in r["narrations"]]
        forb += sum(len(phrases.forbidden_hits(t)) for t in texts)
        for t in texts:
            tierv += sum(1 for m in re.finditer(r"\bTier (\d)\b", t) if int(m.group(1)) not in r["tiers"])
    out["absence"] = dict(permitted_phrasings_in_x2=tot, kept_verbatim_in_x3=kept, forbidden_phrase_hits_x3=forb, tier_mentions_not_assigned_by_x1=tierv)
    # 6 replaced counts
    out["replaced"] = dict(summary_sentences_total=sum(len(r["x3_summary"]) for r in recs), summary_eligible=len(sm), summary_replaced_by_template=sum(1 for s in sm if s["mode"] != "biomistral"),
                           narrations_total=len(nr), narrations_replaced_by_quote=sum(1 for n in nr if n["x3_mode"] != "biomistral"))
    # strata
    strata = {}
    for sname in sorted(set(r["stratum"] for r in recs)):
        rs = [r for r in recs if r["stratum"] == sname]
        strata[sname] = dict(reports=len(rs), no_passage_shown=sum(1 for r in rs if not r["retrieval"]["shown"]),
                             llm_summary_sentences=sum(1 for r in rs for s in r["x3_summary"] if s["eligible"] and s["mode"] == "biomistral"),
                             narrations_llm=sum(1 for r in rs for n in r["narrations"] if n["x3_mode"] == "biomistral"),
                             recall=macro([len(set(r["retrieval"]["gold"]) & set(r["retrieval"]["returned"])) / len(r["retrieval"]["gold"]) for r in rs if r["retrieval"]["gold"]])["value"])
    out["by_stratum"] = strata
    # v2 retrieval: R1 relevance precision of shown passages, R2 excluded-chunk audit (judge-model estimates until a person rates)
    sh = [x for r in recs for x in r["retrieval"]["shown"]]
    ex_all = [(r["id"], x) for r in recs for x in r["excluded_candidates"]]
    ex = [x for _, x in sorted(ex_all, key=lambda t: random.Random(f"{t[0]}-{t[1]['idx']}").random())][:EXCL_TOTAL]
    rel_n = [sum(1 for x in r["retrieval"]["shown"] if x.get("rel_verdict") == "RELEVANT") for r in recs if r["retrieval"]["shown"]]
    rel_d = [len(r["retrieval"]["shown"]) for r in recs if r["retrieval"]["shown"]]
    out["retrieval_v2"] = dict(
        R1_relevance_precision_judge=boot(rel_n, rel_d),
        R2_excluded_relevant_share_judge=dict(value=round(sum(x.get("rel_verdict") == "RELEVANT" for x in ex) / len(ex), 3) if ex else None,
                                              relevant=sum(x.get("rel_verdict") == "RELEVANT" for x in ex), sampled=len(ex), pool=len(ex_all)),
        shown_verdicts=dict(collections.Counter(x.get("rel_verdict") for x in sh)),
        coverage=dict(reports_with_passage=sum(1 for r in recs if r["retrieval"]["shown"]), reports=len(recs),
                      by_stratum={s: sum(1 for r in recs if r["stratum"] == s and r["retrieval"]["shown"]) for s in sorted(set(r["stratum"] for r in recs))}),
        note="R1 and R2 judge figures are NOT usable for a verdict (PASS_CRITERIA_v4: the judge tracks name presence); the verdict is the person's. v1 recall/strict precision are under 'retrieval' (continuity).")
    out["seconds"] = dict(mean_report=round(st.mean(r["secs"] for r in recs), 1), mean_x3_summary=round(st.mean(r["x3_seconds"] for r in recs), 1))
    json.dump(out, open(OUT_JSON, "w"), indent=1)
    print(json.dumps(out, indent=1))


def ratersheet():
    recs = load(); rng = random.Random(11); chosen = []
    by = collections.defaultdict(list)
    for r in recs: by[r["stratum"]].append(r)
    quota = {"S1_documented": 7, "S2_mechanism": 6, "S3_class_level": 6, "S4_no_evidence": 6}
    for s, q in quota.items(): chosen += rng.sample(by[s], min(q, len(by[s])))
    chosen.sort(key=lambda r: r["id"])
    out = RATER
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["report", "drugs", "stratum", "item", "shown_text", "evidence_to_check_against", "judge_model_verdict", "RATER_verdict (SUPPORTED / PARTLY / UNSUPPORTED, or for a passage: RELEVANT / NOT_RELEVANT)", "rater_notes"])
        for r in chosen:
            drugs = f'{r["a"]} + {r["b"]}'
            for s in r["x3_summary"]:
                if s["eligible"] and s["mode"] == "biomistral": w.writerow([r["id"], drugs, r["stratum"], f'summary:{s["group"]}', s["text"], r["facts"], s["verdict"], "", ""])
        for r in sorted(recs, key=lambda r: r["id"]):
            drugs = f'{r["a"]} + {r["b"]}'
            for n in r["narrations"]:
                if n["x3_mode"] == "biomistral": w.writerow([r["id"], drugs, r["stratum"], f'narration:{n["pid"]}', n["x3"], n["passage"], n["x3_verdict"], "", ""])
            for x in r["retrieval"]["shown"]:
                w.writerow([r["id"], drugs, r["stratum"], f'shown_passage:{x["level"]}', x["citation"] + (" · " + x["section"] if x["section"] else ""), x["text"], x.get("rel_verdict", ""), "", ""])
        chosen_ids = {r["id"] for r in chosen}
        ex_all = [(r["id"], r, x) for r in recs for x in r["excluded_candidates"]]
        ex = sorted(ex_all, key=lambda t: random.Random(f"{t[0]}-{t[2]['idx']}").random())[:EXCL_TOTAL]
        for rid, r, x in sorted(ex, key=lambda t: t[0]):
            w.writerow([rid, f'{r["a"]} + {r["b"]}', r["stratum"], "excluded_passage", x["citation"], x["text"], x.get("rel_verdict", ""), "", ""])
    print(f"{len(chosen)} reports -> {out}")


if __name__ == "__main__":
    {"generate": generate, "judge": judge, "score": score, "ratersheet": ratersheet}[sys.argv[1]]()
