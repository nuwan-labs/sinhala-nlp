"""Review stress test 4 (RQ4): is the null interaction robust to the entity-type
confound, to the seen/unseen split and to etymology-label noise?

    cd /home/user/sinhala-nlp && python review/st4_rq4_etymology.py

Etymology is strongly confounded with entity type (63% of IND but 19% of ING
mentions are labelled Sanskrit-derived), so a pooled interaction partly
measures model x TYPE.  Here the interaction is recomputed within each type,
on unseen entities only, and under random label flips.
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
from research.etymology import label as ety_label       # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
N_BOOT = 1000
rng = np.random.default_rng(1618)


def load():
    runs = E.load_runs("proto_rq4")
    _, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    by = defaultdict(list)
    for r in sorted(runs, key=lambda r: r["seed"]):
        by[r["config"]["name"]].append(r)
    return by, ner


def counts(run, ner, lab_of, flip=None):
    """Counter[(type, ety, seen, kind)] per formula; flip: set of surfaces whose label is inverted."""
    lists = E.reference_lists()
    ts = E.train_surfaces_by_fold(ner, run["fold_of"])
    out = {}
    for fid, pred in run["preds"].items():
        d = ner[fid]
        m = d["mask"]
        t = ts[run["fold_of"][fid]]
        gold = {(e["type"], e["start"], e["end"]): e for e in d["entities"]}
        ps = {s for s in E.spans(pred) if all(m[s[1]:s[2]])}
        c = Counter()
        def cell(surf):
            l = lab_of(surf)
            if flip is not None and surf in flip:
                l = not l
            return "skt" if l else "non"
        for k, e in gold.items():
            key = (e["type"], cell(e["surface"]), "seen" if e["surface"] in t else "unseen")
            c[key + ("gold",)] += 1
            c[key + ("tp",)] += k in ps
        for s in ps:
            surf = " ".join(d["tokens"][s[1]:s[2]])
            c[(s[0], cell(surf), "seen" if surf in t else "unseen", "pred")] += 1
        out[fid] = c
    return out


def f(c, ety, types=("ING", "IND"), seen=("seen", "unseen")):
    tp = sum(c[(t, ety, s, "tp")] for t in types for s in seen)
    g = sum(c[(t, ety, s, "gold")] for t in types for s in seen)
    p = sum(c[(t, ety, s, "pred")] for t in types for s in seen)
    P = tp / p if p else 0.0; R = tp / g if g else 0.0
    return 2 * P * R / (P + R) if P + R else 0.0


def interaction(T, Cc, fids, types, seen):
    def I(idx):
        tT, tC = Counter(), Counter()
        for r in T:
            for i in idx:
                tT.update(r[fids[i]])
        for r in Cc:
            for i in idx:
                tC.update(r[fids[i]])
        return (f(tT, "skt", types, seen) - f(tT, "non", types, seen)) - (f(tC, "skt", types, seen) - f(tC, "non", types, seen))
    pt = I(range(len(fids)))
    dr = [I(rng.integers(0, len(fids), len(fids))) for _ in range(N_BOOT)]
    return {"I": pt, "ci": [float(np.percentile(dr, 2.5)), float(np.percentile(dr, 97.5))]}


def main():
    by, ner = load()
    cache = {}
    def lab(which):
        def g(s):
            if s not in cache:
                cache[s] = ety_label(s)
            return cache[s][which]
        return g
    res = {}
    target = "byt5skt@iast"
    for which in ("sanskrit", "sanskrit_strict"):
        cs = {k: [counts(r, ner, lab(which)) for r in v] for k, v in by.items()}
        fids = sorted(cs[target][0])
        # n gold by cell (per seed)
        tot = Counter()
        for c in cs[target][0].values():
            tot.update(c)
        res.setdefault("n_gold_test", {})[which] = {f"{t}|{e}|{s}": tot[(t, e, s, "gold")] for t in ("ING", "IND")
                                                     for e in ("skt", "non") for s in ("seen", "unseen")}
        for ctrl in ("byt5@iast", "sinbert@sinhala"):
            r = {}
            for name, types, seen in [("pooled", ("ING", "IND"), ("seen", "unseen")),
                                      ("ING_only", ("ING",), ("seen", "unseen")),
                                      ("IND_only", ("IND",), ("seen", "unseen")),
                                      ("unseen_only", ("ING", "IND"), ("unseen",)),
                                      ("ING_unseen", ("ING",), ("unseen",)),
                                      ("IND_unseen", ("IND",), ("unseen",))]:
                r[name] = interaction(cs[target], cs[ctrl], fids, types, seen)
                print(which, ctrl, name, {k: (round(v, 4) if isinstance(v, float) else [round(x, 4) for x in v]) for k, v in r[name].items()}, flush=True)
            res.setdefault(which, {})[ctrl] = r

    # label-noise sensitivity vs the matched control: flip a random share of gold surface labels
    surfaces = sorted({e["surface"] for f_ in ner for e in ner[f_]["entities"]} |
                      {" ".join(ner[f_]["tokens"][s[1]:s[2]]) for v in by.values() for r in v
                       for f_, p in r["preds"].items() for s in E.spans(p)})
    noise = {}
    for share in (0.06, 0.15, 0.30):
        vals = []
        for rep in range(20):
            flip = set(np.array(surfaces, dtype=object)[rng.random(len(surfaces)) < share])
            cs = {k: [counts(r, ner, lab("sanskrit"), flip) for r in by[k]] for k in (target, "byt5@iast")}
            fids = sorted(cs[target][0])
            def I_all():
                tT, tC = Counter(), Counter()
                for r in cs[target]:
                    for x in r.values(): tT.update(x)
                for r in cs["byt5@iast"]:
                    for x in r.values(): tC.update(x)
                return (f(tT, "skt") - f(tT, "non")) - (f(tC, "skt") - f(tC, "non"))
            vals.append(I_all())
        noise[str(share)] = {"mean_I": float(np.mean(vals)), "range": [float(min(vals)), float(max(vals))]}
        print("flip", share, noise[str(share)], flush=True)
    res["label_flip_vs_byt5"] = noise

    # proportion of entity type within each etymology class (the confound)
    tot = Counter()
    for f_ in ner:
        if f_ in by[target][0]["preds"]:
            for e in ner[f_]["entities"]:
                tot[(e["type"], lab("sanskrit")(e["surface"]))] += 1
    res["type_by_etymology_test"] = {f"{t}|skt={k}": v for (t, k), v in tot.items()}
    C.dump(res, OUT / "st4_rq4.json")


if __name__ == "__main__":
    main()
