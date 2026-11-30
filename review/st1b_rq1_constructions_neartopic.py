"""Review stress test 1b (RQ1-B): are the two constructions still concentrated
against near-topic REMEDY text (Health-register web sentences naming >= 2
reference-list ingredients), not only against encyclopaedia/news sentences?

    cd /home/user/sinhala-nlp && python review/st1b_rq1_constructions_neartopic.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research import baselines as B          # noqa: E402
from research import common as C             # noqa: E402
from research import rq1                     # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from st1_rq1_sensitivity import ayurveda_web_selector  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
rng = np.random.default_rng(5150)


def main():
    import pyarrow.parquet as pq
    tb = pq.read_table(ROOT / "data/baselines/commons/web/train-minuri_diverse-00000.parquet",
                       columns=["text"], filters=[("register", "=", "Health")])
    sel = ayurveda_web_selector()
    sents = [C.nfc(s) for s in tb.column("text").to_pylist() if sel(s)]
    # split multi-sentence rows on full stops, as baselines.sentences does
    sents = B.sentences([" ".join(C.tokenize(s)) for s in sents])
    rows = C.read_jsonl(C.RDATA / "formulas.jsonl")
    ing = set(json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"])
    inv = json.load(open(C.RDATA / "indication_terms.json"))
    nounish = ing | set(inv["all_df"])
    res = {"n_ayurveda_web_sentences": len(sents)}

    reg_cl = [c for r in rows for c in rq1.clause_split(r["indication"])]
    reg_p = [p for p in (rq1.final_predicate(c, 2) for c in reg_cl) if p]
    M = len(reg_p)
    cov, _, _ = rq1._concentration(reg_p, 10)
    arr = np.array([p for p in (rq1.final_predicate(s, 2) for s in sents) if p], dtype=object)
    m = min(M, len(arr))
    covs = [rq1._concentration(arr[rng.choice(len(arr), m, replace=False)].tolist(), 10)[0] for _ in range(200)]
    res["closer_top10_k2"] = {"register": cov, "ayurveda_web_ci": rq1._pct(covs), "matched_count": m}

    prep = [s for r in rows for s in rq1.clause_split(r["preparation"])]
    def chains(ss):
        lens, verbs = [], []
        for s in ss:
            v = [t for t in C.lex_tokens(s) if rq1.is_nonfinite(t, nounish)]
            lens.append(len(v)); verbs += v
        return np.array(lens), verbs
    rl, rv = chains(prep)
    M = len(prep)
    s3, c20 = [], []
    for _ in range(200):
        pick = [sents[i] for i in rng.choice(len(sents), min(M, len(sents)), replace=False)]
        bl, bv = chains(pick)
        s3.append(float(np.mean(bl >= 3))); c20.append(rq1._concentration(bv, 20)[0] if bv else 0)
    res["process_chains"] = {"register_share3": float(np.mean(rl >= 3)), "ayurveda_web_share3_ci": rq1._pct(s3),
                             "register_top20_cov": rq1._concentration(rv, 20)[0], "ayurveda_web_top20_cov_ci": rq1._pct(c20)}
    C.dump(res, OUT / "st1b_constructions.json")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
