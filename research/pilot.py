"""Pilot: one train/test split, learning curves, timing, silver vs gold F.

    python -m research.pilot --configs byte,akshara,bpe-4000+wiki,word --epochs 30

Train = formulas outside the dev and held-out test samples; evaluated on the
80 DEV gold formulas (the held-out test set is never touched here).
For each segmentation, one training run is evaluated at several checkpoint
epochs, against both the distant (silver) labels and the gold annotation.
This answers, before any sweep is paid for:
  * does F vary across segmentations enough for RQ2 to detect anything
    (ceiling check), and on which outcome (all / out-of-list unseen / gold)?
  * how many epochs are needed (learning-curve plateau)?
  * seconds per epoch on this hardware (full-run cost)?
"""
from __future__ import annotations

import argparse
import json

from . import common as C
from . import evalkit as E
from . import tagger as T
from .annotation import ADIR, gold_ner, split_ids
from .experiments import RUNS, cfg_by_name, make_segmenter

CHECKPOINTS = [3, 5, 8, 12, 16, 20, 25, 30, 40]


def scores(run, ner):
    c = E.pooled(E.per_formula_counts(run, ner).values())
    out = {"micro_all": E.micro_f(c), "micro_out_unseen": E.micro_f(c, "out|unseen")}
    for t in ("ING", "IND"):
        for cell in ("all", "out", "out|unseen"):
            out[f"{t}_{cell}"] = E.f_from(c, t, cell)["F"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="byte,akshara,bpe-4000+wiki,word")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--window", type=int, default=512)
    a = ap.parse_args()
    eval_at = [e for e in CHECKPOINTS if e <= a.epochs] + [a.epochs]
    silver = E.ner_by_fid()
    gold_ids, gold = gold_ner(ADIR / "gold_claude_A.tsv")
    all_recs = C.read_jsonl(C.RDATA / "ner.jsonl")
    _, test_ids = split_ids()          # held-out test never enters training
    train = [d for d in all_recs if d["fid"] not in gold_ids and d["fid"] not in test_ids]
    test = [d for d in all_recs if d["fid"] in gold_ids]
    fold_of = {d["fid"]: (0 if d["fid"] in gold_ids else 1) for d in all_recs}
    out_dir = RUNS / "pilot"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in a.configs.split(","):
        f = out_dir / f"{name}.json"
        if f.exists():
            print("skip", name); continue
        seg = make_segmenter(cfg_by_name(name), all_recs)
        intrinsic = T.unit_stats(seg, [d["tokens"] for d in all_recs])
        curve, info = T.train_eval_curve(seg, train, test, epochs=a.epochs, eval_at=eval_at, window=a.window)
        res = {"config": name, "intrinsic": intrinsic, "info": info, "curve": {}}
        for ep, preds in curve.items():
            run = {"preds": {d["fid"]: p for d, p in zip(test, preds)}, "fold_of": fold_of}
            res["curve"][ep] = {"silver": scores(run, silver), "gold": scores(run, gold)}
        f.write_text(json.dumps(res))
        best = max(res["curve"], key=lambda e: res["curve"][e]["gold"]["micro_all"])
        print(f"PILOT {name:16s} {info['sec_per_epoch']:.1f}s/ep  maxwin={info['max_window']}  "
              f"best_ep={best}  " + "  ".join(
                  f"ep{e}: silver={v['silver']['micro_all']:.3f} gold={v['gold']['micro_all']:.3f} "
                  f"goldOU={v['gold']['micro_out_unseen']:.3f}" for e, v in res["curve"].items()), flush=True)


if __name__ == "__main__":
    main()
