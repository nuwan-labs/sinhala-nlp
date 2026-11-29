"""Extract ingredients and indications from all 701 formulas (deliverable 6 input).

    python -m research.extract_all            # CPU ~15-25 min

Cross-fitted: 5 contiguous folds; every formula is predicted by a model that
never saw it (same akshara BiLSTM, 30 epochs, as the RQ3 protocol), so the
extraction quality on each formula matches the held-out estimate.  Writes
research/out/extractions.jsonl: one record per formula with its entity spans,
the field each span sits in, and the distant label (if any) for comparison.
"""
from __future__ import annotations

import json
import time

from . import common as C
from . import tagger as T
from .experiments import cfg_by_name, folds, make_segmenter

REP, EPOCHS, SEED = "akshara", 30, 0


def main():
    recs = C.read_jsonl(C.RDATA / "ner.jsonl")
    seg = make_segmenter(cfg_by_name(REP), recs)
    out = {}
    t0 = time.time()
    for k, idx in enumerate(folds(len(recs))):
        ts = set(idx)
        train = [d for i, d in enumerate(recs) if i not in ts]
        test = [recs[i] for i in idx]
        curve, info = T.train_eval_curve(seg, train, test, epochs=EPOCHS, seed=SEED + k)
        for d, p in zip(test, curve[EPOCHS]):
            out[d["fid"]] = p
        print(f"fold {k} done ({time.time()-t0:.0f}s, {info['sec_per_epoch']:.1f}s/epoch)", flush=True)
    with open(C.OUT / "extractions.jsonl", "w", encoding="utf-8") as f:
        for d in recs:
            p = out[d["fid"]]
            ents = [{"type": t, "start": s, "end": e, "surface": " ".join(d["tokens"][s:e]),
                     "field": d["fields"][s]} for t, s, e in T.spans(p)]
            f.write(json.dumps({"fid": d["fid"], "page": d["page"], "model": f"{REP}-bilstm-e{EPOCHS}",
                                "entities": ents}, ensure_ascii=False) + "\n")
    print("wrote", C.OUT / "extractions.jsonl", flush=True)


if __name__ == "__main__":
    main()
