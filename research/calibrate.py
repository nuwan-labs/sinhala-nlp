"""Items 1 + 6: production-extractor comparison and calibrated per-span confidence.

    python -m research.calibrate          # needs research/out/runs/byt5_crossfit/s0_fold*.json

Everything is measured on DEV gold only (the 80 dev formulas; TEST untouched).
  * byt5-base cross-fit vs akshara-BiLSTM cross-fit: micro/per-class P, R, F
  * span confidence = mean probability of the span's predicted labels
  * isotonic calibration per entity type; quality from 5-fold CV over dev
    formulas (ECE, Brier, precision/coverage at thresholds); the final
    calibrator is fitted on all dev and saved for the KG builder.
"""
from __future__ import annotations

import glob
import json
import pickle

import numpy as np
from sklearn.isotonic import IsotonicRegression

from . import common as C
from .annotation import ADIR, gold_ner, split_ids
from .ner_data import LABELS
from .tagger import spans

L2I = {l: i for i, l in enumerate(LABELS)}
XF = C.OUT / "runs" / "byt5_crossfit"


def load_crossfit(seed=0):
    out = {}
    for f in sorted(glob.glob(str(XF / f"s{seed}_fold*.json"))):
        out.update(json.load(open(f)))
    return out


def span_conf(labels, probs, s, e):
    return float(np.mean([probs[i][L2I[labels[i]]] for i in range(s, e)]))


def prf(gold_spans, pred_spans):
    tp = len(gold_spans & pred_spans)
    P = tp / len(pred_spans) if pred_spans else 0.0
    R = tp / len(gold_spans) if gold_spans else 0.0
    return {"P": P, "R": R, "F": 2 * P * R / (P + R) if P + R else 0.0, "n_gold": len(gold_spans), "n_pred": len(pred_spans)}


def compare(dev, gold, xf):
    bil = {r["fid"]: r for r in C.read_jsonl(C.OUT / "extractions.jsonl")}
    res = {}
    for name, getter in (("byt5-base", lambda f: set(spans(xf[f]["labels"]))),
                         ("akshara-BiLSTM", lambda f: {(e["type"], e["start"], e["end"]) for e in bil[f]["entities"]})):
        G, Pd = set(), set()
        for f in dev:
            G |= {(f,) + s for s in spans(gold[f]["labels"])}
            Pd |= {(f,) + s for s in getter(f)}
        res[name] = {"micro": prf(G, Pd)}
        for t in ("ING", "IND"):
            res[name][t] = prf({x for x in G if x[1] == t}, {x for x in Pd if x[1] == t})
    return res


def ece(conf, correct, bins=10):
    conf, correct = np.asarray(conf), np.asarray(correct, float)
    edges = np.linspace(0, 1, bins + 1)
    e = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            e += m.mean() * abs(conf[m].mean() - correct[m].mean())
    return float(e)


def main():
    dev, _ = split_ids()
    _, gold = gold_ner(ADIR / "gold_claude_A.tsv")
    xf = load_crossfit()
    assert all(f in xf for f in dev), "cross-fit incomplete"
    res = {"comparison_dev_gold": compare(sorted(dev), gold, xf)}
    # span-level confidence and correctness on dev
    rows = []
    for f in sorted(dev):
        gs = set(spans(gold[f]["labels"]))
        lab, pr = xf[f]["labels"], xf[f]["probs"]
        for t, s, e in spans(lab):
            rows.append((f, t, span_conf(lab, pr, s, e), (t, s, e) in gs))
    calib, out = {}, {}
    rng = C.rng(66)
    for t in ("ING", "IND"):
        R = [r for r in rows if r[1] == t]
        fids = sorted({r[0] for r in R}); rng.shuffle(fids)
        fold = {f: i % 5 for i, f in enumerate(fids)}
        raw = np.array([r[2] for r in R]); y = np.array([r[3] for r in R], float)
        cal = np.zeros_like(raw)
        for k in range(5):
            tr = np.array([fold[r[0]] != k for r in R])
            ir = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw[tr], y[tr])
            cal[~tr] = ir.predict(raw[~tr])
        final = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw, y)
        calib[t] = final
        thr = {}
        for th in (0.5, 0.8, 0.9, 0.95):
            m = cal >= th
            thr[str(th)] = {"precision": float(y[m].mean()) if m.any() else None,
                            "coverage_of_predictions": float(m.mean()),
                            "recall_kept": float(y[m].sum() / y.sum()) if y.sum() else None}
        out[t] = {"n_spans": len(R), "overall_precision": float(y.mean()),
                  "ece_raw": ece(raw, y), "ece_calibrated_cv": ece(cal, y),
                  "brier_raw": float(np.mean((raw - y) ** 2)), "brier_calibrated_cv": float(np.mean((cal - y) ** 2)),
                  "by_threshold_cv": thr}
    res["calibration_dev_cv"] = out
    pickle.dump(calib, open(C.OUT / "calibrators.pkl", "wb"))
    C.dump(res, C.OUT / "calibration.json")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
