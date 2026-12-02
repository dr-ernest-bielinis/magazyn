"""Sales are not demand: how much demand hides behind stock-outs, and can it be recovered?

M5 does not flag stock-outs, so the main analysis cannot say how much demand
the sales figures miss. FreshRetailNet-50K (Wang et al., 2025) does: for every
store-product-day it gives the sales of each hour and an hourly out-of-stock
flag. This module

1. estimates the demand of the out-of-stock hours from the product's own
   hourly sales profile and the level of the day,
2. checks the estimate where the truth is known: hours in which the product
   WAS in stock are hidden with real stock-out patterns, recovered, and
   compared with what was actually sold,
3. applies the checked method to the real stock-outs.

The method is deliberately simple. For one store-product:

    profile[h]   mean sales in hour h over the days the product was in stock in that hour
    level[d]     (sales in the in-stock hours of day d + kappa * D) / (profile over the same hours + kappa * D)
    demand[d,h]  level[d] * profile[h]   for an out-of-stock hour;   the sales, otherwise

D is the profile summed over the business day. kappa shrinks the level of a
day with little in-stock evidence towards the product's normal day (level 1);
it is chosen on one half of the hidden days and reported on the other half.

Sales in the file are normalised by the publisher, so every result here is a
ratio, never a number of units.
"""

from __future__ import annotations

import hashlib
import json
import platform
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__
from .pipeline import _round

OPEN, CLOSE = 6, 22  # business hours of the publisher's own stock-out count (stock_hour6_22_cnt)
KAPPA_GRID = (0.0, 0.1, 0.25, 0.5, 1.0, 2.0, 4.0, float("inf"))
MASK_SHARE = 0.2  # share of the fully in-stock days that get an artificial stock-out
BUCKETS = ((1, 4), (5, 8), (9, 16))  # hidden business hours per day


@dataclass
class Frn:
    """FreshRetailNet panel restricted to business hours."""

    sales: np.ndarray  # (series, days, hours) float32
    oos: np.ndarray  # (series, days, hours) bool, True = out of stock in that hour
    meta: pd.DataFrame  # one row per series: store_id, product_id, first_category_id
    days: list[str]
    source: dict


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_frn(path: str | Path) -> Frn:
    """Read the FreshRetailNet training file into (series, days, hours) arrays."""
    import pyarrow.parquet as pq

    path = Path(path)
    pf = pq.ParquetFile(path)
    n_rows = pf.metadata.num_rows
    store = np.empty(n_rows, dtype=np.int64)
    product = np.empty(n_rows, dtype=np.int64)
    category = np.empty(n_rows, dtype=np.int64)
    day = np.empty(n_rows, dtype="datetime64[D]")
    sales = np.empty((n_rows, 24), dtype=np.float32)
    oos = np.empty((n_rows, 24), dtype=bool)
    cols = ["store_id", "product_id", "first_category_id", "dt", "hours_sale", "hours_stock_status"]
    at = 0
    for batch in pf.iter_batches(batch_size=200_000, columns=cols):
        k = batch.num_rows
        for name in ("hours_sale", "hours_stock_status"):
            lengths = np.asarray(batch.column(name).value_lengths())
            if (lengths != 24).any():
                raise ValueError(f"{name}: expected 24 hourly values in every row")
        store[at : at + k] = batch.column("store_id").to_numpy()
        product[at : at + k] = batch.column("product_id").to_numpy()
        category[at : at + k] = batch.column("first_category_id").to_numpy()
        day[at : at + k] = np.asarray(batch.column("dt").to_pylist(), dtype="datetime64[D]")
        sales[at : at + k] = np.asarray(batch.column("hours_sale").flatten()).reshape(k, 24)
        oos[at : at + k] = np.asarray(batch.column("hours_stock_status").flatten()).reshape(k, 24) != 0
        at += k

    order = np.lexsort((day, product, store))
    store, product, category, day = store[order], product[order], category[order], day[order]
    new_series = np.r_[True, (store[1:] != store[:-1]) | (product[1:] != product[:-1])]
    n_series = int(new_series.sum())
    n_days = n_rows // n_series
    if n_series * n_days != n_rows:
        raise ValueError("series do not all have the same number of days")
    days = day[:n_days]
    if not (day.reshape(n_series, n_days) == days[None, :]).all():
        raise ValueError("series do not share one calendar")
    total_all_hours = float(sales.sum(dtype=np.float64))
    hours = slice(OPEN, CLOSE)
    sales = sales[order][:, hours].reshape(n_series, n_days, CLOSE - OPEN)
    oos = oos[order][:, hours].reshape(n_series, n_days, CLOSE - OPEN)
    first = np.flatnonzero(new_series)
    meta = pd.DataFrame({"store_id": store[first], "product_id": product[first], "first_category_id": category[first]})
    source = {
        "path": path.name,
        "bytes": path.stat().st_size,
        "sha256": file_sha256(path),
        "n_rows": int(n_rows),
        "n_series": n_series,
        "n_days": int(n_days),
        "n_stores": int(meta.store_id.nunique()),
        "n_products": int(meta.product_id.nunique()),
        "first_day": str(days[0]),
        "last_day": str(days[-1]),
        "business_hours": [OPEN, CLOSE],
        "share_sales_outside_business_hours": float(1.0 - sales.sum(dtype=np.float64) / total_all_hours),
    }
    return Frn(sales=sales, oos=oos, meta=meta, days=[str(d) for d in days], source=source)


