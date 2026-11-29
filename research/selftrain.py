"""Item 2: self-training on the unlabelled regions (measured on DEV gold only).

    python -m research.selftrain --tau 0.95 [--seeds 0,1,2]

Teacher: the byt5-base cross-fit (each formula predicted by a model that never
saw it).  Every token the distant labels leave unlabelled (mask = 0) whose
teacher label probability is >= tau gets that label (mask -> 1); tokens below
tau stay unlabelled.  Student: the akshara BiLSTM of the RQ2/RQ3 protocol,
trained on the 561 non-dev, non-test formulas, 30 epochs, evaluated on dev gold.
The baseline is the identical student without pseudo-labels (RQ2 protocol
akshara, re-run here with the same seeds for a paired comparison).
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from . import common as C
from . import evalkit as E
from . import tagger as T
from .annotation import ADIR, gold_ner, split_ids
from .calibrate import load_crossfit
from .experiments import cfg_by_name, make_segmenter
from .ner_data import LABELS


def pseudo_label(recs, xf, tau):
    added = {"tokens": 0, "entities_B": 0}
    out = []
    for d in recs:
        d = dict(d, labels=list(d["labels"]), mask=list(d["mask"]))
        p = xf.get(d["fid"])
        if p:
            for i, m in enumerate(d["mask"]):
                if not m:
                    k = int(np.argmax(p["probs"][i]))
                    if p["probs"][i][k] >= tau:
                        d["labels"][i] = LABELS[k]; d["mask"][i] = 1
                        added["tokens"] += 1
                        added["entities_B"] += LABELS[k].startswith("B-")
        out.append(d)
    return out, added


def evaluate(evalset, preds, gold, fold_of):
    run = {"preds": {d["fid"]: p for d, p in zip(evalset, preds)}, "fold_of": fold_of}
    c = E.pooled(E.per_formula_counts(run, gold).values())
    r = {"micro": E.micro_f(c), "micro_out_unseen": E.micro_f(c, "out|unseen")}
    for t in ("ING", "IND"):
        for cell in ("all", "unseen"):
            r[f"{t}_{cell}"] = E.f_from(c, t, cell)
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tau", type=float, default=0.95)
    ap.add_argument("--seeds", default="0,1,2")
    a = ap.parse_args()
    recs = C.read_jsonl(C.RDATA / "ner.jsonl")
    dev, test = split_ids()
    _, gold = gold_ner(ADIR / "gold_claude_A.tsv")
    xf = load_crossfit()
    train_ids = {d["fid"] for d in recs if d["fid"] not in dev and d["fid"] not in test}
    pl, added = pseudo_label([d for d in recs if d["fid"] in train_ids], xf, a.tau)
    base = [d for d in recs if d["fid"] in train_ids]
    evalset = [d for d in recs if d["fid"] in dev]
    fold_of = {f: 1 for f in train_ids} | {f: 0 for f in dev}
    seg = make_segmenter(cfg_by_name("akshara"), recs)
    res = {"tau": a.tau, "pseudo_labels_added": added, "runs": []}
    for s in [int(x) for x in a.seeds.split(",")]:
        for name, train in (("baseline", base), ("self-trained", pl)):
            curve, _ = T.train_eval_curve(seg, train, evalset, epochs=30, seed=s)
            r = evaluate(evalset, curve[30], gold, fold_of)
            res["runs"].append({"seed": s, "model": name, **r})
            print(f"seed {s} {name:12s} micro={r['micro']:.4f} IND_unseen P={r['IND_unseen']['P']:.3f} "
                  f"R={r['IND_unseen']['R']:.3f} F={r['IND_unseen']['F']:.3f}", flush=True)
    for name in ("baseline", "self-trained"):
        rs = [r for r in res["runs"] if r["model"] == name]
        res[name] = {k: float(np.mean([r[k] if isinstance(r[k], float) else r[k]["F"] for r in rs]))
                     for k in ("micro", "micro_out_unseen", "ING_all", "IND_all", "IND_unseen")}
        res[name]["IND_unseen_P"] = float(np.mean([r["IND_unseen"]["P"] for r in rs]))
    d = [r2["micro"] - r1["micro"] for r1, r2 in zip([r for r in res["runs"] if r["model"] == "baseline"],
                                                    [r for r in res["runs"] if r["model"] == "self-trained"])]
    res["paired_delta_micro"] = {"mean": float(np.mean(d)), "per_seed": d}
    C.dump(res, C.OUT / f"selftrain_tau{a.tau}.json")
    print(json.dumps({k: v for k, v in res.items() if k != "runs"}, indent=1))


if __name__ == "__main__":
    main()
