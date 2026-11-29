"""Production extractor: byt5-base, cross-fitted over all 701 formulas, with
per-word label probabilities (for calibration, self-training, active learning).

    python -m research.byt5_crossfit [--seed 0] [--epochs 10]     # GPU (A100 ~45 min)

5 contiguous folds; each formula is predicted by a model that never saw it.
Writes research/out/runs/byt5_crossfit/s<seed>.json:
  {fid: {"labels": [...], "probs": [[p_O, p_B-ING, p_I-ING, p_B-IND, p_I-IND], ...]}}
Dev/test gold formulas are predicted like any other; the test set is NOT scored
until the final evaluation.
"""
from __future__ import annotations

import argparse
import json
import time

from . import common as C
from .experiments import RUNS, folds
from .rq4_models import CONDS, run_fold


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--micro", type=int, default=4)
    ap.add_argument("--cond", default="byt5@iast")
    a = ap.parse_args()
    model_id, kind, script, lr = CONDS[a.cond]
    recs = C.read_jsonl(C.RDATA / "ner.jsonl")
    out_dir = RUNS / "byt5_crossfit"
    out_dir.mkdir(parents=True, exist_ok=True)
    for k, idx in enumerate(folds(len(recs))):
        f = out_dir / f"s{a.seed}_fold{k}.json"
        if f.exists():
            print("skip", f.name, flush=True); continue
        t0 = time.time()
        ts = set(idx)
        train = [d for i, d in enumerate(recs) if i not in ts]
        test = [recs[i] for i in idx]
        preds, probs = run_fold(model_id, kind, script, lr, train, test, a.seed * 100 + k, a.epochs, 8,
                                a.micro, return_probs=True)
        f.write_text(json.dumps({d["fid"]: {"labels": p, "probs": q} for d, p, q in zip(test, preds, probs)},
                                ensure_ascii=False))
        print(f"wrote {f.name} ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
