"""Demand classes: ABC by revenue and the Syntetos-Boylan-Croston demand pattern.

ABC ranks items by revenue. The demand pattern follows Syntetos, Boylan and
Croston (2005): the average inter-demand interval (ADI) and the squared
coefficient of variation of the non-zero demand sizes (CV2) split series into
smooth, erratic, intermittent and lumpy, with cut-offs ADI = 1.32, CV2 = 0.49.
"""

from __future__ import annotations

import numpy as np

PATTERNS = ("smooth", "erratic", "intermittent", "lumpy")
ABC = ("A", "B", "C")


def abc_classes(revenue: np.ndarray, cuts: tuple[float, float] = (0.80, 0.95)) -> np.ndarray:
    """A / B / C by cumulative revenue share, largest items first.

    An item is A while the cumulative share *before* it is below the first
    cut, so the item that crosses the cut still belongs to the higher class.
    """
    revenue = np.asarray(revenue, dtype=float)
    out = np.full(revenue.shape, "C", dtype=object)
    total = revenue.sum()
    if total <= 0:
        return out
    order = np.argsort(-revenue, kind="stable")
    share_before = (np.cumsum(revenue[order]) - revenue[order]) / total
    cls = np.where(share_before < cuts[0], "A", np.where(share_before < cuts[1], "B", "C"))
    out[order] = cls
    out[revenue <= 0] = "C"
    return out


def adi_cv2(units: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """ADI and CV2 per series for a (n_series, n_periods) window.

    ADI = periods / periods with demand. CV2 = (std / mean)^2 of the non-zero
    demand sizes (population std). Series without any demand return NaN.
    """
    units = np.asarray(units, dtype=float)
    positive = units > 0
    n_pos = positive.sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        adi = np.where(n_pos > 0, units.shape[1] / n_pos, np.nan)
        mean = np.where(n_pos > 0, np.where(positive, units, 0).sum(axis=1) / n_pos, np.nan)
        var = np.where(n_pos > 0, (np.where(positive, (units - mean[:, None]) ** 2, 0)).sum(axis=1) / n_pos, np.nan)
        cv2 = var / mean**2
    return adi, cv2


def demand_pattern(units: np.ndarray, adi_cut: float = 1.32, cv2_cut: float = 0.49) -> np.ndarray:
    """smooth / erratic / intermittent / lumpy; 'none' when the window holds no sales."""
    adi, cv2 = adi_cv2(units)
    out = np.full(adi.shape, "none", dtype=object)
    has = ~np.isnan(adi)
    out[has & (adi < adi_cut) & (cv2 < cv2_cut)] = "smooth"
    out[has & (adi < adi_cut) & (cv2 >= cv2_cut)] = "erratic"
    out[has & (adi >= adi_cut) & (cv2 < cv2_cut)] = "intermittent"
    out[has & (adi >= adi_cut) & (cv2 >= cv2_cut)] = "lumpy"
    return out


def pooling_groups(abc: np.ndarray, pattern: np.ndarray, min_size: int = 30) -> np.ndarray:
    """Group label used to pool forecast errors: 'A|smooth', ...

    A group smaller than `min_size` series is merged into its demand pattern
    ('*|smooth'), so every quantile rests on enough observations.
    """
    full = np.array([f"{a}|{p}" for a, p in zip(abc, pattern)], dtype=object)
    labels, counts = np.unique(full, return_counts=True)
    small = set(labels[counts < min_size])
    return np.array([f"*|{p}" if g in small else g for g, p in zip(full, pattern)], dtype=object)
