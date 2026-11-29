"""Generic entity-level scoring with per-formula counts and paired bootstrap.

A *cell function* maps (record, span, gold_entity_or_None, train_surfaces)
to the list of cell names a span belongs to (e.g. "out|unseen").  Gold spans
add to `gold` (and `tp` if predicted exactly); predicted spans add to `pred`.
Only spans lying entirely in labelled (mask = 1) regions count, so precision
is never charged for predictions the distant labels cannot adjudicate.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np

from . import common as C
from .corpus import norm_term
from .tagger import spans


def load_runs(exp):
    from .experiments import RUNS
    d = RUNS / exp
    return [json.loads(p.read_text()) for p in sorted(d.glob("*.json"))] if d.exists() else []


def ner_by_fid():
    return {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}


def train_surfaces_by_fold(ner, fold_of):
    """Entity surfaces occurring in the training part of each fold."""
    by_fold = {}
    for k in set(fold_of.values()):
        # only formulas that are part of this run's split count as training
        by_fold[k] = {e["surface"] for fid, d in ner.items() if fid in fold_of and fold_of[fid] != k
                      for e in d["entities"]}
    return by_fold


def reference_lists():
    ing = set(json.load(open(C.RDATA / "ingredient_list.json"))["surfaces"])
    closed = set(json.load(open(C.RDATA / "indication_terms.json"))["closed"])
    return ing, closed


def default_cells(rec, typ, surface, gold, seen, lists):
    ing, closed = lists
    inl = gold["in_list"] if gold else (surface in ing if typ == "ING" else norm_term(surface) in closed)
    li = "in" if inl else "out"
    se = "seen" if seen else "unseen"
    return ["all", li, se, f"{li}|{se}"]


def per_formula_counts(run, ner, cell_fn=default_cells):
    """Return {fid: Counter[(type, cell, kind)]} for one run."""
    lists = reference_lists()
    tsurf = train_surfaces_by_fold(ner, run["fold_of"])
    out = {}
    for fid, pred in run["preds"].items():
        d = ner[fid]
        m = d["mask"]
        ts = tsurf[run["fold_of"][fid]]
        gold = {(e["type"], e["start"], e["end"]): e for e in d["entities"]}
        ps = {s for s in spans(pred) if all(m[s[1]:s[2]])}
        c = Counter()
        for key, e in gold.items():
            for cell in cell_fn(d, e["type"], e["surface"], e, e["surface"] in ts, lists):
                c[(e["type"], cell, "gold")] += 1
                if key in ps:
                    c[(e["type"], cell, "tp")] += 1
        for s in ps:
            surf = " ".join(d["tokens"][s[1]:s[2]])
            g = gold.get(s)
            for cell in cell_fn(d, s[0], surf, g, surf in ts, lists):
                c[(s[0], cell, "pred")] += 1
        out[fid] = c
    return out


def f_from(c, typ, cell):
    tp, g, p = c[(typ, cell, "tp")], c[(typ, cell, "gold")], c[(typ, cell, "pred")]
    P = tp / p if p else 0.0
    R = tp / g if g else 0.0
    F = 2 * P * R / (P + R) if P + R else 0.0
    return {"P": P, "R": R, "F": F, "n_gold": g, "n_pred": p}


def pooled(counts_list):
    """Sum per-formula counts across seeds/formulas -> one Counter."""
    tot = Counter()
    for c in counts_list:
        tot.update(c)
    return tot


def paired_bootstrap(per_run_counts, stat_fn, n_boot=2000, seed=0):
    """per_run_counts: list (one per run/seed) of {fid: Counter}, all over the
    same fids.  Resamples formulas (pairing every run on the same draw), pools
    counts across runs, returns (point, [lo, hi], draws)."""
    fids = sorted(per_run_counts[0])
    mats = [[r[f] for f in fids] for r in per_run_counts]
    point = stat_fn(pooled(c for m in mats for c in m))
    rng = C.rng(1000 + seed)
    draws = []
    n = len(fids)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        tot = Counter()
        for m in mats:
            for i in idx:
                tot.update(m[i])
        draws.append(stat_fn(tot))
    draws = np.array(draws, float)
    return float(point), [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))], draws


def micro_f(c, cell="all"):
    tot = Counter()
    for typ in ("ING", "IND"):
        for k in ("tp", "gold", "pred"):
            tot[k] += c[(typ, cell, k)]
    P = tot["tp"] / tot["pred"] if tot["pred"] else 0.0
    R = tot["tp"] / tot["gold"] if tot["gold"] else 0.0
    return 2 * P * R / (P + R) if P + R else 0.0
