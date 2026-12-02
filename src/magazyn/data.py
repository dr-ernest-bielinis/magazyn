"""Load the M5 (Walmart) files and aggregate daily unit sales to Walmart weeks.

The loader reads the original competition files, either from the zip archive
or from a folder that holds the extracted CSV files:

    calendar.csv                 one row per day (date, wm_yr_wk, events, SNAP flags)
    sales_train_evaluation.csv   one row per item x store, one column per day (d_1 .. d_1941)
    sell_prices.csv              one row per store x item x week

Nothing is imputed. A week enters the panel only if all seven of its days are
present in the sales file, and prices stay missing (NaN) for the weeks in
which an item was not listed.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

SALES_FILE = "sales_train_evaluation.csv"
CALENDAR_FILE = "calendar.csv"
PRICES_FILE = "sell_prices.csv"
ID_COLS = ["id", "item_id", "dept_id", "cat_id", "store_id", "state_id"]


@dataclass
class Panel:
    """Weekly panel: one row per series, one column per week."""

    meta: pd.DataFrame  # uid, item_id, dept_id, cat_id, store_id, state_id
    weeks: pd.DataFrame  # t (1..T), wm_yr_wk, week_start, week_end, snap_<state>, event_days, weekofyear, month
    units: np.ndarray  # (n_series, T) weekly unit sales
    price: np.ndarray  # (n_series, T) weekly shelf price, NaN while the item is not listed
    source: dict  # provenance: file names, row counts, dropped partial weeks

    @property
    def n_series(self) -> int:
        return self.units.shape[0]

    @property
    def n_weeks(self) -> int:
        return self.units.shape[1]


def _open(path: Path, name: str) -> io.BufferedIOBase:
    """Open one M5 file from a zip archive or from a folder."""
    if path.is_dir():
        return open(path / name, "rb")
    archive = zipfile.ZipFile(path)
    matches = [n for n in archive.namelist() if n.rsplit("/", 1)[-1] == name]
    if not matches:
        raise FileNotFoundError(f"{name} not found in {path}")
    return archive.open(matches[0])


def file_fingerprints(path: str | Path) -> list[dict]:
    """Name, size in bytes and SHA-256 of the three M5 files that are read.

    The files are hashed as stored CSV content, so the same fingerprints come
    out of the zip archive and out of a folder with the extracted files.
    """
    import hashlib

    path = Path(path)
    out = []
    for name in (CALENDAR_FILE, SALES_FILE, PRICES_FILE):
        digest, size = hashlib.sha256(), 0
        with _open(path, name) as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                digest.update(block)
                size += len(block)
        out.append({"name": name, "bytes": size, "sha256": digest.hexdigest()})
    return out


def load_m5(path: str | Path, stores: tuple[str, ...] | None = None) -> Panel:
    """Read the M5 files and return the weekly panel for the chosen stores.

    `stores=None` keeps all ten stores.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"M5 data not found: {path}")

    # --- calendar: day -> Walmart week ------------------------------------
    with _open(path, CALENDAR_FILE) as fh:
        cal = pd.read_csv(fh, parse_dates=["date"])
    cal["event_day"] = cal["event_name_1"].notna().astype(int)
    snap_cols = [c for c in cal.columns if c.startswith("snap_")]

    # --- daily sales (wide) -----------------------------------------------
    with _open(path, SALES_FILE) as fh:
        header = pd.read_csv(fh, nrows=0).columns.tolist()
    day_cols = [c for c in header if c.startswith("d_")]
    dtypes = {c: "int32" for c in day_cols}
    with _open(path, SALES_FILE) as fh:
        sales = pd.read_csv(fh, dtype=dtypes)
    n_rows_all = len(sales)
    all_stores = sorted(sales["store_id"].unique())
    if stores:
        unknown = sorted(set(stores) - set(all_stores))
        if unknown:
            raise ValueError(f"Unknown store(s) {unknown}; available: {all_stores}")
        sales = sales[sales["store_id"].isin(stores)].reset_index(drop=True)

    # --- weeks: keep only weeks with all seven days in the sales file -----
    cal_days = cal.set_index("d").loc[day_cols]
    week_id = cal_days["wm_yr_wk"].to_numpy()
    if not np.all(np.diff(week_id) >= 0):
        raise ValueError("calendar.csv is not sorted by week")
    week_values, first_day, day_count = np.unique(week_id, return_index=True, return_counts=True)
    full = day_count == 7
    daily = sales[day_cols].to_numpy(dtype=np.float64)
    weekly_all = np.add.reduceat(daily, first_day, axis=1)
    units = weekly_all[:, full]
    kept_weeks = week_values[full]

    grp = cal_days.groupby("wm_yr_wk", sort=True)
    weeks = pd.DataFrame(
        {
            "wm_yr_wk": week_values,
            "week_start": grp["date"].min().to_numpy(),
            "week_end": grp["date"].max().to_numpy(),
            "event_days": grp["event_day"].sum().to_numpy(),
        }
    )
    for c in snap_cols:
        weeks[c] = grp[c].sum().to_numpy()
    weeks = weeks[full].reset_index(drop=True)
    weeks.insert(0, "t", np.arange(1, len(weeks) + 1))
    weeks["weekofyear"] = weeks["week_start"].dt.isocalendar().week.astype(int)
    weeks["month"] = weeks["week_start"].dt.month.astype(int)

    # --- weekly prices ----------------------------------------------------
    with _open(path, PRICES_FILE) as fh:
        prices = pd.read_csv(fh, dtype={"wm_yr_wk": "int32", "sell_price": "float64"})
    prices = prices[prices["store_id"].isin(sales["store_id"].unique())]
    prices = prices[prices["wm_yr_wk"].isin(kept_weeks)]

    meta = sales[["item_id", "dept_id", "cat_id", "store_id", "state_id"]].copy()
    meta.insert(0, "uid", meta["item_id"] + "_" + meta["store_id"])
    if meta["uid"].duplicated().any():
        raise ValueError("duplicate item x store rows in the sales file")

    row_of = pd.Series(np.arange(len(meta)), index=meta["uid"])
    col_of = pd.Series(np.arange(len(kept_weeks)), index=kept_weeks)
    r = row_of.reindex(prices["item_id"] + "_" + prices["store_id"]).to_numpy()
    c = col_of.reindex(prices["wm_yr_wk"]).to_numpy()
    ok = ~np.isnan(r) & ~np.isnan(c)
    price = np.full(units.shape, np.nan)
    price[r[ok].astype(int), c[ok].astype(int)] = prices["sell_price"].to_numpy()[ok]

    source = {
        "path": str(path.name),
        "sales_file": SALES_FILE,
        "series_in_file": int(n_rows_all),
        "stores_in_file": all_stores,
        "stores_used": sorted(sales["store_id"].unique().tolist()),
        "days_in_file": int(len(day_cols)),
        "first_day": str(cal_days["date"].iloc[0].date()),
        "last_day": str(cal_days["date"].iloc[-1].date()),
        "weeks_total": int(len(week_values)),
        "weeks_full": int(full.sum()),
        "partial_weeks_dropped": [int(w) for w in week_values[~full]],
        "days_dropped": int(day_count[~full].sum()),
    }
    return Panel(meta=meta.reset_index(drop=True), weeks=weeks, units=units, price=price, source=source)
