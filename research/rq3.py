"""RQ3 -- is the open ingredient class harder to extract than the closed
indication class, once reference-list coverage and field position are controlled?

    python -m research.rq3          # analyses research/out/runs/rq3/*.json

Inputs are marker-free and field-order-shuffled (research.ner_data), so type
cannot be read off a field label or absolute position.  The contrast is taken
among OUT-OF-LIST entities (not in the ingredient reference list / not in the
corpus-defined closed indication set), and separately among those also UNSEEN
in training, which separates extraction from retention (Taille et al. 2021;
Augenstein et al. 2017).  NOTE (review): the original claim that every out-of-list gold
entity sits in its home field is false on the test gold (103/586 ING, 8/152 IND
away from home); the position-matched contrast is computed in rq3_refined.py.

Statistic: Delta = F(IND) - F(ING) on the cell; paired bootstrap over formulas
pooling all seeds.  Pre-registered reading:
   CI > 0          -> open class harder (supported)
   CI includes 0   -> negative result: the difference is attributed to coverage
                      and layout, not to class openness
   CI < 0          -> reversed
Baseline: dictionary lookup (reference lists + training-fold surfaces,
longest match), scored identically.
"""
from __future__ import annotations

import json
from collections import Counter

from . import common as C
from . import evalkit as E
from .corpus import norm_term

CELLS = ["all", "in", "out", "seen", "unseen", "out|unseen", "out|seen", "in|seen", "in|unseen"]


def dictionary_run(ner, fold_of, max_len=4):
    ing, closed = E.reference_lists()
    tsurf = {}
    for k in set(fold_of.values()):
        s = {}
        for fid, d in ner.items():
            if fold_of.get(fid) != k:
                for e in d["entities"]:
                    s.setdefault(e["surface"], e["type"])
        tsurf[k] = s
    preds = {}
    for fid, k in fold_of.items():
        toks = ner[fid]["tokens"]
        lab = ["O"] * len(toks)
        i = 0
        while i < len(toks):
            hit = None
            for L in range(min(max_len, len(toks) - i), 0, -1):
                cand = toks[i:i + L]
                if any(not C.SIN_LETTER.search(t) for t in cand):   # never absorb punctuation (review fix)
                    continue
                surf = " ".join(cand)
                typ = tsurf[k].get(surf) or ("ING" if surf in ing else
                                             "IND" if L <= 2 and norm_term(surf) in closed else None)
                if typ:
                    hit = (typ, L); break
            if hit:
                lab[i] = "B-" + hit[0]
                for j in range(i + 1, i + hit[1]):
                    lab[j] = "I-" + hit[0]
                i += hit[1]
            else:
                i += 1
        preds[fid] = lab
    return {"config": {"name": "dictionary"}, "seed": 0, "preds": preds, "fold_of": fold_of}


def delta_stat(cell):
    return lambda c: E.f_from(c, "IND", cell)["F"] - E.f_from(c, "ING", cell)["F"]


def summarise(per_run, label):
    tot = E.pooled(c for r in per_run for c in r.values())
    out = {"name": label, "by_cell": {}}
    for cell in CELLS:
        out["by_cell"][cell] = {t: E.f_from(tot, t, cell) for t in ("ING", "IND")}
    return out


def run(log=print, n_boot=2000):
    runs = E.load_runs("rq3")
    if not runs:
        log("no RQ3 runs yet: run `python -m research.experiments rq3` (GPU) first")
        return None
    ner = E.ner_by_fid()
    per_run = [E.per_formula_counts(r, ner) for r in runs]
    model = summarise(per_run, f"{runs[0]['config']['name']} x {len(runs)} seeds")
    dict_counts = [E.per_formula_counts(dictionary_run(ner, runs[0]["fold_of"]), ner)]
    base = summarise(dict_counts, "dictionary lookup")
    tests = {}
    for cell in ("out", "out|unseen", "all"):
        pt, ci, _ = E.paired_bootstrap(per_run, delta_stat(cell), n_boot=n_boot)
        verdict = ("open class harder" if ci[0] > 0 else
                   "reversed: closed class harder" if ci[1] < 0 else
                   "negative: difference attributed to coverage/layout")
        tests[cell] = {"delta_F_IND_minus_ING": pt, "ci": ci, "verdict": verdict}
    # gain over the dictionary on out-of-list entities (model minus dictionary), per class
    gains = {}
    for typ in ("ING", "IND"):
        both = [{fid: r[fid] for fid in r} for r in per_run]
        def g(c, typ=typ):
            return E.f_from(c, typ, "out")["F"]
        pt, ci, _ = E.paired_bootstrap(both, g, n_boot=500)
        gains[typ] = {"model_F_out": pt, "ci": ci,
                      "dictionary_F_out": base["by_cell"]["out"][typ]["F"]}
    # seed spread
    seed_F = [{t: E.f_from(E.pooled(r.values()), t, "out|unseen")["F"] for t in ("ING", "IND")}
              for r in per_run]
    res = {"model": model, "dictionary": base, "contrast": tests, "out_of_list_F": gains,
           "seed_F_out_unseen": seed_F, "n_seeds": len(runs),
           "representation": runs[0]["config"]["name"]}
    C.dump(res, C.OUT / "rq3.json")
    for cell, t in tests.items():
        log(f"RQ3 [{cell:10s}] F(IND)-F(ING) = {t['delta_F_IND_minus_ING']:+.3f} "
            f"CI [{t['ci'][0]:+.3f}, {t['ci'][1]:+.3f}] -> {t['verdict']}")
    return res


if __name__ == "__main__":
    run()
