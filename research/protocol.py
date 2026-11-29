"""Final evaluation protocol (fixed after the pilot; see FINDINGS.md).

Splits (research/annotation):
  DEV  = 80 gold formulas (sample_ids.json)  -- used for every decision
  TEST = 60 gold formulas (test_ids.json)    -- annotated blind, scored once
  train_rq2   = all formulas - DEV - TEST    (561)
  train_final = all formulas - TEST          (641)

    python -m research.protocol rq2-run   [--only cfg,...]      # GPU, ~30 min on T4
    python -m research.protocol rq2                              # analysis (CPU)
    python -m research.protocol rq3-run   [--rep NAME]          # GPU, minutes
    python -m research.protocol rq3                              # analysis (CPU)

Pre-registered from the pilot: 30 epochs (plateau of dev-gold F for word /
akshara / BPE; byte still rising slowly, so 20 and 40 are recorded too and
reported as a sensitivity check, never used to pick a winner).
"""
from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter

import numpy as np

from . import common as C
from . import evalkit as E
from . import tagger as T
from .annotation import ADIR, gold_ner, split_ids
from .experiments import RUNS, cfg_by_name, make_segmenter, sweep_configs
from .rq2 import boot_partial

EPOCHS = 30
EVAL_AT = [20, 30, 40]
RQ2_SEEDS = [0, 1, 2]
RQ3_SEEDS = [0, 1, 2, 3, 4]
DEFAULT_REP = "akshara"


def _records():
    recs = C.read_jsonl(C.RDATA / "ner.jsonl")
    dev, test = split_ids()
    assert dev and test and not (dev & test)
    return recs, dev, test


# ----------------------------------------------------------------- runners
def _run(exp, cfg_names, seeds, train, evalset, eval_at, fold_of, log=print):
    out_dir = RUNS / exp
    out_dir.mkdir(parents=True, exist_ok=True)
    recs, _, _ = _records()
    for name in cfg_names:
        seg = None
        for s in seeds:
            f = out_dir / f"{name}__s{s}.json"
            if f.exists():
                log(f"skip {f.name}"); continue
            seg = seg or make_segmenter(cfg_by_name(name), recs)
            curve, info = T.train_eval_curve(seg, train, evalset, epochs=max(eval_at),
                                             eval_at=eval_at, seed=s)
            res = {"config": cfg_by_name(name), "seed": s, "info": info,
                   "intrinsic": T.unit_stats(seg, [d["tokens"] for d in recs]),
                   "fold_of": fold_of,
                   "preds": {str(ep): {d["fid"]: p for d, p in zip(evalset, ps)} for ep, ps in curve.items()}}
            f.write_text(json.dumps(res))
            log(f"wrote {f.name} ({info['seconds']:.0f}s)")


def rq2_run(only=None):
    recs, dev, test = _records()
    train = [d for d in recs if d["fid"] not in dev and d["fid"] not in test]
    evalset = [d for d in recs if d["fid"] in dev]
    fold_of = {d["fid"]: 1 for d in train} | {d["fid"]: 0 for d in evalset}
    names = [c["name"] for c in sweep_configs()]
    if only:
        names = [n for n in names if n in set(only.split(","))]
    _run("proto_rq2", names, RQ2_SEEDS, train, evalset, EVAL_AT, fold_of)


def rq3_run(rep=None):
    recs, dev, test = _records()
    rep = rep or json.load(open(C.OUT / "proto_rq2.json"))["selection"]["adopted"]
    train = [d for d in recs if d["fid"] not in test]
    evalset = [d for d in recs if d["fid"] in test]
    fold_of = {d["fid"]: 1 for d in train} | {d["fid"]: 0 for d in evalset}
    _run("proto_rq3", [rep], RQ3_SEEDS, train, evalset, [EPOCHS], fold_of)


def _as_run(run, ep):
    return {"preds": run["preds"][str(ep)], "fold_of": run["fold_of"]}