# ------------------------------------------------------------------ method


def hour_profile(sales: np.ndarray, hidden: np.ndarray) -> np.ndarray:
    """Mean sales per hour over the days the product was in stock in that hour, shape (series, hours).

    An hour that was never in stock borrows the shape of all products, scaled
    to the product's own level in the hours it does have.
    """
    seen = ~hidden
    count = seen.sum(axis=1)  # (series, hours)
    total = np.where(seen, sales, 0.0).sum(axis=1, dtype=np.float64)
    profile = np.divide(total, count, out=np.zeros_like(total), where=count > 0)
    pooled = total.sum(axis=0) / np.maximum(count.sum(axis=0), 1)  # all products, per hour
    missing = count == 0
    if missing.any():
        own = np.where(missing, 0.0, profile).sum(axis=1)
        ref = np.where(missing, 0.0, pooled[None, :]).sum(axis=1)
        level = np.divide(own, ref, out=np.ones_like(own), where=ref > 0)
        profile = np.where(missing, level[:, None] * pooled[None, :], profile)
    return profile


def recover(sales: np.ndarray, hidden: np.ndarray, profile: np.ndarray, kappa: float) -> np.ndarray:
    """Daily demand (series, days): sales of the visible hours plus the estimate for the hidden ones."""
    seen = ~hidden
    sold = np.where(seen, sales, 0.0).sum(axis=2, dtype=np.float64)  # (series, days)
    full_day = profile.sum(axis=1)[:, None]
    expected_seen = (seen * profile[:, None, :].astype(np.float32)).sum(axis=2, dtype=np.float64)
    expected_hidden = np.clip(full_day - expected_seen, 0.0, None)
    if np.isinf(kappa):
        level = np.ones_like(sold)
    else:
        prior = kappa * full_day
        level = np.divide(sold + prior, expected_seen + prior, out=np.ones_like(sold), where=(expected_seen + prior) > 0)
    return sold + level * expected_hidden


def _ratio_ci(num: np.ndarray, den: np.ndarray, n_boot: int, seed: int, ci: float = 0.95) -> dict[str, float]:
    """sum(num) / sum(den) with a percentile interval from resampling series (rows)."""
    point = float(num.sum() / den.sum())
    rng = np.random.default_rng(seed)
    n = len(num)
    draws = np.empty(n_boot)
    for start in range(0, n_boot, 50):
        idx = rng.integers(0, n, size=(min(50, n_boot - start), n))
        draws[start : start + len(idx)] = num[idx].sum(axis=1) / den[idx].sum(axis=1)
    lo, hi = np.quantile(draws, [(1 - ci) / 2, 1 - (1 - ci) / 2])
    return {"point": point, "lo": float(lo), "hi": float(hi)}


