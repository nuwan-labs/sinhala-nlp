"""Word-frequency-distribution machinery for RQ1.

* exact binomial interpolation of E[V(n)] and E[V1(n)] from a frequency
  spectrum (sampling without replacement; Baayen 2001, ch. 2) -- used to bring
  every baseline down to the register's size, never extrapolating upward;
* a Zipf-Mandelbrot LNRE model (Evert 2004) in rank form,
  pi_r ~ (r + b)^-a, fitted to the observed spectrum by multivariate
  chi-square on V and V1..V_m, with alpha = 1/a the model's shape parameter;
* parametric bootstrap from the fitted model.
"""
from __future__ import annotations

from collections import Counter

import numpy as np
from scipy.optimize import minimize
from scipy.special import gammaln

R_TRUNC = 2_000_000   # population types for the finite approximation of ZM


# ----------------------------------------------------------------- spectra
def spectrum(tokens):
    """Return (freqs array of each type)."""
    return np.fromiter(Counter(tokens).values(), dtype=np.int64)


def _log_comb(n, k):
    return gammaln(n + 1) - gammaln(k + 1) - gammaln(n - k + 1)


def interp_V(freqs, n):
    """E[V(n)] for a random size-n subsample (without replacement)."""
    N = int(freqs.sum())
    n = int(n)
    if n >= N:
        return float(len(freqs))
    f, cnt = np.unique(freqs, return_counts=True)
    p0 = np.zeros_like(f, dtype=float)
    ok = N - f >= n
    p0[ok] = np.exp(_log_comb(N - f[ok], n) - _log_comb(N, n))
    return float(np.sum(cnt * (1.0 - p0)))


def interp_V1(freqs, n):
    """E[V1(n)]: expected number of types seen exactly once in the subsample."""
    N = int(freqs.sum())
    n = int(n)
    if n >= N:
        return float(np.sum(freqs == 1))
    f, cnt = np.unique(freqs, return_counts=True)
    p1 = np.zeros_like(f, dtype=float)
    ok = N - f >= n - 1
    p1[ok] = np.exp(np.log(f[ok]) + _log_comb(N - f[ok], n - 1) - _log_comb(N, n))
    return float(np.sum(cnt * p1))


def heaps_beta_interp(freqs, n_max, n_points=20):
    """Heaps exponent fitted to the interpolated (order-free) growth curve."""
    grid = np.unique(np.geomspace(max(50, n_max // 50), n_max, n_points).astype(int))
    V = np.array([interp_V(freqs, g) for g in grid])
    return float(np.polyfit(np.log(grid), np.log(V), 1)[0])


def growth_curve(freqs, n_max, n_points=30):
    grid = np.unique(np.geomspace(max(50, n_max // 100), n_max, n_points).astype(int))
    return grid, np.array([interp_V(freqs, g) for g in grid])


# ------------------------------------------------------------ ZM LNRE model
class ZM:
    def __init__(self, a, b, R=R_TRUNC):
        self.a, self.b, self.R = float(a), float(b), R
        r = np.arange(1, R + 1, dtype=float)
        w = (r + self.b) ** (-self.a)
        self.pi = w / w.sum()

    @property
    def alpha(self):
        return 1.0 / self.a

    def EV(self, N):
        return float(np.sum(-np.expm1(-N * self.pi)))

    def EVm(self, N, m_max):
        lam = N * self.pi
        out = []
        logl = np.log(lam)
        for m in range(1, m_max + 1):
            out.append(float(np.sum(np.exp(m * logl - lam - gammaln(m + 1)))))
        return np.array(out)

    def sample_tokens(self, N, rng):
        cdf = np.cumsum(self.pi)
        return np.searchsorted(cdf, rng.random(N) * cdf[-1])


def _obs_vector(freqs, m_max):
    Vm = np.array([np.sum(freqs == m) for m in range(1, m_max + 1)], float)
    return float(len(freqs)), Vm


def fit_zm(freqs, m_max=10):
    """Fit (a, b) by multivariate chi-square (Poisson variance approximation)
    on V and V1..V_m.  Returns (model, chi2, df)."""
    N = int(freqs.sum())
    V, Vm = _obs_vector(freqs, m_max)
    obs = np.concatenate([[V], Vm])

    def loss(theta):
        a = 1.0 + np.exp(theta[0])          # a > 1
        b = np.exp(theta[1])
        if a > 6:
            return 1e12
        m = ZM(a, b)
        exp = np.concatenate([[m.EV(N)], m.EVm(N, m_max)])
        return float(np.sum((obs - exp) ** 2 / np.maximum(exp, 1.0)))

    best = None
    for a0, b0 in [(0.3, 1.0), (0.6, 5.0), (0.1, 0.1)]:
        res = minimize(loss, x0=[np.log(a0), np.log(b0)], method="Nelder-Mead",
                       options={"xatol": 1e-3, "fatol": 1e-2, "maxiter": 300})
        if best is None or res.fun < best.fun:
            best = res
    a = 1.0 + np.exp(best.x[0]); b = np.exp(best.x[1])
    return ZM(a, b), float(best.fun), m_max + 1 - 2
