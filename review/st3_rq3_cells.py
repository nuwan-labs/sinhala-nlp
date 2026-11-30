"""Review stress test 3 (RQ3): power, cell definitions, frequency confound and
boundary sensitivity of the ING-vs-IND contrast.

    cd /home/user/sinhala-nlp && python review/st3_rq3_cells.py

Re-analyses the committed test-set runs (research/out/runs/proto_rq3, epoch 30)
against gold_claude_TEST.tsv.  Nothing is chosen on the test set: every
analysis below is a re-reading of the already-reported runs.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research import common as C                       # noqa: E402
from research import evalkit as E                      # noqa: E402
from research.annotation import ADIR, gold_ner          # noqa: E402
from research.corpus import norm_term                  # noqa: E402
from research.rq3 import dictionary_run                # noqa: E402
from research.tagger import spans                      # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
N_BOOT = 2000
rng = np.random.default_rng(2718)


def snorm(s):
    return " ".join(C.stem(norm_term(w)) for w in s.split())


def load():
    runs = E.load_runs("proto_rq3")
    _, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    fold_of = runs[0]["fold_of"]
    test = sorted(f for f, k in fold_of.items() if k == 0)
    preds = [{f: r["preds"]["30"][f] for f in test} for r in runs]
    train_ents = [e for f, k in fold_of.items() if k == 1 for e in ner[f]["entities"]]
    # number of TRAINING formulas whose distant entities contain this exact surface
    tf = Counter()
    for f, k in fold_of.items():
        if k == 1:
            tf.update({e["surface"] for e in ner[f]["entities"]})
    tnorm = {snorm(e["surface"]) for e in train_ents}
    return runs, ner, fold_of, test, preds, tf, tnorm


def score_cells(ner, test, preds, cell_of, relaxed=False):
    """per-run, per-formula Counter[(type, cell, kind)].  cell_of(rec, typ, surf, gold_ent) -> list of cells.
    relaxed: a gold span counts as found if a predicted span of the same type overlaps it; a predicted
    span counts as correct if it overlaps a gold span of the same type (boundary-insensitive)."""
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
                for cell in cell_of(d, e["type"], e["surface"], e):
                    c[(e["type"], cell, "gold")] += 1
                    c[(e["type"], cell, "tp_r")] += hit
            for p in ps:
                surf = " ".join(d["tokens"][p[1]:p[2]])
                g = gold.get(p)
                if relaxed and g is None:
                    ov = [e for k, e in gold.items() if k[0] == p[0] and k[1] < p[2] and p[1] < k[2]]
                    g_for_cell = ov[0] if ov else None
                    ok = bool(ov)
                else:
                    g_for_cell, ok = g, g is not None
                for cell in cell_of(d, p[0], surf, g_for_cell):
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


def boot_delta(per_run, cell, test):
    mats = [[r[f] for f in test] for r in per_run]
    tot = Counter()
    for m in mats:
        for c in m:
            tot.update(c)
    pt = F(tot, "IND", cell) - F(tot, "ING", cell)
    draws = []
    n = len(test)
    for _ in range(N_BOOT):
        idx = rng.integers(0, n, n)
        t = Counter()
        for m in mats:
            for i in idx:
                t.update(m[i])
        draws.append(F(t, "IND", cell) - F(t, "ING", cell))
    draws = np.array(draws)
    n_gold = {t: tot[(t, cell, "gold")] // len(per_run) for t in ("ING", "IND")}
    return {"delta": pt, "ci": [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))],
            "se": float(draws.std(ddof=1)), "F_ING": F(tot, "ING", cell), "F_IND": F(tot, "IND", cell),
            "n_gold_per_seed": n_gold}


def main():
    runs, ner, fold_of, test, preds, tf, tnorm = load()
    ing_list, closed = E.reference_lists()
    res = {}

    def in_list(typ, surf, g):
        return g["in_list"] if g else (surf in ing_list if typ == "ING" else norm_term(surf) in closed)

    # (0) replicate the reported cells with this scorer
    def cells_default(d, typ, surf, g):
        li = "in" if in_list(typ, surf, g) else "out"
        se = "seen" if surf in tf else "unseen"
        return ["all", li, f"{li}|{se}"]
    base = score_cells(ner, test, preds, cells_default)
    res["replicate"] = {c: boot_delta(base, c, test) for c in ("all", "out", "out|unseen", "out|seen")}

    # (1) power: minimum detectable difference in the extraction cell
    se = res["replicate"]["out|unseen"]["se"]
    res["power"] = {"se_out_unseen": se, "MDD_80pct_power_alpha05": 2.8 * se,
                    "MDD_90pct": 3.24 * se,
                    "formulas_needed_for_MDD_0.05(approx, se~1/sqrt(n))": int(60 * (2.8 * se / 0.05) ** 2)}

    # (2) frequency composition of out-of-list gold entities (training-formula frequency)
    comp = {}
    for typ in ("ING", "IND"):
        fr = [tf.get(e["surface"], 0) for f in test for e in ner[f]["entities"] if e["type"] == typ and not e["in_list"]]
        fr = np.array(fr)
        comp[typ] = {"n": int(len(fr)), "share_unseen": float(np.mean(fr == 0)), "share_1_2": float(np.mean((fr >= 1) & (fr <= 2))),
                     "share_3plus": float(np.mean(fr >= 3)), "median_train_formula_freq_if_seen": float(np.median(fr[fr > 0])) if (fr > 0).any() else 0}
    res["out_of_list_frequency_composition"] = comp

    # (3) frequency-stratified contrast (out-of-list): 0 / 1-2 / 3+
    def cells_freq(d, typ, surf, g):
        li = "in" if in_list(typ, surf, g) else "out"
        k = tf.get(surf, 0)
        b = "f0" if k == 0 else "f1-2" if k <= 2 else "f3+"
        return [f"{li}|{b}"]
    fq = score_cells(ner, test, preds, cells_freq)
    res["out_by_train_freq"] = {c: boot_delta(fq, c, test) for c in ("out|f0", "out|f1-2", "out|f3+")}

    # (4) seen defined after normalisation (case endings / stems), not exact surface
    def cells_norm(d, typ, surf, g):
        li = "in" if in_list(typ, surf, g) else "out"
        se = "seen" if (surf in tf or snorm(surf) in tnorm) else "unseen"
        return [f"{li}|{se}"]
    nz = score_cells(ner, test, preds, cells_norm)
    res["normalised_seen"] = {c: boot_delta(nz, c, test) for c in ("out|unseen", "out|seen")}
    moved = Counter()
    for f in test:
        for e in ner[f]["entities"]:
            if not e["in_list"] and e["surface"] not in tf:
                moved[(e["type"], snorm(e["surface"]) in tnorm)] += 1
    res["exact_unseen_that_are_normalised_seen"] = {t: moved[(t, True)] / max(1, moved[(t, True)] + moved[(t, False)])
                                                    for t in ("ING", "IND")}

    # (5) symmetric list membership: ING also matched after normalisation (IND already is)
    ing_norm = {snorm(s) for s in ing_list}
    def cells_symlist(d, typ, surf, g):
        inl = (surf in ing_list or snorm(surf) in ing_norm) if typ == "ING" else norm_term(surf) in closed
        li = "in" if inl else "out"
        se = "seen" if surf in tf else "unseen"
        return [li, f"{li}|{se}"]
    sl = score_cells(ner, test, preds, cells_symlist)
    res["symmetric_list_membership"] = {c: boot_delta(sl, c, test) for c in ("out", "out|unseen")}

    # (6) boundary-insensitive (overlap) scoring
    rel = score_cells(ner, test, preds, cells_default, relaxed=True)
    res["relaxed_overlap_match"] = {c: boot_delta(rel, c, test) for c in ("all", "out", "out|unseen")}

    # (7) span lengths in the extraction cell
    L = defaultdict(list)
    for f in test:
        for e in ner[f]["entities"]:
            if not e["in_list"] and e["surface"] not in tf:
                L[e["type"]].append(e["end"] - e["start"])
    res["out_unseen_span_length"] = {t: {"mean": float(np.mean(v)), "share_multiword": float(np.mean(np.array(v) > 1)), "n": len(v)}
                                     for t, v in L.items()}

    # (7b) single-token-only extraction cell: removes the multi-word boundary problem
    def cells_len(d, typ, surf, g):
        li = "in" if in_list(typ, surf, g) else "out"
        se = "seen" if surf in tf else "unseen"
        ln = "1tok" if len(surf.split()) == 1 else "multi"
        return [f"{li}|{se}|{ln}"]
    sz = score_cells(ner, test, preds, cells_len)
    res["out_unseen_by_length"] = {c: boot_delta(sz, c, test) for c in ("out|unseen|1tok", "out|unseen|multi")}

    # (8) dictionary baseline diagnosis (why is in-list IND so low?)
    dr = dictionary_run(ner, fold_of)
    dpred = [{f: dr["preds"][f] for f in test}]
    dsc = score_cells(ner, test, dpred, cells_default)
    tot = Counter()
    for c in dsc[0].values():
        tot.update(c)
    def PR(typ, cell):
        g, p = tot[(typ, cell, "gold")], tot[(typ, cell, "pred")]
        return {"P": tot[(typ, cell, "tp_p")] / p if p else 0, "R": tot[(typ, cell, "tp_r")] / g if g else 0, "n_gold": g, "n_pred": p}
    res["dictionary_diagnosis"] = {f"{t}|{c}": PR(t, c) for t in ("ING", "IND") for c in ("in", "out")}
    # how often does a gold IND token get typed ING by the dictionary (type confusion)?
    conf = Counter()
    for f in test:
        d = ner[f]
        for typ, s, e in spans(d["labels"]):
            if typ == "IND":
                lab = dr["preds"][f][s]
                conf[lab[2:] if lab != "O" else "O"] += 1
    res["dictionary_label_at_gold_IND_start"] = dict(conf)

    C.dump(res, OUT / "st3_rq3.json")
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))


if __name__ == "__main__":
    main()