def masking_experiment(frn: Frn, seed: int, n_boot: int, log=print) -> tuple[dict, float]:
    """Hide in-stock hours with real stock-out patterns, recover them, compare with the truth.

    Returns the validation block of the results and the chosen kappa.
    """
    rng = np.random.default_rng(seed)
    n, D, H = frn.sales.shape
    oos_day = frn.oos.any(axis=2)  # (series, days) at least one out-of-stock business hour
    clean = ~oos_day
    donors = frn.oos[oos_day]  # (k, H) real stock-out patterns of single days
    if len(donors) == 0 or not clean.any():
        raise ValueError("the data need both days with and days without stock-outs")

    pick = clean & (rng.random((n, D)) < MASK_SHARE)
    si, di = np.nonzero(pick)
    masks = donors[rng.integers(0, len(donors), size=len(si))]
    hidden = frn.oos.copy()
    hidden[si, di] = masks  # these days had no stock-out, so the pattern replaces all-False
    tune = rng.random(len(si)) < 0.5
    truth = frn.sales[si, di].sum(axis=1, dtype=np.float64)
    naive = np.where(masks, 0.0, frn.sales[si, di]).sum(axis=1, dtype=np.float64)
    n_hidden = masks.sum(axis=1)

    profile = hour_profile(frn.sales, hidden)
    ev = ~tune
    tuning = []
    for kappa in KAPPA_GRID:
        est = recover(frn.sales, hidden, profile, kappa)[si, di]
        tuning.append(
            {
                "kappa": None if np.isinf(kappa) else kappa,
                "wape": float(np.abs(est - truth)[tune].sum() / truth[tune].sum()),
                "bias": float((est - truth)[tune].sum() / truth[tune].sum()),
                # the other half, for the sensitivity table; the choice below never looks at it
                "eval_wape": float(np.abs(est - truth)[ev].sum() / truth[ev].sum()),
                "eval_bias": float((est - truth)[ev].sum() / truth[ev].sum()),
            }
        )
    best = min(range(len(KAPPA_GRID)), key=lambda j: tuning[j]["wape"])
    kappa = KAPPA_GRID[best]
    log(f"    kappa chosen on the tuning half: {kappa}")
    est = recover(frn.sales, hidden, profile, kappa)[si, di]

    def per_series(values: np.ndarray, rows: np.ndarray) -> np.ndarray:
        return np.bincount(si[rows], weights=values[rows], minlength=n)

    def block(rows: np.ndarray) -> dict:
        t = per_series(truth, rows)
        out = {"n_days": int(rows.sum())}
        if truth[rows].sum() <= 0:  # no hidden day of this kind: nothing to score
            return {**out, "naive": None, "recovered": None}
        for name, values in (("naive", naive), ("recovered", est)):
            out[name] = {
                "bias": _ratio_ci(per_series(values - truth, rows), t, n_boot, seed),
                "wape": float(np.abs(values - truth)[rows].sum() / truth[rows].sum()),
            }
        return out

    validation = {
        "mask_share": MASK_SHARE,
        "n_clean_days": int(clean.sum()),
        "n_donor_patterns": int(len(donors)),
        "n_hidden_days": int(len(si)),
        "n_tune": int(tune.sum()),
        "n_eval": int(ev.sum()),
        "kappa_grid": [None if np.isinf(k) else k for k in KAPPA_GRID],
        "tuning": tuning,
        "kappa": None if np.isinf(kappa) else kappa,
        "eval": block(ev),
        "by_hidden_hours": [
            {"from": lo, "to": hi, **block(ev & (n_hidden >= lo) & (n_hidden <= hi))} for lo, hi in BUCKETS
        ],
    }
    return validation, kappa


