"""Independent recomputation of the headline numbers from the raw M5 files.

    python checks/verify_headline.py <M5 folder or zip> <results folder>

Uses numpy and pandas only, no function of the `magazyn` package. Inputs: the
raw CSV files, the list of eligible products with their classes and chosen
models (results/sku_parameters.csv) and the cached forecasts (results/cache).
Everything between them, from the weekly aggregation to the stock simulation,
is written again here, with plain loops where the package uses arrays. The
script recomputes the uniform policy at the benchmark service level and
compares it with results.json.
"""

from __future__ import annotations

import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd


def read_csv(source: Path, name: str, **kw) -> pd.DataFrame:
    if source.is_dir():
        return pd.read_csv(source / name, **kw)
    with zipfile.ZipFile(source) as archive:
        member = next(n for n in archive.namelist() if n.rsplit("/", 1)[-1] == name)
        return pd.read_csv(io.BytesIO(archive.read(member)), **kw)


def main(m5: Path, res_dir: Path) -> bool:
    R = json.loads((res_dir / "results.json").read_text())
    cfg = R["meta"]["config"]
    sku = pd.read_csv(res_dir / "sku_parameters.csv")
    stores = R["data"]["stores_used"]
    P, n_cal, n_test = cfg["protection_weeks"], cfg["n_cal"], cfg["n_test"]
    lead, review = cfg["lead_time_weeks"], cfg["review_weeks"]
    level = cfg["benchmark_level"]
    k_level = cfg["service_levels"].index(level)
    if cfg["case_pack"] != 1:
        raise SystemExit("this check covers case_pack = 1 only")

    # ---- 1. raw files -> weekly panel (only weeks with seven days) -------------------
    cal = read_csv(m5, "calendar.csv")
    sales = read_csv(m5, "sales_train_evaluation.csv")
    print(f"series in the file: {len(sales)}, day columns: {sum(c.startswith('d_') for c in sales.columns)}")
    sales = sales[sales.store_id.isin(stores)].reset_index(drop=True)
    day_cols = [c for c in sales.columns if c.startswith("d_")]
    week_of_day = cal.set_index("d")["wm_yr_wk"].loc[day_cols].to_numpy()
    days_in_week = pd.Series(week_of_day).value_counts()
    weeks = sorted(w for w, k in days_in_week.items() if k == 7)
    column = {w: j for j, w in enumerate(weeks)}
    daily = sales[day_cols].to_numpy(dtype=np.int64)
    units = np.zeros((len(sales), len(weeks)), dtype=np.int64)
    for j, w in enumerate(week_of_day):  # one pass over the days
        if w in column:
            units[:, column[w]] += daily[:, j]
    prices = read_csv(m5, "sell_prices.csv")
    prices = prices[prices.store_id.isin(stores)]
    key = prices.item_id + "_" + prices.store_id
    table = prices.assign(uid=key).pivot(index="uid", columns="wm_yr_wk", values="sell_price")
    uid = (sales.item_id + "_" + sales.store_id).to_numpy()
    price = table.reindex(index=uid, columns=weeks).ffill(axis=1).to_numpy()

    # ---- 2. eligible products, in the order of the results ---------------------------
    row_of = {u: i for i, u in enumerate(uid)}
    rows = np.array([row_of[u] for u in sku.uid])
    y_all, p_all = units[rows], price[rows]
    n, T = y_all.shape
    origins = np.arange(T - P - (n_cal + n_test) + 1, T - P + 1)  # last observed week of each window, 1-based
    print(f"eligible products: {n}, full weeks: {T}, forecast origins: {origins[0]}..{origins[-1]}")

    # the forecasts each product's chosen model made (cached by the main run)
    cubes: dict[str, np.ndarray] = {}
    for path in sorted((res_dir / "cache").glob("fc_*.npz")):
        with np.load(path) as z:
            for name in z.files:
                if name != "seconds" and z[name].shape == (n, n_cal + n_test, P):
                    wanted = {"ETS": f"_r{cfg['refit_local']}_", "GBM": f"_r{cfg['refit_global']}_"}.get(name)
                    if wanted is None or wanted in path.name:
                        cubes[name] = z[name]
    forecast = np.empty((n, n_cal + n_test, P))
    for model in sku.model.unique():
        mask = (sku.model == model).to_numpy()
        forecast[mask] = cubes[model][mask]

    checks: list[bool] = []

    def close(name: str, mine: float, theirs: float, tol: float = 5e-6) -> None:
        ok = abs(mine - theirs) <= tol * max(1.0, abs(theirs))  # results.json keeps six significant digits
        checks.append(ok)
        print(f"  {'OK  ' if ok else 'DIFF'} {name}: recomputed {mine:.6f} | results.json {theirs:.6f}")

    # ---- 3. demand and revenue ----------------------------------------------------------
    decision = origins + 1
    test_weeks = decision[n_cal:]
    d_test = y_all[:, test_weeks - 1].astype(float)
    pr_test = p_all[:, test_weeks - 1]
    close("demand in units, test year", d_test.sum(), R["design"]["demand_units_test"])
    close("demand in value, test year", (d_test * pr_test).sum(), R["design"]["demand_value_test"])
    c_end = int(decision[n_cal]) - 1
    c_start = c_end - cfg["class_window_weeks"]
    revenue = np.nansum(y_all[:, c_start:c_end] * p_all[:, c_start:c_end], axis=1)
    close("revenue in the class window", revenue.sum(), R["design"]["revenue_class_window"])

    # ---- 4. forecast accuracy in the test year ------------------------------------------
    first = (y_all > 0).argmax(axis=1)
    scale = np.empty(n)
    for i in range(n):
        history = y_all[i, first[i] : origins[0]].astype(float)  # first sale .. last training week
        scale[i] = np.mean(np.diff(history) ** 2) if len(history) > 1 else np.nan
    scale[scale == 0] = np.nan
    Y = np.stack([y_all[:, origins + j] for j in range(P)], axis=2).astype(float)  # week origin + 1 + j
    test = slice(n_cal, n_cal + n_test)
    rmsse = np.sqrt(((Y[:, test] - forecast[:, test]) ** 2).mean(axis=(1, 2)) / scale)
    ok = np.isfinite(rmsse) & (revenue > 0)
    close("wRMSSE of the selected forecasts", (rmsse[ok] * revenue[ok]).sum() / revenue[ok].sum(), R["accuracy"]["selected"]["test"]["all"]["wrmsse"])
    close("bias of the selected forecasts", (forecast[:, test] - Y[:, test]).sum() / Y[:, test].sum(), R["accuracy"]["selected"]["test"]["all"]["bias"])

    # ---- 5. order-up-to level: pooled conformal quantile of the scaled errors -----------
    DP, FP = Y.sum(axis=2), forecast.sum(axis=2)
    n_scores = n_cal - P + 1
    err = (DP - FP)[:, :n_scores]
    s = np.sqrt((err**2).mean(axis=1))
    score = err / np.where(s > 0, s, 1.0)[:, None]
    q = np.empty(n)
    for group in sku.group.unique():
        members = (sku.group == group).to_numpy()
        pool = (sku.pattern == group.split("|")[1]).to_numpy() if group.startswith("*|") else members
        pooled = np.sort(score[pool].ravel())
        rank = min(len(pooled), math.ceil((len(pooled) + 1) * level))
        q[members] = pooled[rank - 1]
    S = np.clip(FP + (q * s)[:, None], 0.0, None)
    close(f"coverage at {level:.0%}, test year", (DP[:, test] <= S[:, test]).mean(), R["calibration"]["coverage_test"][k_level])

    # ---- 6. the policy, one product and one week at a time ------------------------------
    S_test = S[:, test]
    capital = served = stockout_weeks = 0.0
    for i in range(n):
        on_hand = math.ceil(S_test[i, 0] - 1e-9)
        pipeline = [0] * lead  # pipeline[0] arrives at the start of the next week
        value = 0.0
        for w in range(n_test):
            on_hand += pipeline.pop(0)
            pipeline.append(0)
            if w % review == 0:
                order = math.ceil(max(0.0, S_test[i, w] - on_hand - sum(pipeline)) - 1e-9)
                pipeline[lead - 1] += order
            start = on_hand
            sold = min(d_test[i, w], on_hand)
            stockout_weeks += d_test[i, w] > on_hand
            on_hand -= sold
            served += sold
            value += (start + on_hand) / 2 * pr_test[i, w]
        capital += value / n_test
    uniform = R["uniform"][k_level]["test"]
    close(f"capital, uniform {level:.0%}", capital, uniform["capital"])
    close(f"fill rate in units, uniform {level:.0%}", served / d_test.sum(), uniform["fill_units"])
    close("share of product-weeks with a stock-out", stockout_weeks / (n * n_test), uniform["stockout_weeks_share"])
    print("ALL CHECKS PASSED" if all(checks) else "SOME CHECKS FAILED")
    return all(checks)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    raise SystemExit(0 if main(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
