"""Stock-out module: the recovery by hand, then the whole run on a small synthetic file."""

import json

import numpy as np
import pandas as pd
import pytest

from magazyn.stockouts import CLOSE, OPEN, hour_profile, load_frn, recover, run_stockouts


def test_profile_ignores_hidden_hours():
    sales = np.array([[[2.0, 4.0], [4.0, 0.0], [6.0, 8.0]]], dtype=np.float32)  # 1 series, 3 days, 2 hours
    hidden = np.array([[[False, False], [False, True], [False, False]]])
    assert hour_profile(sales, hidden).tolist() == [[4.0, 6.0]]  # hour 2: mean of 4 and 8, the hidden day is left out


def test_recover_by_hand():
    profile = np.array([[4.0, 6.0]])
    sales = np.array([[[2.0, 0.0]]], dtype=np.float32)  # one day: first hour sold 2, second hour out of stock
    hidden = np.array([[[False, True]]])
    # level = 2 / 4 = 0.5 -> demand of the hidden hour 0.5 * 6 = 3 -> day 5
    assert recover(sales, hidden, profile, kappa=0.0).tolist() == [[5.0]]
    # kappa = infinity ignores the day: hidden hour gets the profile, 2 + 6
    assert recover(sales, hidden, profile, kappa=float("inf")).tolist() == [[8.0]]
    # kappa = 1: level = (2 + 10) / (4 + 10) -> 2 + 6 * 12 / 14
    assert recover(sales, hidden, profile, kappa=1.0)[0, 0] == pytest.approx(2 + 6 * 12 / 14)
    # nothing hidden: demand equals sales
    assert recover(sales, np.zeros_like(hidden), profile, kappa=0.0).tolist() == [[2.0]]


@pytest.fixture(scope="module")
def frn_file(tmp_path_factory):
    """A small file in the FreshRetailNet layout with a known demand process and end-of-day stock-outs."""
    rng = np.random.default_rng(4)
    n_series, n_days = 300, 40
    shape = np.zeros(24)
    shape[OPEN:CLOSE] = np.array([1, 2, 3, 4, 4, 3, 3, 4, 5, 6, 6, 5, 4, 3, 2, 1], dtype=float)
    shape /= shape.sum()
    rows = []
    days = pd.date_range("2024-03-28", periods=n_days).strftime("%Y-%m-%d")
    for s in range(n_series):
        base = rng.uniform(5, 30)
        for d in range(n_days):
            demand = rng.poisson(base * rng.uniform(0.6, 1.4) * shape * 10) / 10
            status = np.zeros(24, dtype=np.int64)
            if rng.random() < 0.3:  # stock runs out some hours before closing
                status[rng.integers(OPEN + 6, CLOSE) :] = 1
            sale = np.where(status == 1, 0.0, demand)
            rows.append((0, s % 7, 0, s % 4, 0, 0, s, days[d], float(sale.sum()), sale.tolist(), int(status[OPEN:CLOSE].sum()), status.tolist()))
    cols = ["city_id", "store_id", "management_group_id", "first_category_id", "second_category_id", "third_category_id",
            "product_id", "dt", "sale_amount", "hours_sale", "stock_hour6_22_cnt", "hours_stock_status"]
    path = tmp_path_factory.mktemp("frn") / "train.parquet"
    pd.DataFrame(rows, columns=cols).sample(frac=1, random_state=1).to_parquet(path, index=False)  # shuffled on purpose
    return path


def test_loader_shapes_and_order(frn_file):
    frn = load_frn(frn_file)
    assert frn.sales.shape == frn.oos.shape == (300, 40, CLOSE - OPEN)
    assert frn.days[0] == "2024-03-28" and len(frn.days) == 40
    assert frn.source["n_series"] == 300 and frn.source["n_rows"] == 12000
    assert frn.source["share_sales_outside_business_hours"] == pytest.approx(0.0, abs=1e-6)
    assert (frn.sales[frn.oos] == 0).all()  # the fixture sells nothing in an out-of-stock hour


def test_run_recovers_hidden_demand(frn_file, tmp_path):
    res = run_stockouts(frn_file, tmp_path, n_boot=100, log=lambda *a: None)
    loaded = json.loads((tmp_path / "stockouts.json").read_text())
    assert loaded["data"]["n_series"] == 300
    ev = res["validation"]["eval"]
    assert res["validation"]["n_tune"] + res["validation"]["n_eval"] == res["validation"]["n_hidden_days"]
    assert ev["naive"]["bias"]["point"] < -0.05  # hidden sales are missing from the naive figure
    assert abs(ev["recovered"]["bias"]["point"]) < 0.03  # the recovery is close to unbiased on this process
    assert ev["recovered"]["wape"] < ev["naive"]["wape"]
    assert res["real"]["uplift"]["point"] > 0  # real stock-outs hide demand
    assert sum(b["n_days"] for b in res["validation"]["by_hidden_hours"]) == ev["n_days"]


def test_sensitivity_rows_and_data_facts(frn_file, tmp_path):
    res = run_stockouts(frn_file, tmp_path, n_boot=50, log=lambda *a: None)
    rows = res["validation"]["tuning"]
    assert [r["kappa"] for r in rows] == res["validation"]["kappa_grid"]
    assert all({"wape", "bias", "eval_wape", "eval_bias", "real_uplift"} <= set(r) for r in rows)
    chosen = next(r for r in rows if r["kappa"] == res["validation"]["kappa"])
    assert chosen["wape"] == min(r["wape"] for r in rows)  # chosen on the tuning half only
    assert chosen["real_uplift"] == pytest.approx(res["real"]["uplift"]["point"])
    assert len(res["data"]["oos_share_by_hour"]) == CLOSE - OPEN
    assert res["data"]["share_sales_in_oos_hours"] == 0.0
    # in the fixture stock-outs are independent of the demand level, so both kinds of day sit near 1
    assert res["real"]["level_on_oos_days"] == pytest.approx(1.0, abs=0.05)
    assert res["real"]["level_on_clean_days"] == pytest.approx(1.0, abs=0.05)