# ------------------------------------------------------------------ RQ2
def rq2(log=print):
    runs = E.load_runs("proto_rq2")
    if not runs:
        log("no proto_rq2 runs"); return None
    _, dev_ner = gold_ner(ADIR / "gold_claude_A.tsv")
    rows = {}
    for r in runs:
        name = r["config"]["name"]
        row = rows.setdefault(name, {"name": name, "kind": r["config"]["kind"],
                                     "family": r["config"].get("family", name),
                                     "data": r["config"].get("data"), **r["intrinsic"],
                                     "sec_per_epoch": r["info"]["sec_per_epoch"], "F": {}, "F_ou": {}})
        for ep in EVAL_AT:
            c = E.pooled(E.per_formula_counts(_as_run(r, ep), dev_ner).values())
            row["F"].setdefault(ep, []).append(E.micro_f(c))
            row["F_ou"].setdefault(ep, []).append(E.micro_f(c, "out|unseen"))
    table = []
    for row in rows.values():
        for k in ("F", "F_ou"):
            row[k + "_mean"] = {ep: float(np.mean(v)) for ep, v in row[k].items()}
            row[k + "_sd"] = {ep: float(np.std(v, ddof=1)) if len(v) > 1 else float("nan") for ep, v in row[k].items()}
        row["n_seeds"] = len(row["F"][EPOCHS])
        table.append(row)
    table.sort(key=lambda r: -r["F_mean"][EPOCHS])

    # how much of the variation is segmentation vs seed?  one-way ANOVA at EPOCHS
    def anova(key):
        groups = [r[key][EPOCHS] for r in table if len(r[key][EPOCHS]) > 1]
        allv = np.concatenate(groups)
        k, n = len(groups), len(allv)
        ssb = sum(len(g) * (np.mean(g) - allv.mean()) ** 2 for g in groups)
        ssw = sum(((np.array(g) - np.mean(g)) ** 2).sum() for g in groups)
        msb, msw = ssb / (k - 1), ssw / (n - k)
        from scipy.stats import f as fdist
        m = n / k
        icc = (msb - msw) / (msb + (m - 1) * msw)
        return {"F_stat": float(msb / msw), "p": float(fdist.sf(msb / msw, k - 1, n - k)),
                "between_config_sd": float(np.std([np.mean(g) for g in groups], ddof=1)),
                "within_config_seed_sd": float(math.sqrt(msw)), "icc": float(icc), "k": k, "n": n}

    variance = {"micro_F": anova("F"), "micro_F_out_unseen": anova("F_ou")}

    def corr(pick, label):
        rs = [r for r in table if pick(r)]
        if len(rs) < 4:
            return {"subset": label, "n_configs": len(rs), "status": "insufficient"}
        y = [r["F_mean"][EPOCHS] for r in rs]
        ren = [r["renyi_2.5"] for r in rs]
        upw = [r["units_per_word"] for r in rs]
        lv = [math.log(r["vocab_realised"]) for r in rs]
        res = {"subset": label, "n_configs": len(rs),
               "raw_spearman_renyi": boot_partial(y, ren, []),
               "partial_renyi|len,vocab": boot_partial(y, ren, [upw, lv]),
               "length_proxy|vocab": boot_partial(y, upw, [lv])}
        res["accepted"] = bool(res["partial_renyi|len,vocab"]["excludes_zero"]
                               and not res["length_proxy|vocab"]["excludes_zero"])
        return res

    primary = corr(lambda r: r["kind"] == "sp" and r["family"] == "bpe" and r["data"] == "mix",
                   "primary: BPE (+wiki tokenizer data) size sweep")
    pooled = corr(lambda r: r["kind"] == "sp", "pooled: all subword configs")
    everything = corr(lambda r: True, "all segmentations incl. fixed levels")
    sub = [r for r in table if r["kind"] == "sp"]
    best_intr = max(sub, key=lambda r: r["renyi_2.5"])
    best = table[0]
    # a representation is "best" only if it beats the runner-up by more than seed noise
    seed_sd = variance["micro_F"]["within_config_seed_sd"]
    margin = best["F_mean"][EPOCHS] - table[1]["F_mean"][EPOCHS]
    adopted = best_intr["name"] if primary.get("accepted") else DEFAULT_REP
    res = {"epochs": EPOCHS, "table": table, "variance": variance,
           "primary": primary, "pooled": pooled, "all_segmentations": everything,
           "selection": {"intrinsic_choice": best_intr["name"], "intrinsic_choice_F": best_intr["F_mean"][EPOCHS],
                         "oracle_best": best["name"], "oracle_F": best["F_mean"][EPOCHS],
                         "oracle_margin_over_runner_up": margin, "seed_sd": seed_sd,
                         "measure_accepted": bool(primary.get("accepted")), "adopted": adopted,
                         "rule": "intrinsic choice if the primary analysis accepts the measure, else akshara"}}
    C.dump(res, C.OUT / "proto_rq2.json")
    log(f"RQ2: {len(table)} segmentations x {RQ2_SEEDS} seeds; seed SD {seed_sd:.4f}; "
        f"between-config SD {variance['micro_F']['between_config_sd']:.4f}; ANOVA p={variance['micro_F']['p']:.3g}")
    log(f"  primary accepted={primary.get('accepted')} pooled accepted={pooled.get('accepted')} adopted={adopted}")
    for r in table:
        log(f"  {r['name']:16s} V={r['vocab_realised']:6d} u/w={r['units_per_word']:5.2f} renyi={r['renyi_2.5']:.3f} "
            f"F={r['F_mean'][EPOCHS]:.4f}±{r['F_sd'][EPOCHS]:.4f} F_ou={r['F_ou_mean'][EPOCHS]:.4f}")
    return res


