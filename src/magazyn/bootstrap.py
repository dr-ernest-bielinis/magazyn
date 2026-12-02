"""Paired bootstrap over series for the difference between two stock policies.

Series are resampled with replacement; both policies are evaluated on the same
resampled set, so the interval reflects how much the headline numbers depend
on which items happen to be in the assortment (Efron & Tibshirani, 1993).
Percentile intervals are reported.
"""

from __future__ import annotations

import numpy as np


def policy_difference(
    served_a: np.ndarray,
    cost_a: np.ndarray,
    served_b: np.ndarray,
    cost_b: np.ndarray,
    demand: np.ndarray,
    n_boot: int = 2000,
    seed: int = 0,
    ci: float = 0.95,
    chunk: int = 100,
) -> dict[str, dict[str, float]]:
    """Policy A against policy B.

    fill_diff  = fill rate of A minus fill rate of B (served / demand, in the unit of the inputs)
    cost_ratio = capital of A divided by capital of B, minus one
    """
    n = len(demand)
    rng = np.random.default_rng(seed)
    fill_diff = np.empty(n_boot)
    cost_ratio = np.empty(n_boot)
    for start in range(0, n_boot, chunk):
        size = min(chunk, n_boot - start)
        idx = rng.integers(0, n, size=(size, n))
        d = demand[idx].sum(axis=1)
        fill_diff[start : start + size] = (served_a[idx].sum(axis=1) - served_b[idx].sum(axis=1)) / d
        cost_ratio[start : start + size] = cost_a[idx].sum(axis=1) / cost_b[idx].sum(axis=1) - 1.0

    lo, hi = (1 - ci) / 2, 1 - (1 - ci) / 2

    def summary(point: float, draws: np.ndarray) -> dict[str, float]:
        return {"point": float(point), "lo": float(np.quantile(draws, lo)), "hi": float(np.quantile(draws, hi))}

    return {
        "fill_diff": summary((served_a.sum() - served_b.sum()) / demand.sum(), fill_diff),
        "cost_ratio": summary(cost_a.sum() / cost_b.sum() - 1.0, cost_ratio),
        "n_boot": n_boot,
        "ci": ci,
    }


def capital_at_fill(fill: np.ndarray, capital: np.ndarray, target: float) -> float:
    """Capital at which a ladder of policies reaches `target` fill rate; NaN when the target is out of reach.

    `fill` and `capital` are the totals of the same policies, ordered by service
    level. Linear interpolation between neighbouring policies.
    """
    order = np.argsort(fill, kind="stable")
    f, c = fill[order], capital[order]
    if target < f[0] or target > f[-1]:
        return float("nan")
    return float(np.interp(target, f, c))


def equal_fill_capital(
    served_a: np.ndarray,
    cost_a: np.ndarray,
    served_b: np.ndarray,
    cost_b: np.ndarray,
    demand: np.ndarray,
    n_boot: int,
    seed: int,
    ci: float = 0.95,
) -> dict:
    """Capital of policy A against the capital policy family B needs for A's fill rate.

    A is one policy: `served_a`, `cost_a` are (n,). B is a ladder of K policies
    of rising service level: `served_b`, `cost_b` are (K, n). The result is
    capital(A) / capital(B at A's fill rate) - 1, with a percentile interval
    from resampling series; `share_reachable` is the share of resamples in
    which B's ladder spans A's fill rate.
    """

    def ratio(sa, ca, sb, cb, d) -> float:
        target = sa.sum() / d.sum()
        need = capital_at_fill(sb.sum(axis=1) / d.sum(), cb.sum(axis=1), target)
        return ca.sum() / need - 1.0

    point = ratio(served_a, cost_a, served_b, cost_b, demand)
    rng = np.random.default_rng(seed)
    n = len(demand)
    draws = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        draws[b] = ratio(served_a[idx], cost_a[idx], served_b[:, idx], cost_b[:, idx], demand[idx])
    ok = np.isfinite(draws)
    lo, hi = (np.quantile(draws[ok], [(1 - ci) / 2, 1 - (1 - ci) / 2]) if ok.any() else (np.nan, np.nan))
    return {
        "point": None if np.isnan(point) else float(point),
        "lo": None if np.isnan(lo) else float(lo),
        "hi": None if np.isnan(hi) else float(hi),
        "share_reachable": float(ok.mean()),
        "n_boot": n_boot,
        "ci": ci,
    }
