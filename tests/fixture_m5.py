"""Synthetic sales and prices in the exact M5 file layout. Used by the tests only.

Results reported by the project always come from the real M5 files; this
generator exists so the test-suite runs in seconds and without the 48 MB
download. The calendar is the real M5 calendar (tests/data/calendar.csv), so
weeks, events and SNAP flags behave as in the real data.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

CATS = {"FOODS": ["FOODS_1", "FOODS_2"], "HOBBIES": ["HOBBIES_1"], "HOUSEHOLD": ["HOUSEHOLD_1"]}
REAL_CALENDAR = Path(__file__).parent / "data" / "calendar.csv"


def make_m5_zip(
    out_dir: Path,
    n_items: int = 60,
    n_weeks: int = 170,
    extra_days: int = 2,
    stores: tuple[str, ...] = ("CA_1", "TX_1"),
    seed: int = 7,
) -> Path:
    """Write calendar.csv, sales_train_evaluation.csv and sell_prices.csv into a zip."""
    rng = np.random.default_rng(seed)
    n_days = n_weeks * 7 + extra_days
    # dates, Walmart weeks, events and SNAP flags are the real M5 calendar; only sales and prices are synthetic
    cal = pd.read_csv(REAL_CALENDAR)
    if n_days + 28 > len(cal):
        raise ValueError(f"the real calendar holds {len(cal)} days; asked for {n_days + 28}")
    cal = cal.iloc[: n_days + 28].reset_index(drop=True)  # the calendar runs past the sales, as in M5
    week_idx = np.arange(len(cal)) // 7
    week_ids = cal["wm_yr_wk"].to_numpy()[::7]  # one id per week, in order
    depts = [(cat, dept) for cat, ds in CATS.items() for dept in ds]
    sales_rows, price_rows = [], []
    day = np.arange(n_days)
    weekly_season = 1 + 0.25 * np.sin(2 * np.pi * (day % 7) / 7)
    yearly_season = 1 + 0.30 * np.sin(2 * np.pi * day / 364)
    for j in range(n_items):
        cat, dept = depts[j % len(depts)]
        item_id = f"{dept}_{j + 1:03d}"
        kind = j % 4  # 0 smooth, 1 erratic, 2 intermittent, 3 lumpy
        base_price = float(np.round(rng.uniform(1.0, 20.0), 2))
        launch_week = 0 if j % 5 else int(rng.integers(5, n_weeks // 2))
        for store in stores:
            n_price_weeks = week_idx.max() + 1
            promo = rng.random(n_price_weeks) < 0.08
            price_w = np.round(base_price * np.where(promo, 0.8, 1.0), 2)
            price_d = price_w[week_idx[:n_days]]
            effect = (price_d / base_price) ** -1.5
            if kind == 0:
                lam = rng.uniform(4, 9) * weekly_season * yearly_season * effect
                y = rng.poisson(lam)
            elif kind == 1:
                lam = rng.uniform(2, 5) * weekly_season * effect
                y = rng.negative_binomial(1.2, 1.2 / (1.2 + lam))
            elif kind == 2:
                y = rng.poisson(rng.uniform(0.05, 0.15) * effect)
            else:
                hit = rng.random(n_days) < rng.uniform(0.03, 0.08)
                y = hit * rng.negative_binomial(1.0, 0.15, n_days)
            y = np.where(week_idx[:n_days] < launch_week, 0, y).astype(int)
            sales_rows.append(
                [f"{item_id}_{store}_evaluation", item_id, dept, cat, store, store.split("_")[0], *y.tolist()]
            )
            for w in range(launch_week, n_price_weeks):
                price_rows.append([store, item_id, int(week_ids[w]), float(price_w[w])])

    sales = pd.DataFrame(
        sales_rows,
        columns=["id", "item_id", "dept_id", "cat_id", "store_id", "state_id", *[f"d_{i + 1}" for i in range(n_days)]],
    )
    prices = pd.DataFrame(price_rows, columns=["store_id", "item_id", "wm_yr_wk", "sell_price"])

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / "m5_fixture.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("calendar.csv", cal.to_csv(index=False))
        z.writestr("sales_train_evaluation.csv", sales.to_csv(index=False))
        z.writestr("sell_prices.csv", prices.to_csv(index=False))
    return zip_path
