"""Forecast accuracy measures.

RMSSE (the scaled error of the M5 competition) is the selection criterion: it
is based on squared errors, so it rewards forecasts of the mean, which is the
quantity an inventory calculation needs. WAPE and bias are reported next to it
because they are the measures practitioners read; WAPE alone would favour
forecasts that are too low on intermittent series (Kolassa, 2016).
"""

from __future__ import annotations

import numpy as np


def wape(y: np.ndarray, f: np.ndarray) -> float:
    """Weighted absolute percentage error: sum|y - f| / sum(y)."""
    total = float(np.sum(y))
    return float(np.sum(np.abs(y - f)) / total) if total > 0 else float("nan")


def bias(y: np.ndarray, f: np.ndarray) -> float:
    """Relative bias: sum(f - y) / sum(y). Positive = over-forecast."""
    total = float(np.sum(y))
    return float(np.sum(f - y) / total) if total > 0 else float("nan")


def insample_scale(units: np.ndarray, first: np.ndarray, end: int) -> np.ndarray:
    """Mean squared week-to-week change of each series between its first sale and `end`.

    `first` is the 0-based column of the first non-zero sale, `end` is exclusive.
    This is the denominator of the RMSSE (Makridakis et al., 2022).
    """
    n = units.shape[0]
    scale = np.full(n, np.nan)
    diff2 = np.diff(units[:, :end], axis=1) ** 2
    cols = np.arange(diff2.shape[1])
    mask = cols[None, :] >= first[:, None]  # change from week c to c+1, both after the first sale
    count = mask.sum(axis=1)
    ok = count > 0
    scale[ok] = (diff2 * mask).sum(axis=1)[ok] / count[ok]
    scale[scale == 0] = np.nan
    return scale


def rmsse(y: np.ndarray, f: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """Root mean squared scaled error per series; y and f are (n_series, ...)."""
    axes = tuple(range(1, y.ndim))
    return np.sqrt(np.mean((y - f) ** 2, axis=axes) / scale)


def weighted_mean(x: np.ndarray, w: np.ndarray) -> float:
    """Weighted mean that ignores NaN entries of x."""
    ok = ~np.isnan(x) & (w > 0)
    return float(np.sum(x[ok] * w[ok]) / np.sum(w[ok])) if ok.any() else float("nan")


def insample_mae(units: np.ndarray, first: np.ndarray, end: int) -> np.ndarray:
    """Mean absolute week-to-week change from the first sale up to column `end` (exclusive).

    The scale of the scaled quantile loss (SQL) and of the scaled quantile change
    (SQC): the in-sample one-step naive error, as in the M5 uncertainty track.
    """
    d = np.abs(np.diff(units[:, :end].astype(float), axis=1))
    cols = np.arange(d.shape[1])[None, :]
    mask = cols >= first[:, None]
    count = mask.sum(axis=1)
    total = np.where(mask, d, 0.0).sum(axis=1)
    return np.where(count > 0, total / np.maximum(count, 1), np.nan)


def pinball(y: np.ndarray, q: np.ndarray, tau: float) -> np.ndarray:
    """Quantile (pinball) loss of the quantile forecast `q` at level `tau`, elementwise."""
    d = np.asarray(y, dtype=float) - np.asarray(q, dtype=float)
    return np.where(d >= 0, tau * d, (tau - 1.0) * d)
