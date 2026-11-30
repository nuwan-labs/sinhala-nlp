"""RQ3 refined analysis, after the independent review (review/SUPERVISOR_REVIEW.md).

    python -m research.rq3_refined      # -> research/out/rq3_refined.json  (re-analysis; no retraining)

Re-scores the existing RQ3 test predictions (proto_rq3, 5 seeds, epoch 30) with:
  * POSITION-MATCHED cells.  The original rq3.py assumed every out-of-list gold entity sits in its
    home field (ING in constituents, IND in indication); on the test gold 103/586 out-of-list ING and
    8/152 out-of-list IND do not.  The primary contrast is therefore the out-of-list, unseen,
    HOME-FIELD cell, which controls field position as RQ3 requires.
  * training-frequency strata (0 / 1-2 / 3+ training formulas): out-of-list indications are rare by
    construction, out-of-list ingredients are not;
  * boundary-insensitive (overlap) matching, to separate type detection from span boundaries;
  * the minimum detectable difference (80% power, alpha .05) of the extraction cell.
Scoring helpers follow review/st3_rq3_cells.py.
"""
from __future__ import annotations

import json
from collections import Counter

import numpy as np

from . import common as C
from . import evalkit as E
from .annotation import ADIR, gold_ner
from .corpus import norm_term
from .tagger import spans

N_BOOT = 2000
HOME = {"ING": "constituents", "IND": "indication"}


def score_cells(ner, test, preds, cell_of, relaxed=False):
    per_run = []
    for P in preds:
        out = {}
        for f in test:
            d = ner[f]
            gold = {(e["type"], e["start"], e["end"]): e for e in d["entities"]}
            ps = set(spans(P[f]))
            c = Counter()
            for key, e in gold.items():
                hit = key in ps if not relaxed else any(p[0] == key[0] and p[1] < key[2] and key[1] < p[2] for p in ps)
                for cell in cell_of(d, e["type"], e["surface"], e, e["start"]):
                    c[(e["type"], cell, "gold")] += 1
                    c[(e["type"], cell, "tp_r")] += hit
            for p in ps:
                surf = " ".join(d["tokens"][p[1]:p[2]])
                g = gold.get(p)
                if relaxed and g is None:
                    ov = [e for k, e in gold.items() if k[0] == p[0] and k[1] < p[2] and p[1] < k[2]]
                    g, ok = (ov[0] if ov else None), bool(ov)
                else:
                    ok = g is not None
                for cell in cell_of(d, p[0], surf, g, p[1]):
                    c[(p[0], cell, "pred")] += 1
                    c[(p[0], cell, "tp_p")] += ok
            out[f] = c
        per_run.append(out)
    return per_run


def F(c, typ, cell):
    g, p = c[(typ, cell, "gold")], c[(typ, cell, "pred")]
    R = c[(typ, cell, "tp_r")] / g if g else 0.0
    P_ = c[(typ, cell, "tp_p")] / p if p else 0.0
    return 2 * P_ * R / (P_ + R) if P_ + R else 0.0


def boot_delta(per_run, cell, test, rng):
    mats = [[r[f] for f in test] for r in per_run]
    tot = Counter()
    for m in mats:
        for c in m:
            tot.update(c)
    pt = F(tot, "IND", cell) - F(tot, "ING", cell)
    draws = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(test), len(test))
        t = Counter()
        for m in mats:
            for i in idx:
                t.update(m[i])
        draws.append(F(t, "IND", cell) - F(t, "ING", cell))
    draws = np.array(draws)
    return {"delta": pt, "ci": [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))],
            "se": float(draws.std(ddof=1)), "F_ING": F(tot, "ING", cell), "F_IND": F(tot, "IND", cell),
            "n_gold_per_seed": {t: tot[(t, cell, "gold")] // len(per_run) for t in ("ING", "IND")}}


def verdict(ci):
    return "open class harder" if ci[0] > 0 else "reversed: closed class harder" if ci[1] < 0 else "tie (CI includes 0)"


def main():
    rng = np.random.default_rng(2718)
    runs = E.load_runs("proto_rq3")
    _, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    fold_of = runs[0]["fold_of"]
    test = sorted(f for f, k in fold_of.items() if k == 0)
    preds = [{f: r["preds"]["30"][f] for f in test} for r in runs]
    tf = Counter()
    for f, k in fold_of.items():
        if k == 1:
            tf.update({e["surface"] for e in ner[f]["entities"]})
    ing_list, closed = E.reference_lists()

    def in_list(typ, surf, g):
        return g["in_list"] if g else (surf in ing_list if typ == "ING" else norm_term(surf) in closed)

    def cells(d, typ, surf, g, start):
        li = "in" if in_list(typ, surf, g) else "out"
        se = "seen" if surf in tf else "unseen"
        pos = "home" if start is not None and d["fields"][start] == HOME[typ] else "away"
        n = tf.get(surf, 0); fq = "f0" if n == 0 else "f1-2" if n <= 2 else "f3+"
        return ["all", li, f"{li}|{se}", f"{li}|{se}|{pos}", f"{li}|{pos}", f"{li}|{fq}", f"{li}|{fq}|{pos}"]

    exact = score_cells(ner, test, preds, cells)
    rel = score_cells(ner, test, preds, cells, relaxed=True)
    res = {"source": "proto_rq3 test predictions (5 seeds, epoch 30), blind test gold",
           "exact": {c: boot_delta(exact, c, test, rng) for c in
                     ("all", "out", "out|unseen", "out|seen", "out|home", "out|unseen|home", "out|seen|home",
                      "out|f0|home", "out|f1-2|home", "out|f3+|home")},
           "overlap": {c: boot_delta(rel, c, test, rng) for c in ("all", "out", "out|unseen|home")}}
    se = res["exact"]["out|unseen|home"]["se"]
    res["power"] = {"se_primary_cell": se, "MDD_80pct": 2.8 * se}
    res["primary"] = {"cell": "out|unseen|home", **res["exact"]["out|unseen|home"],
                      "verdict": verdict(res["exact"]["out|unseen|home"]["ci"])}
    C.dump(res, C.OUT / "rq3_refined.json")
    for k in ("out|unseen", "out|unseen|home", "out|home", "out|f1-2|home", "out|f3+|home"):
        v = res["exact"][k]
        print(f"{k:18s} F_ING {v['F_ING']:.3f} F_IND {v['F_IND']:.3f}  delta {v['delta']:+.3f} [{v['ci'][0]:+.3f}, {v['ci'][1]:+.3f}]  n={v['n_gold_per_seed']}")
    v = res["overlap"]["out|unseen|home"]
    print(f"overlap out|unseen|home: F_ING {v['F_ING']:.3f} F_IND {v['F_IND']:.3f} delta {v['delta']:+.3f} [{v['ci'][0]:+.3f}, {v['ci'][1]:+.3f}]")
    print("MDD", round(2.8 * se, 3), "primary verdict:", res["primary"]["verdict"])


if __name__ == "__main__":
    main()