# ------------------------------------------------------------------ RQ3
def rq3(log=print, n_boot=2000):
    from .rq3 import CELLS, delta_stat, dictionary_run
    runs = E.load_runs("proto_rq3")
    if not runs:
        log("no proto_rq3 runs"); return None
    _, test_ner = gold_ner(ADIR / "gold_claude_TEST.tsv")
    per_run = [E.per_formula_counts(_as_run(r, EPOCHS), test_ner) for r in runs]
    fold_of = runs[0]["fold_of"]
    dict_run = dictionary_run(test_ner, fold_of)
    dict_run["preds"] = {f: p for f, p in dict_run["preds"].items() if fold_of[f] == 0}   # test only
    dict_counts = E.per_formula_counts(dict_run, test_ner)
    def summary(counts_list):
        tot = E.pooled(c for r in counts_list for c in r.values())
        return {cell: {t: E.f_from(tot, t, cell) for t in ("ING", "IND")} for cell in CELLS}
    tests = {}
    for cell in ("out", "out|unseen", "all"):
        pt, ci, _ = E.paired_bootstrap(per_run, delta_stat(cell), n_boot=n_boot)
        verdict = ("open class harder" if ci[0] > 0 else
                   "reversed: closed class harder" if ci[1] < 0 else
                   "negative: difference attributed to coverage/layout")
        tests[cell] = {"delta_F_IND_minus_ING": pt, "ci": ci, "verdict": verdict}
    gains = {}
    for typ in ("ING", "IND"):
        both = [{fid: E.Counter({("M",) + k: v for k, v in r[fid].items()}) +
                 E.Counter({("D",) + k: v for k, v in dict_counts[fid].items()}) for fid in r} for r in per_run]
        def g(c, typ=typ):
            m = E.Counter({k[1:]: v for k, v in c.items() if k[0] == "M"})
            d = E.Counter({k[1:]: v for k, v in c.items() if k[0] == "D"})
            return E.f_from(m, typ, "out")["F"] - E.f_from(d, typ, "out")["F"]
        pt, ci, _ = E.paired_bootstrap(both, g, n_boot=500)
        gains[typ] = {"model_minus_dictionary_F_out": pt, "ci": ci}
    seed_F = [{t: E.f_from(E.pooled(r.values()), t, "out|unseen")["F"] for t in ("ING", "IND")} for r in per_run]
    res = {"representation": runs[0]["config"]["name"], "n_seeds": len(runs), "epochs": EPOCHS,
           "test_formulas": len(per_run[0]), "model": summary(per_run), "dictionary": summary([dict_counts]),
           "contrast": tests, "gain_over_dictionary": gains, "seed_F_out_unseen": seed_F}
    C.dump(res, C.OUT / "proto_rq3.json")
    for cell, t in tests.items():
        log(f"RQ3 [{cell:10s}] F(IND)-F(ING) = {t['delta_F_IND_minus_ING']:+.3f} "
            f"CI [{t['ci'][0]:+.3f}, {t['ci'][1]:+.3f}] -> {t['verdict']}")
    for cell in ("all", "out", "out|unseen"):
        m, d = res["model"][cell], res["dictionary"][cell]
        log(f"  {cell:10s} model ING={m['ING']['F']:.3f} IND={m['IND']['F']:.3f} | dict ING={d['ING']['F']:.3f} IND={d['IND']['F']:.3f}")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["rq2-run", "rq2", "rq3-run", "rq3"])
    ap.add_argument("--only", default=None)
    ap.add_argument("--rep", default=None)
    a = ap.parse_args()
    {"rq2-run": lambda: rq2_run(a.only), "rq2": rq2, "rq3-run": lambda: rq3_run(a.rep), "rq3": rq3}[a.cmd]()


if __name__ == "__main__":
    main()
