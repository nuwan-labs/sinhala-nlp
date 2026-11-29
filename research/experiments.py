"""Training runners (GPU-friendly; resumable).  Analysis lives in rq2.py / rq3.py.

    python -m research.experiments sweep            # RQ2: one CV pass per segmentation config
    python -m research.experiments rq3 --rep bpe-4000+wiki --seeds 3
    python -m research.experiments list             # show configs

Each run writes research/out/runs/<exp>/<config>__s<seed>.json holding the
per-formula word-level predictions of 5-fold cross-validation (contiguous
folds in formula order, so neighbouring near-duplicate formulas stay together),
plus the segmentation's intrinsic statistics.  Existing files are skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

from . import baselines as B
from . import common as C
from . import tagger as T

RUNS = Path(os.environ.get("RESEARCH_RUNS", C.OUT / "runs"))   # override for smoke tests
N_FOLDS = 5
FIXED = ["byte", "codepoint", "grapheme", "akshara", "word"]
SIZES_REG = [500, 1000, 2000, 4000, 8000]
SIZES_MIX = [500, 1000, 2000, 4000, 8000, 16000]


def sweep_configs():
    cfgs = [{"name": f, "kind": "fixed"} for f in FIXED]
    for fam in ("bpe", "unigram"):
        for v in SIZES_REG:
            cfgs.append({"name": f"{fam}-{v}", "kind": "sp", "family": fam, "vocab": v, "data": "reg"})
        for v in SIZES_MIX:
            cfgs.append({"name": f"{fam}-{v}+wiki", "kind": "sp", "family": fam, "vocab": v, "data": "mix"})
    return cfgs


def tokenizer_lines(data_kind, ner):
    reg = [" ".join(d["tokens"]) for d in ner]
    if data_kind == "reg":
        return reg
    n_reg = sum(len(l.split()) for l in reg)
    wiki, n = [], 0
    for doc in B.wiki_docs():
        for s in B.sentences([doc]):
            wiki.append(" ".join(C.tokenize(s)))
            n += len(wiki[-1].split())
        if n >= n_reg:
            break
    return reg + wiki


def make_segmenter(cfg, ner):
    if cfg["kind"] == "fixed":
        return T.FixedSegmenter(cfg["name"])
    return T.SPSegmenter(cfg["family"], cfg["vocab"], tokenizer_lines(cfg["data"], ner),
                         tag="+wiki" if cfg["data"] == "mix" else "")


def folds(n, k=N_FOLDS):
    size = -(-n // k)
    return [list(range(i, min(n, i + size))) for i in range(0, n, size)]


def cv_run(cfg, ner, seed, epochs, log):
    seg = make_segmenter(cfg, ner)
    intrinsic = T.unit_stats(seg, [d["tokens"] for d in ner])
    preds, fold_of = {}, {}
    t0 = time.time()
    for k, test_idx in enumerate(folds(len(ner))):
        ts = set(test_idx)
        train = [d for i, d in enumerate(ner) if i not in ts]
        test = [ner[i] for i in test_idx]
        p = T.train_and_predict(seg, train, test, epochs=epochs, seed=seed * 100 + k)
        for d, pp in zip(test, p):
            preds[d["fid"]] = pp
            fold_of[d["fid"]] = k
        log(f"  {cfg['name']} seed={seed} fold={k} ({time.time()-t0:.0f}s)")
    return {"config": cfg, "seed": seed, "epochs": epochs, "intrinsic": intrinsic,
            "preds": preds, "fold_of": fold_of, "seconds": time.time() - t0,
            "device": str(T.DEVICE)}


def _run(exp, cfgs, seeds, epochs, log=print, limit=None):
    ner = C.read_jsonl(C.RDATA / "ner.jsonl")[:limit]
    out_dir = RUNS / exp
    out_dir.mkdir(parents=True, exist_ok=True)
    for cfg in cfgs:
        for s in seeds:
            f = out_dir / f"{cfg['name']}__s{s}.json"
            if f.exists():
                log(f"skip {f.name}")
                continue
            res = cv_run(cfg, ner, s, epochs, log)
            f.write_text(json.dumps(res, ensure_ascii=False))
            log(f"wrote {f.name}  intrinsic={res['intrinsic']}")


def cfg_by_name(name):
    for c in sweep_configs():
        if c["name"] == name:
            return c
    raise SystemExit(f"unknown representation {name}; see `list`")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sweep", "rq3", "list"])
    ap.add_argument("--rep", default=None, help="representation for rq3 (from rq2 selection)")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--only", default=None, help="comma-separated config names (sweep)")
    ap.add_argument("--limit", type=int, default=None, help="first N formulas only (smoke tests)")
    a = ap.parse_args()
    if a.cmd == "list":
        for c in sweep_configs():
            print(c["name"])
        return
    if a.cmd == "sweep":
        cfgs = sweep_configs()
        if a.only:
            keep = set(a.only.split(","))
            cfgs = [c for c in cfgs if c["name"] in keep]
        _run("rq2", cfgs, [0], a.epochs, limit=a.limit)
    else:
        rep = a.rep or json.load(open(C.OUT / "rq2.json"))["selection"]["adopted"]
        _run("rq3", [cfg_by_name(rep)], list(range(a.seeds)), a.epochs, limit=a.limit)


if __name__ == "__main__":
    main()
