"""Item 3: choose the next formulas to annotate by model uncertainty.

    python -m research.active --n 60

Scores every formula outside the dev and test gold by the byt5 cross-fit's
uncertainty (mean token entropy, plus the share of tokens whose top label
probability is < 0.9), and exports the top-n as a blind annotation batch.
The batch is stratified by page band, so it does not concentrate in one
section of the book (uncertainty clusters by formula type).
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from . import common as C
from .annotation import ADIR, split_ids
from .calibrate import load_crossfit


def entropy(p):
    p = np.clip(np.asarray(p, float), 1e-9, 1)
    return float(-(p * np.log(p)).sum(-1).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--bands", type=int, default=6)
    a = ap.parse_args()
    recs = {d["fid"]: d for d in C.read_jsonl(C.RDATA / "ner.jsonl")}
    dev, test = split_ids()
    xf = load_crossfit()
    scored = []
    for fid, p in xf.items():
        if fid in dev or fid in test:
            continue
        probs = np.asarray(p["probs"])
        scored.append({"fid": fid, "page": recs[fid]["page"], "tokens": len(recs[fid]["tokens"]),
                       "mean_entropy": entropy(probs), "low_conf_share": float((probs.max(1) < 0.9).mean())})
    for s in scored:
        s["score"] = s["mean_entropy"] + s["low_conf_share"]
    pages = np.array([s["page"] for s in scored])
    edges = np.quantile(pages, np.linspace(0, 1, a.bands + 1))
    pick = []
    for b in range(a.bands):
        band = sorted([s for s in scored if edges[b] <= s["page"] <= edges[b + 1] and s not in pick],
                      key=lambda s: -s["score"])
        pick += band[: a.n // a.bands]
    pick = sorted(pick, key=lambda s: -s["score"])
    all_scores = np.array([s["score"] for s in scored])
    res = {"n_candidates": len(scored), "selected": pick,
           "selected_mean_score": float(np.mean([s["score"] for s in pick])),
           "pool_mean_score": float(all_scores.mean()),
           "selected_tokens": int(sum(s["tokens"] for s in pick))}
    C.dump(res, C.OUT / "active_learning_batch.json")
    C.dump({"fids": [s["fid"] for s in pick], "role": "active-learning batch 1 (uncertainty-ranked)"},
           ADIR / "al_batch1_ids.json")
    # blind view for annotation, same format as the dev/test passes
    ORDER = ["name", "constituents", "preparation", "indication", "vehicle", "dosage"]
    lines = []
    for s in pick:
        d = recs[s["fid"]]
        lines.append(f"## {s['fid']} p{d['page']} (uncertainty {s['score']:.3f})")
        for f in ORDER:
            idx = [i for i, x in enumerate(d["fields"]) if x == f]
            if idx:
                lines.append(f"[{f}] " + " ".join(f"{i}:{d['tokens'][i]}" for i in idx))
        lines.append("")
    (ADIR / "al_batch1_blind.txt").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "selected"}, indent=1))
    print("top 10:", [(s["fid"], round(s["score"], 3)) for s in pick[:10]])


if __name__ == "__main__":
    main()
