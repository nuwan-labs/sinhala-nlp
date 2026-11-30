"""Review stress test 2 (RQ2): how robust and how informative is the
'Renyi efficiency does not predict beyond granularity' conclusion?

    cd /home/user/sinhala-nlp && python review/st2_rq2_robustness.py

Uses only research/out/proto_rq2.json (per-seed dev F for 27 segmentations;
the per-run prediction files for proto_rq2 are not committed).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from research.rq2 import partial_spearman   # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)
R = json.load(open(ROOT / "research/out/proto_rq2.json"))
T = R["table"]
rng = np.random.default_rng(31337)


def subset(name):
    return {"primary_bpe_mix": [r for r in T if r["kind"] == "sp" and r["family"] == "bpe" and r["data"] == "mix"],
            "pooled_subword_22": [r for r in T if r["kind"] == "sp"],
            "all_27": list(T),
            "all_minus_byte_26": [r for r in T if r["name"] != "byte"]}[name]


def arrays(rs, ep="30", measure="renyi_2.5"):
    y = np.array([np.mean(r["F"][ep]) for r in rs])
    x = np.array([r[measure] for r in rs])
    upw = np.array([r["units_per_word"] for r in rs])
    lv = np.log([r["vocab_realised"] for r in rs])
    return y, x, upw, lv


def partial_t_p(rho, n, k):
    """Classical t-test for a partial correlation with k covariates (on ranks)."""
    df = n - 2 - k
    if df <= 0 or abs(rho) >= 1:
        return float("nan")
    t = rho * math.sqrt(df / (1 - rho ** 2))
    return float(2 * stats.t.sf(abs(t), df))


def perm_p(y, x, covs, n=5000):
    """Permutation p for the partial Spearman (Freedman-Lane style: permute
    residualised x)."""
    obs = partial_spearman(y, x, covs)
    ry = stats.rankdata(y); rx = stats.rankdata(x)
    Z = np.column_stack([np.ones(len(y))] + [stats.rankdata(c) for c in covs])
    ey = ry - Z @ np.linalg.lstsq(Z, ry, rcond=None)[0]
    ex = rx - Z @ np.linalg.lstsq(Z, rx, rcond=None)[0]
    cnt = 0
    for _ in range(n):
        p = rng.permutation(len(ex))
        if abs(np.corrcoef(ey, ex[p])[0, 1]) >= abs(obs) - 1e-12:
            cnt += 1
    return (cnt + 1) / (n + 1)


def partial_kendall(y, x, covs):
    # Kendall on rank-residuals (approximate partial tau)
    ry = stats.rankdata(y); rx = stats.rankdata(x)
    Z = np.column_stack([np.ones(len(y))] + [stats.rankdata(c) for c in covs])
    ey = ry - Z @ np.linalg.lstsq(Z, ry, rcond=None)[0]
    ex = rx - Z @ np.linalg.lstsq(Z, rx, rcond=None)[0]
    return float(stats.kendalltau(ey, ex)[0])


def hierarchical_boot(rs, n=2000, measure="renyi_2.5"):
    """Resample configurations AND seeds within configuration (propagates seed noise)."""
    out = []
    for _ in range(n):
        idx = rng.integers(0, len(rs), len(rs))
        if len(set(idx)) < 6:
            continue
        sel = [rs[i] for i in idx]
        y = np.array([np.mean(rng.choice(r["F"]["30"], len(r["F"]["30"]))) for r in sel])
        x = np.array([r[measure] for r in sel]); upw = np.array([r["units_per_word"] for r in sel])
        lv = np.log([r["vocab_realised"] for r in sel])
        v = partial_spearman(y, x, [upw, lv])
        if not math.isnan(v):
            out.append(v)
    return [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]


def mdr(n, k, alpha=0.05, power=0.8):
    """Smallest |partial r| detectable with the given power (Fisher z, df n-k-3)."""
    se = 1 / math.sqrt(n - k - 3)
    z = (stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)) * se
    return float(math.tanh(z))


def main():
    res = {}
    for sname in ("primary_bpe_mix", "pooled_subword_22", "all_27", "all_minus_byte_26"):
        rs = subset(sname)
        n = len(rs)
        cell = {"n": n}
        y, x, upw, lv = arrays(rs)
        rho = partial_spearman(y, x, [upw, lv])
        cell["partial_rho"] = rho
        cell["classical_p"] = partial_t_p(rho, n, 2)
        cell["permutation_p"] = perm_p(y, x, [upw, lv])
        cell["partial_kendall_on_residuals"] = partial_kendall(y, x, [upw, lv])
        # collinearity: how much of Renyi's rank variance do the covariates explain?
        Z = np.column_stack([np.ones(n), stats.rankdata(upw), stats.rankdata(lv)])
        rx = stats.rankdata(x)
        res_x = rx - Z @ np.linalg.lstsq(Z, rx, rcond=None)[0]
        cell["R2_renyi_ranks_on_covariates"] = float(1 - res_x.var() / rx.var())
        # alternative intrinsic measure
        _, xs, _, _ = arrays(rs, measure="shannon_eff")
        cell["partial_rho_shannon"] = partial_spearman(y, xs, [upw, lv])
        cell["partial_rho_by_epoch"] = {ep: partial_spearman(arrays(rs, ep)[0], x, [upw, lv]) for ep in ("20", "30", "40")}
        # leave-one-config-out
        loo = {}
        for i in range(n):
            m = np.ones(n, bool); m[i] = False
            loo[rs[i]["name"]] = partial_spearman(y[m], x[m], [upw[m], lv[m]])
        vals = [v for v in loo.values() if not math.isnan(v)]
        cell["loo_range"] = [min(vals), max(vals)] if vals else None
        cell["loo_most_influential"] = sorted(loo.items(), key=lambda kv: abs(kv[1] - rho), reverse=True)[:3]
        if n >= 10:
            cell["hierarchical_boot_ci(config+seed)"] = hierarchical_boot(rs)
        cell["min_detectable_partial_r_80pct_power"] = mdr(n, 2) if n - 5 > 0 else None
        # Spearman correlation of F with units/word alone and with a quadratic in log(units/word)
        q = np.log(upw)
        Xq = np.column_stack([np.ones(n), q, q ** 2])
        beta = np.linalg.lstsq(Xq, y, rcond=None)[0]
        resid = y - Xq @ beta
        cell["R2_F_on_quadratic_log_granularity"] = float(1 - resid.var() / y.var())
        cell["spearman_renyi_vs_quadratic_residual"] = float(stats.spearmanr(x, resid)[0])
        res[sname] = cell
        print(sname, json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in cell.items()
                                 if k not in ("loo_most_influential",)}, default=str))
        print("   most influential LOO:", [(a, round(b, 3)) for a, b in cell["loo_most_influential"]])
    # reliability of the outcome: mean of 3 seeds
    icc = R["variance"]["micro_F"]["icc"]
    k = 3
    res["outcome_reliability_mean_of_3_seeds"] = k * icc / (1 + (k - 1) * icc)
    res["attenuation_factor_sqrt_reliability"] = math.sqrt(res["outcome_reliability_mean_of_3_seeds"])
    # regret of the decision: what F would the default (akshara) lose vs oracle in seed SDs?
    sel = R["selection"]
    res["regret"] = {"oracle_minus_akshara": sel["oracle_F"] - [r for r in T if r["name"] == "akshara"][0]["F_mean"]["30"],
                     "oracle_minus_intrinsic_choice": sel["oracle_F"] - sel["intrinsic_choice_F"],
                     "seed_sd": sel["seed_sd"]}
    print({k: res[k] for k in ("outcome_reliability_mean_of_3_seeds", "attenuation_factor_sqrt_reliability", "regret")})
    json.dump(res, open(OUT / "st2_rq2.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
