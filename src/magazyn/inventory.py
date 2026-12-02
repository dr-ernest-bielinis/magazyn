"""Safety stock from empirical forecast errors, and a week-by-week policy simulation.

Safety stock
    The order-up-to level of week t is  S = F + q * s, where F is the forecast
    of demand over the protection interval (lead time + review period), s is
    the series' own error scale and q is an empirical quantile of the scaled
    forecast errors, pooled over the series of the same demand class.
    No distribution is assumed (Trapero, Cardos & Kourentzes, 2019). The
    quantile is the split-conformal one, ceil((n + 1) * alpha) / n, taken
    within each group (Lei et al., 2018; Angelopoulos & Bates, 2023).

Policy
    Periodic review, order-up-to (R, S), lost sales: at every review the stock
    on hand plus the stock on order is raised to S; demand that finds an empty
    shelf is lost (Silver, Pyke & Thomas, 2017; Bijvank & Vis, 2011).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass
class Calibration:
    scale: np.ndarray  # (n,) error scale of each series over the protection interval
    q_series: np.ndarray  # (n, K) quantile multiplier of each series, one column per service level
    q_group: dict[str, list[float]]  # group -> quantile per service level
    loss_series: np.ndarray  # (n, K) expected scaled shortage E[(r - q)+] of each series' group
    loss_group: dict[str, list[float]]  # group -> expected scaled shortage per service level
    n_scores: dict[str, int]  # group -> number of pooled errors behind the quantiles
    n_zero_scale: int  # series whose calibration errors are all zero


def conformal_rank(n: int, alpha: float) -> int:
    """Rank (1-based) of the order statistic used as the split-conformal quantile."""
    return min(n, math.ceil((n + 1) * alpha))


def calibrate(
    err: np.ndarray,
    groups: np.ndarray,
    pattern: np.ndarray,
    levels: tuple[float, ...],
) -> Calibration:
    """Quantile multipliers from calibration errors.

    err: (n, W) protection-interval errors, demand minus forecast.
    groups: pooling group per series; a label '*|pattern' pools every series of that pattern.
    """
    scale = np.sqrt(np.mean(err**2, axis=1))
    zero = scale == 0
    safe = np.where(zero, 1.0, scale)
    scores = err / safe[:, None]

    q_series = np.zeros((err.shape[0], len(levels)))
    loss_series = np.zeros((err.shape[0], len(levels)))
    q_group: dict[str, list[float]] = {}
    loss_group: dict[str, list[float]] = {}
    n_scores: dict[str, int] = {}
    for g in np.unique(groups):
        members = groups == g
        pool = (pattern == g.split("|", 1)[1]) if g.startswith("*|") else members
        pooled = np.sort(scores[pool].ravel())
        n = pooled.size
        qs = [float(pooled[conformal_rank(n, a) - 1]) for a in levels]
        # empirical loss function: mean scaled shortage if the level is set at q
        loss = [float(np.clip(pooled - q, 0.0, None).mean()) for q in qs]
        q_series[members] = qs
        loss_series[members] = loss
        q_group[str(g)] = qs
        loss_group[str(g)] = loss
        n_scores[str(g)] = int(n)
    return Calibration(
        scale=scale,
        q_series=q_series,
        q_group=q_group,
        loss_series=loss_series,
        loss_group=loss_group,
        n_scores=n_scores,
        n_zero_scale=int(zero.sum()),
    )


def expected_shortage(cal: Calibration) -> np.ndarray:
    """Expected units short per review cycle, shape (n, K).

    With S = F + q * s the shortage over the protection interval is
    (D - S)+ = s * (r - q)+, where r is the scaled forecast error. Its mean is
    estimated from the pooled errors of the series' group, so the estimate
    does not hinge on whether one particular item happened to run out.
    """
    return cal.scale[:, None] * cal.loss_series


def order_up_to(forecast_p: np.ndarray, cal: Calibration) -> np.ndarray:
    """Order-up-to levels, shape (K, n, W): forecast over the protection interval plus safety stock."""
    safety = cal.q_series.T[:, :, None] * cal.scale[None, :, None]  # (K, n, 1)
    return np.clip(forecast_p[None, :, :] + safety, 0.0, None)


def coverage(demand_p: np.ndarray, levels_up_to: np.ndarray) -> np.ndarray:
    """Share of series-weeks in which demand over the protection interval stayed within S, per level."""
    return (demand_p[None, :, :] <= levels_up_to + 1e-9).mean(axis=(1, 2))


def simulate(
    S: np.ndarray,
    demand: np.ndarray,
    price: np.ndarray,
    lead_time: int,
    case_pack: int = 1,
    return_paths: bool = False,
    review: int = 1,
) -> dict[str, np.ndarray]:
    """Simulate the order-up-to policy week by week with lost sales.

    S: (..., n, W) order-up-to level of every decision week.
    demand, price: (n, W) actual unit demand and shelf price of the same weeks.
    lead_time: weeks between placing an order and receiving it (>= 1).
    review: an order is placed every `review` weeks, starting with the first week.

    Timeline of week w: receive the order due -> review and order -> sell.
    Returns per-series totals; with `return_paths` also the weekly stock path.
    """
    if lead_time < 1:
        raise ValueError("lead_time must be at least one week")
    if review < 1:
        raise ValueError("review must be at least one week")
    W = S.shape[-1]
    lead = S.shape[:-1]

    def pack(x: np.ndarray) -> np.ndarray:
        return np.ceil(x / case_pack - 1e-9) * case_pack if case_pack else x

    on_hand = pack(S[..., 0].astype(float))
    pipeline = np.zeros(lead + (lead_time,))
    served_units = np.zeros(lead)
    served_value = np.zeros(lead)
    inv_units = np.zeros(lead)
    inv_value = np.zeros(lead)
    stockout_weeks = np.zeros(lead)
    ordered_units = np.zeros(lead)
    paths = {k: np.zeros(lead + (W,)) for k in ("start", "end", "order", "sales")} if return_paths else None

    for w in range(W):
        on_hand = on_hand + pipeline[..., 0]
        pipeline[..., :-1] = pipeline[..., 1:]
        pipeline[..., -1] = 0.0
        if w % review == 0:
            position = on_hand + pipeline.sum(axis=-1)
            order = pack(np.clip(S[..., w] - position, 0.0, None))
            pipeline[..., lead_time - 1] += order
        else:
            order = np.zeros(lead)

        start = on_hand
        d = demand[:, w]
        sales = np.minimum(d, start)
        on_hand = start - sales

        served_units += sales
        served_value += sales * price[:, w]
        inv_units += (start + on_hand) / 2.0
        inv_value += (start + on_hand) / 2.0 * price[:, w]
        stockout_weeks += d > start + 1e-9
        ordered_units += order
        if paths is not None:
            paths["start"][..., w] = start
            paths["end"][..., w] = on_hand
            paths["order"][..., w] = order
            paths["sales"][..., w] = sales

    out = {
        "served_units": served_units,
        "served_value": served_value,
        "demand_units": np.broadcast_to(demand.sum(axis=1), lead).copy(),
        "demand_value": np.broadcast_to((demand * price).sum(axis=1), lead).copy(),
        "inv_units": inv_units / W,  # average stock on hand
        "inv_value": inv_value / W,  # average stock on hand at shelf prices
        "stockout_weeks": stockout_weeks,
        "ordered_units": ordered_units,
    }
    if paths is not None:
        out["paths"] = paths
    return out
