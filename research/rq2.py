"""RQ2 -- does an intrinsic segmentation measure predict extraction performance?

    python -m research.rq2          # analyses research/out/runs/rq2/*.json

Outcome: entity-level micro-F (ING + IND) of the from-scratch BiLSTM under
5-fold CV, one run per segmentation (research.experiments sweep).
Predictor: Renyi efficiency (alpha = 2.5) of the unit distribution over the
register (Zouhar et al. 2023).
Controls: sequence length (units per word) and log realised vocabulary,
because intrinsic measures predict only within bounded ranges
(Wegmann et al. 2025) and Renyi efficiency co-moves with vocabulary size.

Two analyses:
  primary  -- one tokenizer family (BPE, tokenizer trained on register +
              Wikipedia), across its vocabulary-size sweep, as pre-registered.
              With six points and two covariates the partial correlation has
              two residual degrees of freedom, so its interval is reported
              but cannot be decisive on its own.
  pooled   -- every subword configuration (2 families x 2 tokenizer-training
              corpora x 5-6 sizes), which varies Renyi efficiency partly
              independently of size and length.
Intervals: bootstrap over configurations (2000 draws).
Decision rule (fixed in advance): the measure is accepted for selection
only if the partial-rho interval excludes zero AND the length-only proxy's
partial-rho interval includes zero.  Otherwise the pipeline defaults to a
grapheme-aware representation (aksharas).
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

from . import common as C
from . import evalkit as E

DEFAULT_REP = "akshara"


def _rank(x):
    return stats.rankdata(x)


def partial_spearman(y, x, covs):
    """Spearman partial correlation of y and x given covariates (rank-residualised)."""
    ry, rx = _rank(y), _rank(x)
    if covs:
        Z = np.column_stack([np.ones(len(y))] + [_rank(c) for c in covs])
        ry = ry - Z @ np.linalg.lstsq(Z, ry, rcond=None)[0]
        rx = rx - Z @ np.linalg.lstsq(Z, rx, rcond=None)[0]
    if np.std(ry) == 0 or np.std(rx) == 0:
        return float("nan")
    return float(np.corrcoef(ry, rx)[0, 1])


def boot_partial(y, x, covs, n=2000, seed=0):
    rng = C.rng(2000 + seed)
    y, x = np.asarray(y), np.asarray(x)
    covs = [np.asarray(c) for c in covs]
    pt = partial_spearman(y, x, covs)
    draws = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if len(set(i)) < len(covs) + 3:
            continue
        v = partial_spearman(y[i], x[i], [c[i] for c in covs])
        if not math.isnan(v):
            draws.append(v)
    if len(draws) < 100:   # too few configurations for a resampled interval
        return {"rho": pt, "ci": [float("nan"), float("nan")], "n_configs": len(y),
                "excludes_zero": False, "status": f"only {len(draws)} valid bootstrap draws"}
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return {"rho": pt, "ci": [float(lo), float(hi)], "n_configs": len(y), "n_draws": len(draws),
            "excludes_zero": bool(lo > 0 or hi < 0)}


def table():
    ner = E.ner_by_fid()
    rows = []
    for run in E.load_runs("rq2"):
        c = E.pooled(E.per_formula_counts(run, ner).values())
        cfg = run["config"]
        rows.append({"name": cfg["name"], "kind": cfg["kind"], "family": cfg.get("family", cfg["name"]),
                     "data": cfg.get("data"), "vocab_target": cfg.get("vocab"),
                     **run["intrinsic"],
                     "F_micro": E.micro_f(c),
                     "F_ING": E.f_from(c, "ING", "all")["F"], "F_IND": E.f_from(c, "IND", "all")["F"],
                     "F_micro_out_unseen": E.micro_f(c, "out|unseen"),
                     "seconds": run["seconds"]})
    return sorted(rows, key=lambda r: (r["kind"], r["family"], r.get("data") or "", r["vocab_realised"]))


def analyse(rows, subset_name, pick):
    rs = [r for r in rows if pick(r)]
    if len(rs) < 4:
        return {"subset": subset_name, "n_configs": len(rs), "status": "insufficient configs"}
    y = [r["F_micro"] for r in rs]
    ren = [r["renyi_2.5"] for r in rs]
    upw = [r["units_per_word"] for r in rs]
    lv = [math.log(r["vocab_realised"]) for r in rs]
    res = {"subset": subset_name, "n_configs": len(rs),
           "raw_spearman_renyi": boot_partial(y, ren, []),
           "partial_renyi|len,vocab": boot_partial(y, ren, [upw, lv]),
           "length_proxy|vocab": boot_partial(y, upw, [lv]),
           "raw_spearman_length": boot_partial(y, upw, [])}
    res["accepted"] = bool(res["partial_renyi|len,vocab"]["excludes_zero"]
                           and not res["length_proxy|vocab"]["excludes_zero"])
    return res


def run(log=print):
    rows = table()
    if not rows:
        log("no RQ2 runs yet: run `python -m research.experiments sweep` (GPU) first")
        return None
    sub = [r for r in rows if r["kind"] == "sp"]
    primary = analyse(rows, "primary: BPE (+wiki tokenizer data) size sweep",
                      lambda r: r["kind"] == "sp" and r["family"] == "bpe" and r["data"] == "mix")
    pooled = analyse(rows, "pooled: all subword configs", lambda r: r["kind"] == "sp")
    best_intrinsic = max(sub, key=lambda r: r["renyi_2.5"]) if sub else None
    best_F = max(rows, key=lambda r: r["F_micro"])
    accepted = primary.get("accepted", False)
    adopted = best_intrinsic["name"] if accepted else DEFAULT_REP
    res = {"table": rows, "primary": primary, "pooled": pooled,
           "selection": {"intrinsic_choice": best_intrinsic and best_intrinsic["name"],
                         "intrinsic_choice_F": best_intrinsic and best_intrinsic["F_micro"],
                         "oracle_best": best_F["name"], "oracle_F": best_F["F_micro"],
                         "regret_F": (best_F["F_micro"] - best_intrinsic["F_micro"]) if best_intrinsic else None,
                         "measure_accepted": accepted,
                         "adopted": adopted,
                         "rule": "intrinsic choice if accepted on the primary analysis, else akshara"}}
    C.dump(res, C.OUT / "rq2.json")
    log(f"RQ2: {len(rows)} configs; primary accepted={accepted}; pooled accepted={pooled.get('accepted')}; adopted={adopted}")
    for r in rows:
        log(f"  {r['name']:22s} V={r['vocab_realised']:6d} u/w={r['units_per_word']:5.2f} "
            f"renyi={r['renyi_2.5']:.3f} F={r['F_micro']:.3f}")
    return res


if __name__ == "__main__":
    run()
