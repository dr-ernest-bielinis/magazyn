import json

import numpy as np
import pandas as pd
import pytest

from magazyn.config import Config
from magazyn.pipeline import run


@pytest.fixture(scope="module")
def results(m5_zip, tmp_path_factory):
    out = tmp_path_factory.mktemp("results")
    cfg = Config(n_jobs=1, gbm_max_iter=40, n_boot=200, n_budgets=7, min_group_size=5)
    return run(m5_zip, cfg, out_dir=out, log=lambda *a: None), out


def test_outputs_exist_and_are_strict_json(results):
    res, out = results
    text = (out / "results.json").read_text()
    assert "NaN" not in text and "Infinity" not in text
    loaded = json.loads(text)
    assert loaded["data"]["n_eligible"] == res["data"]["n_eligible"]
    sku = pd.read_csv(out / "sku_parameters.csv")
    assert len(sku) == res["data"]["n_eligible"]
    assert sku["uid"].is_unique


def test_exclusions_add_up(results):
    res, _ = results
    d = res["data"]
    assert d["n_eligible"] + sum(d["excluded"].values()) == d["n_series_loaded"]
    assert d["md5_matches_zenodo"] is False  # the fixture is not the M5 archive


def test_uniform_policies_are_ordered(results):
    res, _ = results
    capital = [u["test"]["capital"] for u in res["uniform"]]
    fill = [u["test"]["fill_units"] for u in res["uniform"]]
    planned = [u["planned"]["fill_units"] for u in res["uniform"]]
    assert capital == sorted(capital) and fill == sorted(fill) and planned == sorted(planned)
    assert all(0 < f <= 1 for f in fill)
    cov = res["calibration"]["coverage_cal"]
    assert all(c >= a - 1e-9 for c, a in zip(cov, res["calibration"]["levels"])), "calibration coverage is guaranteed"


def test_frontier_is_monotone_and_within_budget(results):
    res, _ = results
    for objective in ("units", "value"):
        frontier = res["optimisation"][objective]["frontier"]
        key = f"fill_{objective}"
        planned = [f["planned"][key] for f in frontier]
        assert all(b >= a - 1e-9 for a, b in zip(planned, planned[1:]))
        assert all(f["planned"]["capital"] <= f["budget"] * (1 + 1e-6) for f in frontier)
        assert all(f["optimal"] for f in frontier)
        assert all(sum(f["mix"]["all"]) == res["data"]["n_eligible"] for f in frontier)


def test_optimiser_never_plans_worse_than_equal_levels(results):
    res, _ = results
    kb = res["benchmark_index"]
    uni = res["uniform"][kb]["planned"]
    for objective in ("units", "value"):
        block = res["optimisation"][objective]
        key = f"fill_{objective}"
        assert block["same_budget"]["planned"][key] >= uni[key] - 1e-9
        assert block["same_budget"]["planned"]["capital"] <= uni["capital"] * (1 + 1e-6)
        assert block["same_service"]["planned"]["capital"] <= uni["capital"] * (1 + 1e-6)
        assert block["same_service"]["planned"][key] >= uni[key] - 1e-9


def test_value_objective_reproduces_equal_service_levels(results):
    """Theory: with revenue served against stock value, equal stock-out risk is optimal."""
    res, _ = results
    kb = res["benchmark_index"]
    mix = np.array(res["optimisation"]["value"]["same_budget"]["mix"]["all"])
    assert mix[kb] / mix.sum() > 0.6
    diff = res["optimisation"]["value"]["same_budget"]["vs_uniform"]["value"]["fill_diff"]["point"]
    assert abs(diff) < 0.003


def test_cheap_items_get_higher_service_under_the_units_objective(results):
    res, _ = results
    levels = np.array(res["calibration"]["levels"])
    mix = res["optimisation"]["units"]["same_budget"]["mix"]
    mean_level = lambda counts: float((np.array(counts) * levels).sum() / sum(counts))  # noqa: E731
    assert mean_level(mix["price_low"]) > mean_level(mix["price_high"])
