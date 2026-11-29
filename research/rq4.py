"""RQ4 -- does a Sanskrit-pretrained encoder help Sanskrit-derived terms specifically?

    python -m research.rq4          # analyses research/out/runs/rq4/*.json

Every gold and predicted entity is split by etymology (research.etymology,
primary and strict labels).  For a model m, gap(m) = F_skt(m) - F_non(m).
Evidence is the difference of differences

    I = gap(byt5skt@iast) - gap(control)

with a paired bootstrap over formulas (all seeds pooled), never an overall
score gap, since a stronger model raises both classes (Pires et al. 2019;
Micallef et al. 2024).  Controls:
  byt5@iast        architecture- and input-matched (primary control): isolates
                   Sanskrit pre-training
  sinbert@sinhala  the proposal's Sinhala-pretrained baseline on its own script
  sinbert@iast     the proposal's literal design (same bridged input)
Pre-registered reading: transfer is present only where I's interval excludes
zero AND the Sanskrit-subset gain over the control is positive with its
interval excluding zero while the non-Sanskrit gain's interval includes zero.
"""
from __future__ import annotations

from collections import defaultdict

from . import common as C
from . import evalkit as E
from .etymology import label as ety_label

CONTROLS = ["byt5@iast", "sinbert@sinhala", "sinbert@iast"]
TARGET = "byt5skt@iast"


def _cells_fn(which):
    cache = {}

    def fn(rec, typ, surface, gold, seen, lists):
        l = cache.get(surface)
        if l is None:
            l = cache[surface] = ety_label(surface)
        e = "skt" if l[which] else "non"
        return [e, f"{typ}:{e}", f"{e}|{'seen' if seen else 'unseen'}"]
    return fn


def _pooled_f(c, cell, types=("ING", "IND")):
    tp = sum(c[(t, cell, "tp")] for t in types)
    g = sum(c[(t, cell, "gold")] for t in types)
    p = sum(c[(t, cell, "pred")] for t in types)
    P = tp / p if p else 0.0
    R = tp / g if g else 0.0
    return 2 * P * R / (P + R) if P + R else 0.0


def run(log=print, n_boot=1000, exp="proto_rq4"):
    """Default: the final protocol (held-out TEST, scored against gold).
    exp="rq4" analyses the secondary 5-fold silver-label CV runs."""
    runs = E.load_runs(exp)
    if not runs:
        log(f"no {exp} runs yet: run `python -m research.rq4_models` (GPU) first")
        return None
    if exp == "proto_rq4":
        from .annotation import ADIR, gold_ner
        _, ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    else:
        ner = E.ner_by_fid()
    by_cond = defaultdict(list)
    for r in runs:
        by_cond[r["config"]["name"]].append(r)
    res = {"conditions": {}, "interaction": {}}
    for which in ("sanskrit", "sanskrit_strict"):
        fn = _cells_fn(which)
        counts = {cond: [E.per_formula_counts(r, ner, fn) for r in rs] for cond, rs in by_cond.items()}
        for cond, cs in counts.items():
            tot = E.pooled(c for r in cs for c in r.values())
            res["conditions"].setdefault(cond, {})[which] = {
                "F_skt": _pooled_f(tot, "skt"), "F_non": _pooled_f(tot, "non"),
                "F_skt_unseen": _pooled_f(tot, "skt|unseen"), "F_non_unseen": _pooled_f(tot, "non|unseen"),
                "n_seeds": len(cs)}
        if TARGET not in counts:
            continue
        for ctrl in CONTROLS:
            if ctrl not in counts:
                continue
            n = min(len(counts[TARGET]), len(counts[ctrl]))
            # pair target seed i with control seed i; tag cells so one Counter holds both
            paired = []
            for i in range(n):
                t, cc = counts[TARGET][i], counts[ctrl][i]
                merged = {}
                for fid in t:
                    m = {}
                    for k, v in t[fid].items():
                        m[("T",) + k] = v
                    for k, v in cc[fid].items():
                        m[("C",) + k] = v
                    merged[fid] = E.Counter(m)
                paired.append(merged)

            def sub(c, side):
                return E.Counter({k[1:]: v for k, v in c.items() if k[0] == side})

            def inter(c):
                T_, C_ = sub(c, "T"), sub(c, "C")
                return (_pooled_f(T_, "skt") - _pooled_f(T_, "non")) - (_pooled_f(C_, "skt") - _pooled_f(C_, "non"))

            def gain(cell):
                return lambda c: _pooled_f(sub(c, "T"), cell) - _pooled_f(sub(c, "C"), cell)
            I = E.paired_bootstrap(paired, inter, n_boot=n_boot)
            gs = E.paired_bootstrap(paired, gain("skt"), n_boot=n_boot)
            gn = E.paired_bootstrap(paired, gain("non"), n_boot=n_boot)
            transfer = (I[1][0] > 0 and gs[1][0] > 0 and gn[1][0] <= 0 <= gn[1][1])
            res["interaction"].setdefault(ctrl, {})[which] = {
                "I": I[0], "I_ci": I[1], "gain_skt": gs[0], "gain_skt_ci": gs[1],
                "gain_non": gn[0], "gain_non_ci": gn[1], "transfer_present": bool(transfer)}
            log(f"RQ4 [{which:15s}] vs {ctrl:16s} I={I[0]:+.3f} [{I[1][0]:+.3f},{I[1][1]:+.3f}] "
                f"gain_skt={gs[0]:+.3f} gain_non={gn[0]:+.3f} transfer={transfer}")
    C.dump(res, C.OUT / f"{exp}.json")
    return res


if __name__ == "__main__":
    run()