def run_stockouts(path: str | Path, out_dir: str | Path = "results", seed: int = 20261201, n_boot: int = 500, log=print) -> dict:
    """Validate the recovery on hidden hours, apply it to the real stock-outs, write `stockouts.json`."""
    t_start = time.time()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log("1/3 reading the FreshRetailNet file")
    frn = load_frn(path)
    n, D, H = frn.sales.shape
    log(f"    {n} store-product series, {D} days, business hours {OPEN}:00-{CLOSE}:00")

    log("2/3 hiding in-stock hours and recovering them")
    validation, kappa = masking_experiment(frn, seed, n_boot, log)

    log("3/3 recovering the demand behind the real stock-outs")
    profile = hour_profile(frn.sales, frn.oos)
    demand = recover(frn.sales, frn.oos, profile, kappa)  # (series, days)
    sold = frn.sales.sum(axis=2, dtype=np.float64)
    sold_s, demand_s = sold.sum(axis=1), demand.sum(axis=1)
    keep = sold_s > 0
    uplift = _ratio_ci(demand_s - sold_s, sold_s, n_boot, seed)
    oos_day = frn.oos.any(axis=2)
    series_uplift = (demand_s[keep] - sold_s[keep]) / sold_s[keep]
    for row, k in zip(validation["tuning"], KAPPA_GRID):  # how much the answer depends on the shrinkage
        row["real_uplift"] = float(recover(frn.sales, frn.oos, profile, k).sum() / sold.sum() - 1)
    # are stock-out days ordinary days? sales of the in-stock hours against the product's profile
    seen = ~frn.oos
    seen_sales = np.where(seen, frn.sales, 0.0).sum(axis=2, dtype=np.float64)
    seen_profile = (seen * profile[:, None, :].astype(np.float32)).sum(axis=2, dtype=np.float64)
    by_category = []
    for cat, idx in frn.meta.groupby("first_category_id").indices.items():
        if sold_s[idx].sum() > 0:
            by_category.append(
                {
                    "category": int(cat),
                    "n_series": int(len(idx)),
                    "share_hours_oos": float(frn.oos[idx].mean()),
                    "uplift": float(demand_s[idx].sum() / sold_s[idx].sum() - 1),
                }
            )
    result = {
        "meta": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "runtime_seconds": round(time.time() - t_start, 1),
            "package_version": __version__,
            "python": platform.python_version(),
            "seed": seed,
            "n_boot": n_boot,
        },
        "data": {
            **frn.source,
            "share_hours_oos": float(frn.oos.mean()),
            "share_days_with_oos": float(oos_day.mean()),
            "mean_oos_hours_on_oos_days": float(frn.oos.sum(axis=2)[oos_day].mean()),
            "share_series_with_oos": float(oos_day.any(axis=1).mean()),
            "share_sales_in_oos_hours": float(frn.sales[frn.oos].sum(dtype=np.float64) / frn.sales.sum(dtype=np.float64)),
            "oos_share_by_hour": frn.oos.mean(axis=(0, 1)).tolist(),
        },
        "validation": validation,
        "real": {
            "kappa": validation["kappa"],
            "uplift": uplift,  # demand recovered / sales - 1
            "level_on_oos_days": float(seen_sales[oos_day].sum() / seen_profile[oos_day].sum()),
            "level_on_clean_days": float(seen_sales[~oos_day].sum() / seen_profile[~oos_day].sum()),
            "series_uplift_quantiles": {
                str(q): float(np.quantile(series_uplift, q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)
            },
            "by_category": sorted(by_category, key=lambda c: -c["uplift"]),
        },
    }
    (out_dir / "stockouts.json").write_text(json.dumps(_round(result), ensure_ascii=False, allow_nan=False))
    log(f"done in {result['meta']['runtime_seconds']} s -> {out_dir / 'stockouts.json'}")
    return result
