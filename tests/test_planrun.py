"""The plan pipeline end to end on the synthetic fixture: every total must follow from the parts."""

from __future__ import annotations

import json
import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from magazyn import orderplan as op, planrun as pr, segments, yearmodel as ym, yearshape as ys

FAST = pr.PlanConfig(n_folds=5, model=ym.ModelConfig(max_iter=30, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5))
H = 52


@pytest.fixture(scope="module")
def plan(m5_zip, tmp_path_factory):
    out = tmp_path_factory.mktemp("plan")
    log: list[str] = []
    path = pr.run_plan(m5_zip, out, FAST, log=log.append)
    return {"dir": out, "results": json.loads(path.read_text(encoding="utf-8")), "log": log}


@pytest.fixture(scope="module")
def parts(m5_zip, plan):
    """The intermediate arrays of the same run (forecasts come from the cache the fixture above wrote)."""
    prep = pr.prepare(m5_zip, FAST)
    raw = pr.forecasts(prep, FAST, plan["dir"] / "cache", log=lambda *_: None)
    fc, guard = pr.guard(prep, raw, FAST)  # the bound of plausibility comes after the cache and before everything else
    return {"prep": prep, "raw": raw, "fc": fc, "guard": guard, "sh": pr.shape(prep, fc, FAST)}


def test_metrics_by_hand():
    a, f = np.array([10.0, 20.0, 30.0]), np.array([12.0, 18.0, 33.0])
    assert pr.mape(a, f) == pytest.approx((0.2 + 0.1 + 0.1) / 3)
    assert pr.wape(a, f) == pytest.approx(7 / 60)
    assert pr.r2(a, f) == pytest.approx(1 - (4 + 4 + 9) / 200)
    assert pr.r2(a, a) == 1.0 and pr.r2(a, np.full(3, 20.0)) == 0.0
    assert pr.r2(np.full(3, 5.0), f) is None and pr.mape(np.zeros(3), f) is None and pr.wape(np.zeros(3), f) is None
    assert pr.yearly(np.array([[0.004] * 52, [1.0] * 52])).tolist() == [0.21, 52.0]


def test_classes_by_hand():
    units = np.zeros((4, H))
    units[0] = 10  # sells every week, same quantity: smooth
    units[1, ::2] = 5  # every second week: intermittent
    units[2] = np.tile([1, 30], H // 2)  # every week, very different quantities: erratic
    price = np.ones((4, H))
    abc, pattern, revenue = pr.classes(units, price, pr.PlanConfig())
    assert revenue.tolist() == [520.0, 130.0, 806.0, 0.0]
    # largest first: 806, 520, 130. A product is A while the share of the larger ones is below 80%:
    # 806 has 0% before it (A), 520 has 55% (A), 130 has 91% (B, below 95%); nothing sold: C
    assert abc.tolist() == [0, 1, 0, 2]
    assert pattern.tolist() == [pr.PATTERN_CODE["smooth"], pr.PATTERN_CODE["intermittent"], pr.PATTERN_CODE["erratic"], pr.NO_PATTERN]


def test_fold_origins_end_at_the_last_year():
    assert pr.fold_origins(277, pr.PlanConfig()) == [134, 147, 160, 173, 186, 199, 212, 225]
    assert pr.fold_origins(230, FAST) == [126, 139, 152, 165, 178]


def test_early_origins_reach_back_to_the_first_week_the_model_forecasts_from():
    cfg = pr.PlanConfig()
    early = pr.early_origins(277, cfg)
    assert early == [30, 43, 56, 69, 82, 95, 108, 121]
    # same step as the folds, no gap to the first fold, nothing before the model's first origin, all with a full year after them
    assert early[-1] + cfg.fold_step == pr.fold_origins(277, cfg)[0]
    assert cfg.model.first_origin <= early[0] < cfg.model.first_origin + cfg.fold_step
    assert pr.early_origins(230, FAST) == [35, 48, 61, 74, 87, 100, 113]


def test_guard_bounds_a_runaway_forecast_and_nothing_else(parts):
    """No weekly forecast above `forecast_cap` x the product's highest week before the origin; the rest is untouched."""
    prep, raw = parts["prep"], parts["raw"]
    y, T = prep.fb.y, prep.fb.T
    cap = FAST.forecast_cap
    fc = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in raw.items()}
    k, o = len(fc["origins"]) - 1, int(fc["origins"][-1])
    i, j = (int(v) for v in np.flatnonzero(np.isfinite(fc["test"][k][:, 0]))[:2])
    record_i, record_j = y[i, :o].max(), y[j, :T].max()
    fc["test"][k][i, 5] = 1000 * record_i  # the kind of forecast the bound exists for
    fc["future"][j, :3] = [cap * record_j, cap * record_j + 1e-6, 50 * record_j]  # exactly at the bound, just above, far above
    out, info = pr.guard(prep, fc, FAST)
    assert out["test"][k][i, 5] == cap * record_i
    assert out["future"][j, :3].tolist() == [cap * record_j] * 3
    _, plain = pr.guard(prep, raw, FAST)
    assert info["test"]["weeks"] == plain["test"]["weeks"] + 1 and info["plan"]["weeks"] == plain["plan"]["weeks"] + 2
    assert info["test"]["by_origin"][k] == plain["test"]["by_origin"][k] + 1 and info["factor"] == cap
    assert info["test"]["of_weeks"] == int(np.isfinite(raw["test"]).sum()) and info["plan"]["of_weeks"] == int(np.isfinite(raw["future"]).sum())
    record = np.maximum.accumulate(y, axis=1)
    for key, origins in (("test", fc["origins"]), ("train", fc["origins"]), ("train_early", fc["early_origins"])):
        for n, origin in enumerate(origins):
            a, b, limit = fc[key][n], out[key][n], cap * record[:, int(origin) - 1][:, None]
            assert (np.isnan(a) == np.isnan(b)).all()  # nobody gains or loses a forecast
            seen = np.isfinite(a)
            assert (b[seen] <= np.broadcast_to(limit, a.shape)[seen]).all() and (b[seen] <= a[seen]).all()
            under = seen & (a <= limit)
            assert np.array_equal(a[under], b[under])  # a forecast inside the bound is not touched
    fitted = out["fitted"]
    for week in (FAST.model.first_origin, T - 1):
        seen = np.isfinite(fitted[:, week])
        assert (fitted[seen, week] <= cap * record[seen, week - 1]).all()
    assert fc["test"][k][i, 5] == 1000 * record_i  # the input is left as it was: the cache keeps the model's own output
    # the bound of a fold reads nothing at or after the fold's origin
    saved = y[:, o:].copy()
    try:
        y[:, o:] = saved * 100 + 7
        again, _ = pr.guard(prep, fc, FAST)
    finally:
        y[:, o:] = saved
    assert np.array_equal(again["test"][k], out["test"][k], equal_nan=True)


def test_every_variable_belongs_to_exactly_one_group(plan):
    names = plan["results"]["model"]["feature_names"]
    groups = pr._group_columns(names)
    assert sorted(j for cols in groups.values() for j in cols) == list(range(len(names)))
    assert all(len(groups[g]) > 0 for g in ym.BASE_GROUPS) and groups["macro"] == []  # macro exists only for a calibration that chooses it
    assert plan["results"]["model"]["feature_groups"] == {g: len(groups[g]) for g in ym.BASE_GROUPS}


def test_results_are_complete_and_finite(plan):
    res = plan["results"]

    def walk(node, path=""):
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, f"{path}/{k}")
        elif isinstance(node, list):
            for v in node[:2000]:
                walk(v, path)
        elif isinstance(node, float):
            assert math.isfinite(node), path

    walk({k: v for k, v in res.items() if k != "products"})
    for key in ("meta", "data", "totals", "segments", "calendar", "scopes", "products", "spread", "model", "money_check"):
        assert key in res
    assert any("Bound on weekly forecasts" in line for line in plan["log"])
    assert len(res["model"]["folds"]) == FAST.n_folds
    assert (plan["dir"] / "plan_products.csv").is_file() and (plan["dir"] / "plan_weeks.csv").is_file()
    assert any("fold 5/5" in line for line in plan["log"])


def test_statuses_partition_the_assortment(plan):
    res, P = plan["results"], plan["results"]["products"]
    status = np.array(P["status"])
    d = res["data"]
    assert len(status) == d["n_products"] == len(P["id"]) == len(set(P["id"]))
    assert (status == 0).sum() == d["n_comparable"] and (status == 1).sum() == d["n_new"] and (status == 2).sum() == d["n_not_planned"]
    assert d["n_plan"] == d["n_comparable"] + d["n_new"]
    plan_units = np.array(P["plan"], dtype=float)
    assert (plan_units[status == 2] == 0).all() and (plan_units >= 0).all()
    assert (plan_units == np.rint(plan_units)).all()  # whole units only


def _arrays(res):
    P = res["products"]
    return {k: np.array(P[k], dtype=float) for k in ("plan", "last_year", "forecast", "gained", "avoided", "price", "low", "high")} | {
        "status": np.array(P["status"]), "dept": np.array(P["dept"]), "abc": np.array(P["abc"]), "pattern": np.array(P["pattern"])}


def _check_totals(tot, sel, a, margin):
    cmp_ = sel & (a["status"] == 0)
    d = np.sign(a["plan"] - a["last_year"])
    less, more, same = cmp_ & (d < 0), cmp_ & (d > 0), cmp_ & (d == 0)
    assert tot["less"]["n"] == less.sum() and tot["more"]["n"] == more.sum() and tot["same"]["n"] == same.sum()
    assert tot["new"]["n"] == (sel & (a["status"] == 1)).sum() and tot["n"] == (sel & (a["status"] != 2)).sum()
    assert tot["less"]["units"] == (a["plan"] - a["last_year"])[less].sum()
    assert tot["more"]["units"] == (a["plan"] - a["last_year"])[more].sum()
    # totals are built from the published arrays, so the app's sums and these agree to float precision
    assert tot["less"]["saving"] == pytest.approx((a["avoided"][less] * a["price"][less] * (1 - margin)).sum(), rel=1e-12, abs=1e-9)
    assert tot["more"]["profit"] == pytest.approx((a["gained"][more] * a["price"][more] * margin).sum(), rel=1e-12, abs=1e-9)
    assert tot["less"]["profit"] == pytest.approx((a["gained"][less] * a["price"][less] * margin).sum(), rel=1e-12, abs=1e-9)
    assert tot["more"]["saving"] == pytest.approx((a["avoided"][more] * a["price"][more] * (1 - margin)).sum(), rel=1e-12, abs=1e-9)
    assert tot["plan_units"] == a["plan"][sel & (a["status"] != 2)].sum()
    assert tot["last_year_units"] == a["last_year"][cmp_].sum()
    assert tot["less"]["saving"] >= 0 and tot["more"]["profit"] >= 0
    assert tot["less"]["profit"] <= 1e-9 and tot["more"]["saving"] <= 1e-9


def test_totals_follow_from_the_products(plan):
    res = plan["results"]
    a, margin = _arrays(res), res["meta"]["config"]["margin"]
    everything = np.ones(len(a["plan"]), dtype=bool)
    _check_totals(res["totals"], everything, a, margin)
    for j, name in enumerate(res["data"]["dept_names"]):
        _check_totals(res["scopes"][name]["totals"], a["dept"] == j, a, margin)
    _check_totals(res["scopes"]["store"]["totals"], everything, a, margin)
    # unchanged products carry no effect; conservation of units holds product by product
    cmp_ = a["status"] == 0
    d = np.sign(a["plan"] - a["last_year"])
    assert np.allclose(a["gained"][cmp_ & (d == 0)], 0) and np.allclose(a["avoided"][cmp_ & (d == 0)], 0)
    assert np.allclose(a["avoided"][cmp_], (a["last_year"] - a["plan"])[cmp_] + a["gained"][cmp_], atol=0.00011)
    assert (a["gained"][~cmp_] == 0).all() and (a["avoided"][~cmp_] == 0).all()


def test_plan_rule_and_weekly_forecasts_agree(plan, parts):
    res, a = plan["results"], _arrays(plan["results"])
    weekly = np.array(res["products"]["weekly"], dtype=float) / 100
    planned, cmp_ = a["status"] != 2, a["status"] == 0
    assert np.allclose(weekly.sum(axis=1)[planned], a["forecast"][planned], atol=H * 0.005 + 0.006)  # 52 values rounded to 0.01
    assert (weekly[~planned] == 0).all()
    # the published forecast is the one the plan was made from, so the rule can be replayed exactly
    assert (op.plan_quantity(a["forecast"], a["last_year"], res["meta"]["config"]["tolerance"])[cmp_] == a["plan"][cmp_]).all()
    new = a["status"] == 1
    assert (np.rint(a["forecast"][new]) == a["plan"][new]).all()
    assert (a["low"][planned] <= a["high"][planned]).all()
    # last year's sales are the last 52 weeks of the panel
    assert (a["last_year"] == parts["prep"].fb.y[:, -H:].sum(axis=1)).all()
    table = pd.read_csv(plan["dir"] / "plan_products.csv")
    assert len(table) == len(a["plan"]) and table["plan_units"].sum() == a["plan"].sum()
    assert set(table["abc"]) <= set(segments.ABC) and set(table["demand_pattern"]) <= {*segments.PATTERNS, "none"}
    weeks = pd.read_csv(plan["dir"] / "plan_weeks.csv")
    assert len(weeks) == planned.sum() and weeks.shape[1] == 2 + H
    assert weeks.columns[2] == res["data"]["plan_start"]
    assert np.allclose(weeks.iloc[:, 2:].to_numpy(), weekly[planned])


def test_history_of_the_products(plan, parts):
    res = plan["results"]
    y = parts["prep"].fb.y
    step, T = res["data"]["history_step"], res["data"]["n_weeks"]
    hist = np.array(res["products"]["history"], dtype=float)
    periods = T // step
    assert hist.shape == (y.shape[0], periods)
    assert (hist == y[:, T - periods * step :].reshape(y.shape[0], periods, step).sum(axis=2)).all()
    assert hist[:, -13:].sum() == y[:, -H:].sum()  # the last 13 points are last year


def test_scopes_add_up(plan, parts):
    res = plan["results"]
    y = parts["prep"].fb.y
    store, depts = res["scopes"]["store"], [res["scopes"][k] for k in res["data"]["dept_names"]]
    n_weeks = res["data"]["n_weeks"]
    for key in ("plan", "last_year", "history", "model", "copy", "season"):
        total = np.sum([np.array(d[key], dtype=float) for d in depts], axis=0)
        assert np.allclose(total, np.array(store[key], dtype=float), atol=len(depts) * 0.051), key
    assert len(store["history"]) == n_weeks and len(store["plan"]) == H
    assert (np.array(store["history"]) == y.sum(axis=0)).all()
    assert store["n_plan"] == res["data"]["n_plan"] == sum(d["n_plan"] for d in depts)
    weekly_store = (np.array(res["products"]["weekly"], dtype=float) / 100).sum(axis=0)
    assert np.allclose(weekly_store, store["plan"], atol=0.005 * len(res["products"]["id"]) + 0.051)
    for scope in [store, *depts]:
        acc = scope["accuracy"]
        assert len(acc["folds"]) == FAST.n_folds
        assert acc["test"]["mape"] == pytest.approx(np.mean([f["mape"] for f in acc["folds"]]))
        assert acc["test"]["year_error"] == pytest.approx(np.mean([abs(f["bias"]) for f in acc["folds"]]))
        assert acc["train"]["mape"] > 0 and acc["train"]["r2"] <= 1
        plan_line, low, high = (np.array(scope[k], dtype=float) for k in ("plan", "low", "high"))
        assert (low <= high).all() and len(acc["band"]) == 4
        for q in range(4):  # the band is the plan times the 10% and 90% quantile of actual / forecast of that quarter
            w = slice(13 * q, 13 * q + 13)
            # the published plan and the published band are both rounded to 0.1, hence the tolerance
            for edge, ratio in ((low, acc["band"][q][0]), (high, acc["band"][q][1])):
                assert np.allclose(edge[w], plan_line[w] * ratio, atol=0.05 * ratio + 0.051)
        # every line of the weekly shape keeps the model's yearly total
        model, copy, season = (np.array(scope[k], dtype=float) for k in ("model", "copy", "season"))
        for line in (plan_line, copy, season):
            assert line.sum() == pytest.approx(model.sum(), rel=1e-3)
        assert len(scope["change"]) == H and all(0.3 < c < 3 for c in scope["change"])
    # the plan line of a department is the mean of the forecasts it has: the model's curve, last year's weeks on
    # the new calendar, the season line. A forecast it does not have is published as the model's curve, so one
    # formula covers one, two and three forecasts.
    members = res["model"]["shape"]["members_used"]
    assert res["model"]["shape"]["members"] == ["model", "copy", "season"] and len(members) == len(depts)
    expected_store = np.zeros(H)
    for k, d in zip(members, depts):
        model, copy, season, plan_line = (np.array(d[key], dtype=float) for key in ("model", "copy", "season", "plan"))
        assert (k == 0) == (d["n_plan"] == 0) and 0 <= k <= 3
        if k:
            expected = (model + copy + season - (3 - k) * model) / k
            assert np.allclose(plan_line, expected, atol=0.11)
            expected_store += expected
    assert 3 in members  # the fixture has departments with all three forecasts
    assert np.allclose(store["plan"], expected_store, atol=len(depts) * 0.11)


def test_backtest_windows_tile_the_end_of_the_history(plan, parts):
    res = plan["results"]
    T = res["data"]["n_weeks"]
    y, sh = parts["prep"].fb.y, parts["sh"]
    back = res["scopes"]["store"]["backtest"]
    assert [b["origin"] for b in back] == [T - 2 * H, T - H]
    for b in back:
        k = sh["origins"].index(b["origin"])
        ok = np.isfinite(sh["test"][k][:, 0])
        assert (np.array(b["actual"]) == y[ok, b["origin"] : b["origin"] + H].sum(axis=0)).all()  # the same products
        assert np.allclose(b["forecast"], sh["test"][k][ok].sum(axis=0), atol=0.051)
        assert 0.5 < b["covered"] <= 1.0


def test_shape_is_applied_the_same_way_everywhere(parts):
    fc, sh, fb = parts["fc"], parts["sh"], parts["prep"].fb
    for k, o in enumerate(sh["origins"]):
        ok = np.isfinite(fc["test"][k][:, 0])
        assert (np.isfinite(sh["test"][k][:, 0]) == ok).all() and (np.isfinite(sh["train"][k][:, 0]) == ok).all()
        for j in range(len(parts["prep"].dept_names)):
            m = ok & (fb.dept == j)
            if m.any():  # the year of a department keeps the model's total
                assert sh["test"][k][m].sum() == pytest.approx(fc["test"][k][m].sum(), rel=1e-9)
                assert sh["train"][k][m].sum() == pytest.approx(fc["train"][k][m].sum(), rel=1e-9)
    for k, o in enumerate(sh["early_origins"]):  # the years the final model has seen and no fold tests
        ok = np.isfinite(fc["train_early"][k][:, 0])
        assert (ok == fb.eligible(o)).all() and (np.isfinite(sh["train_early"][k][:, 0]) == ok).all()
        for j in range(len(parts["prep"].dept_names)):
            m = ok & (fb.dept == j)
            if m.any():
                assert sh["train_early"][k][m].sum() == pytest.approx(fc["train_early"][k][m].sum(), rel=1e-9)
        if o < H:  # less than a year behind the origin: nothing to copy, the model's curve stays as it is
            assert np.allclose(sh["train_early"][k][ok], fc["train_early"][k][ok], rtol=1e-12)
    assert sh["early_origins"] and sh["early_origins"][0] < H
    in_plan = np.isfinite(fc["future"][:, 0])
    assert sh["future"][in_plan].sum() == pytest.approx(fc["future"][in_plan].sum(), rel=1e-9)
    assert (sh["future"][in_plan] > 0).all() and np.isnan(sh["future"][~in_plan]).all()


def test_shape_of_a_fold_does_not_read_its_test_year(m5_zip, parts):
    """Sales at and after a fold's origin must not move that fold's shaped forecasts."""
    prep, fc = parts["prep"], parts["fc"]
    k = 2
    o = int(fc["origins"][k])
    first = pr.shape(prep, fc, FAST)
    before, lines = first["test"][k], first["fold_lines"][k]
    y = prep.fb.y
    saved = y[:, o:].copy()
    try:
        y[:, o:] = saved[:, ::-1] * 3 + 1
        second = pr.shape(prep, fc, FAST)
        after, lines_after = second["test"][k], second["fold_lines"][k]
    finally:
        y[:, o:] = saved
    assert np.array_equal(before, after, equal_nan=True)
    for name in ("model", "copy", "copy_plain", "season", "pair", "plan"):  # every line a forecast is made of
        assert np.array_equal(lines[name], lines_after[name]), name
    # the line of hindsight is the one thing that reads the tested year, which is why no forecast uses it
    assert not np.array_equal(lines["hindsight"], lines_after["hindsight"])


def test_segments_partition_the_plan(plan):
    res, a = plan["results"], _arrays(plan["results"])
    cells = res["segments"]["cells"]
    margin = res["meta"]["config"]["margin"]
    assert sum(c["n"] for c in cells) == res["data"]["n_plan"]
    assert sum(c["revenue_share"] for c in cells) == pytest.approx(1.0, abs=1e-9)
    for c in cells:
        _check_totals(c, (a["abc"] == c["abc"]) & (a["pattern"] == c["pattern"]), a, margin)
    for key in ("saving", "profit", "units"):
        assert sum(c["less"][key] for c in cells) == pytest.approx(res["totals"]["less"][key], rel=1e-9, abs=1e-6)
        assert sum(c["more"][key] for c in cells) == pytest.approx(res["totals"]["more"][key], rel=1e-9, abs=1e-6)
    assert len({c["pattern"] for c in cells}) >= 3  # the fixture holds regular, intermittent and lumpy sellers
    tested = [c["test"] for c in cells if c["test"]]
    assert tested and all(t["n"] >= t["n_comparable"] > 0 for t in tested)
    assert (a["pattern"][a["status"] != 2] < pr.NO_PATTERN).all()  # a planned product sold something last year


def test_product_accuracy_block(plan):
    year = plan["results"]["model"]["products"]["year"]
    assert len(year["folds"]) == FAST.n_folds
    assert year["test"]["n"] == sum(f["n"] for f in year["folds"])
    assert year["test"]["r2_range"] == [min(f["r2"] for f in year["folds"]), max(f["r2"] for f in year["folds"])]
    assert year["train"]["r2"] > year["test"]["r2"] > 0.5  # the final model has seen the test years
    assert 0 < year["comparable"]["n"] <= year["test"]["n"]


def _monthly(values, start, weeks=H):
    """Weekly values of products laid out over the calendar months of a year that starts on `start`: a week counts by its days."""
    days = np.array(op.month_table(start, weeks)[1], dtype=float)  # (months, weeks)
    return values @ (days.T / 7)


def test_accuracy_by_month_and_against_last_year(plan, parts):
    """The monthly accuracy is the weekly test forecast laid out over calendar months, exactly as the purchase list lays out the plan."""
    res, sh, fb = plan["results"], parts["sh"], parts["prep"].fb
    y, starts = fb.y, parts["prep"].drivers.weeks["week_start"].tolist()
    month, year = res["model"]["products"]["month"], res["model"]["products"]["year"]
    A, F, G, B, full, store_err = [], [], [], [], [], []
    Ay, Fy, By, fully = [], [], [], []
    for k, o in enumerate(sh["origins"]):
        ok = np.isfinite(sh["test"][k][:, 0])
        start = pd.Timestamp(starts[o]).date()
        a, f, g = (_monthly(v, start) for v in (y[ok, o : o + H], sh["test"][k][ok], sh["train"][k][ok]))
        b = _monthly(y[ok, o - H : o], start)
        assert a.shape[1] in (12, 13) and np.allclose(a.sum(axis=1), y[ok, o : o + H].sum(axis=1))  # months add up to the year
        had = fb.first[ok] <= o - H
        A.append(a.ravel()); F.append(f.ravel()); G.append(g.ravel()); B.append(b.ravel()); full.append(np.repeat(had, a.shape[1]))
        store_err.append(pr.mape(a.sum(axis=0), f.sum(axis=0)))
        Ay.append(y[ok, o : o + H].sum(axis=1)); Fy.append(pr.yearly(sh["test"][k][ok])); By.append(y[ok, o - H : o].sum(axis=1)); fully.append(had)
    A, F, G, B, full = (np.concatenate(v) for v in (A, F, G, B, full))
    assert month["test"]["n"] == len(A) and month["comparable"]["n"] == int(full.sum())
    assert month["test"]["r2"] == pytest.approx(pr.r2(A, F)) and month["test"]["wape"] == pytest.approx(pr.wape(A, F))
    assert month["train"]["r2"] == pytest.approx(pr.r2(A, G)) and month["train"]["wape"] == pytest.approx(pr.wape(A, G))
    assert month["comparable"]["model_r2"] == pytest.approx(pr.r2(A[full], F[full]))
    assert month["comparable"]["last_year_r2"] == pytest.approx(pr.r2(A[full], B[full]))
    assert month["comparable"]["last_year_wape"] == pytest.approx(pr.wape(A[full], B[full]))
    assert month["store"]["mape"] == pytest.approx(np.mean(store_err))
    assert month["store"]["mape_range"] == pytest.approx([min(store_err), max(store_err)])
    assert "r2" not in month["store"]  # the R2 of monthly store totals is carried by the length of the months: not reported

    def against(actual, forecast, reference):  # the share of the reference's squared error the forecast removes
        return 1 - ((actual - forecast) ** 2).sum() / ((actual - reference) ** 2).sum()

    assert month["comparable"]["r2_against_last_year"] == pytest.approx(against(A[full], F[full], B[full]))
    Ay, Fy, By, fully = (np.concatenate(v) for v in (Ay, Fy, By, fully))
    assert year["comparable"]["r2_against_last_year"] == pytest.approx(against(Ay[fully], Fy[fully], By[fully]))
    assert pr._against(np.array([1.0, 2.0]), np.array([1.0, 2.0]), np.array([2.0, 3.0])) == 1.0  # a perfect forecast
    assert pr._against(np.array([1.0, 2.0]), np.array([2.0, 3.0]), np.array([2.0, 3.0])) == 0.0  # no better than the reference
    assert pr._against(np.array([1.0, 2.0]), np.array([3.0, 4.0]), np.array([2.0, 3.0])) == -3.0  # twice the error: four times the squares
    assert pr._against(np.array([1.0, 2.0]), np.array([3.0, 4.0]), np.array([1.0, 2.0])) is None  # a reference without error
    # training on the whole past: the early origins and the fold origins of the final model together
    A_all, G_all = [A], [G]
    for k, o in enumerate(sh["early_origins"]):
        ok = np.isfinite(sh["train_early"][k][:, 0])
        start = pd.Timestamp(starts[o]).date()
        A_all.append(_monthly(y[ok, o : o + H], start).ravel()); G_all.append(_monthly(sh["train_early"][k][ok], start).ravel())
    A_all, G_all = np.concatenate(A_all), np.concatenate(G_all)
    assert month["train_all"]["n"] == len(A_all) and month["train_all"]["r2"] == pytest.approx(pr.r2(A_all, G_all))
    assert month["train_all"]["wape"] == pytest.approx(pr.wape(A_all, G_all))


def test_lines_of_the_weekly_shape_are_compared_on_the_tests(plan, parts):
    """Every forecast of the shape, their mean, the earlier mean of two and the limit of hindsight, on the store's tested weeks."""
    res, sh, fb = plan["results"], parts["sh"], parts["prep"].fb
    y, T = fb.y, fb.T
    shape = res["model"]["shape"]
    c = shape["comparison"]
    names = ("model", "copy_plain", "copy", "season", "pair", "plan", "hindsight")
    for name in names:
        assert len(c[name]["r2_folds"]) == len(c[name]["mape_folds"]) == FAST.n_folds
        assert c[name]["mape"] == pytest.approx(np.mean(c[name]["mape_folds"])) and c[name]["r2"] == pytest.approx(np.mean(c[name]["r2_folds"]))
    store = res["scopes"]["store"]["accuracy"]
    assert c["plan"]["r2_folds"] == pytest.approx([f["r2"] for f in store["folds"]])  # the plan line is what the tests forecast
    assert c["plan"]["mape_folds"] == pytest.approx([f["mape"] for f in store["folds"]])
    with_season = 0
    for k, o in enumerate(sh["origins"]):
        lines = sh["fold_lines"][k]
        ok = np.isfinite(sh["test"][k][:, 0])
        actual = y[ok, o : o + H].sum(axis=0)
        assert np.allclose(lines["pair"], (lines["model"] + lines["copy"]) / 2)
        assert np.allclose(lines["plan"].sum(axis=0), sh["test"][k][ok].sum(axis=0))
        for name in names:  # every line keeps the model's yearly total: only the spread over the weeks differs
            assert np.allclose(lines[name].sum(axis=1), lines["model"].sum(axis=1), rtol=1e-9), name
            assert c[name]["r2_folds"][k] == pytest.approx(pr.r2(actual, lines[name].sum(axis=0)))
            assert c[name]["mape_folds"][k] == pytest.approx(pr.mape(actual, lines[name].sum(axis=0)))
        assert not np.allclose(lines["hindsight"], lines["season"])  # hindsight knows more than the origin did
        with_season += int((lines["members"] == 3).any())
        # an origin with too short a history has no season line yet: the plan line is the mean of two there
        short = lines["members"] == 2
        if short.any() and o < ys.MIN_WEEKS + 2 * ys.HALF:
            assert np.allclose(lines["season"][short], lines["model"][short]) and np.allclose(lines["plan"][short], lines["pair"][short])
    assert 0 < with_season <= FAST.n_folds
    # how the make-up of the line was chosen: the older half of the tests; the later half and the last test show its worth
    ch, half = c["choice"], FAST.n_folds // 2
    assert ch["folds"] == half and ch["origins"] == sh["origins"][:half]
    for key, name in (("before", "pair"), ("after", "plan"), ("hindsight", "hindsight")):
        r = c[name]["r2_folds"]
        assert ch[key]["chosen"] == pytest.approx(np.mean(r[:half])) and ch[key]["confirmed"] == pytest.approx(np.mean(r[half:]))
        assert ch[key]["last"] == r[-1]
    # what season and calendar leave unexplained in the store's weeks, fitted to all of them
    assert shape["residual"] == ys.residual_memory(y.sum(axis=0), T, sh["design"], FAST.ridge)
    assert set(shape["residual"]["autocorrelation"]) == {"1", "4", "13", "52"} and 0 < shape["residual"]["r2"] < 1


def test_training_is_reported_on_the_whole_past(plan, parts):
    """`train_all`: the final model's yearly plans from every origin of the past, early and fold origins together."""
    res, sh, y = plan["results"], parts["sh"], parts["prep"].fb.y
    year = res["model"]["products"]["year"]
    early, folds = year["early"], year["folds"]
    assert [e["origin"] for e in early] == pr.early_origins(res["data"]["n_weeks"], FAST) == [e["origin"] for e in res["model"]["early"]]
    assert year["train_all"]["origins"] == len(early) + len(folds)
    assert year["train_all"]["n"] == sum(e["n"] for e in early) + sum(f["n"] for f in folds)
    A, G = [], []
    for name, origins in (("train_early", sh["early_origins"]), ("train", sh["origins"])):
        for k, o in enumerate(origins):
            ok = np.isfinite(sh[name][k][:, 0])
            A.append(y[ok, o : o + H].sum(axis=1)); G.append(pr.yearly(sh[name][k][ok]))
    A, G = np.concatenate(A), np.concatenate(G)
    assert year["train_all"]["r2"] == pytest.approx(pr.r2(A, G)) and year["train_all"]["wape"] == pytest.approx(pr.wape(A, G))
    # on the same years the model that has seen them does better; over the whole past that need not hold,
    # because the early years, with little history behind them, are harder than the tested ones
    assert year["train"]["r2"] > year["test"]["r2"] and 0.5 < year["train_all"]["r2"] <= 1
    for scope in res["scopes"].values():
        acc = scope["accuracy"]
        rows = acc["early"] + acc["folds"]
        assert acc["train_all"]["origins"] == len(rows)
        assert acc["train_all"]["mape"] == pytest.approx(np.mean([r["train_mape"] for r in rows if r["train_mape"] is not None]))
        assert acc["train_all"]["year_error"] == pytest.approx(np.mean([r["train_year_error"] for r in rows if r["train_year_error"] is not None]))
    first = res["model"]["early"][0]
    assert first["plan_start"] < res["model"]["folds"][0]["plan_start"] and first["n"] == early[0]["n"]


def test_fit_of_the_final_model_covers_the_whole_past(plan, parts):
    """One-week-ahead fitted values from the model's first origin to the end of the data, like with like."""
    res, fc, fb = plan["results"], parts["fc"], parts["prep"].fb
    y, T, start = fb.y, fb.T, FAST.model.first_origin
    fitted = fc["fitted"]
    seen = np.isfinite(fitted)
    assert not seen[:, :start].any() and seen[:, start:].any(axis=0).all()  # every week from the first origin on has fitted values
    for o in (start, start + 37, T - 1):  # exactly the products the model forecasts from that origin
        assert (seen[:, o] == fb.eligible(o)).all()
    names = res["data"]["dept_names"]
    total = np.zeros(T - start)
    for key, scope in res["scopes"].items():
        fit = scope["fit"]
        mask = np.ones(fb.n, dtype=bool) if key == "store" else fb.dept == names.index(key)
        ok = seen & mask[:, None]
        model, actual = np.where(ok, fitted, 0).sum(axis=0)[start:], np.where(ok, y, 0).sum(axis=0)[start:]
        assert fit["start"] == start and fit["weeks"] == T - start == len(fit["model"]) == len(fit["actual"])
        assert np.allclose(fit["model"], model, atol=0.051) and (np.array(fit["actual"]) == actual).all()
        assert fit["r2"] == pytest.approx(pr.r2(actual, model)) and fit["mape"] == pytest.approx(pr.mape(actual, model))
        assert fit["bias"] == pytest.approx(model.sum() / actual.sum() - 1)
        assert fit["covered"] == pytest.approx(actual.sum() / y[mask][:, start:].sum()) and 0.5 < fit["covered"] <= 1
        assert (np.array(fit["actual"]) <= np.array(scope["history"][start:])).all()  # never more than the group sold
        if key != "store":
            total += np.array(fit["model"])
    assert np.allclose(total, res["scopes"]["store"]["fit"]["model"], atol=0.051 * len(names))
    week = res["model"]["products"]["week"]["fit"]
    assert week["n"] == int(seen.sum()) and week["r2"] == pytest.approx(pr.r2(y[seen], fitted[seen]))
    assert res["scopes"]["store"]["fit"]["r2"] > 0.5


def test_training_facts_count_the_rows_of_the_final_model(plan, parts):
    res, fc, fb = plan["results"], parts["fc"], parts["prep"].fb
    t, cfg = res["model"]["training"], FAST.model
    assert t["weeks"] == fb.T and t["first_origin"] == cfg.first_origin and t["start_weeks"] == fb.T - cfg.first_origin
    assert t["rows"] == res["model"]["rows_final"] == int(fc["rows_final"])
    _, target, _ = ym.training_set(fb, fb.T, cfg)
    assert len(target) == t["rows"]  # the rows the final model was really fitted on
    assert t["rows_near"] == int(np.isfinite(fc["fitted"]).sum())  # every one-week-ahead row: these are the fitted values
    assert t["rows_near"] + t["rows_far"] == t["rows"] <= t["rows_possible"]
    assert t["rows_possible"] - t["rows_near"] == t["rows_far_possible"]
    by_hand = sum(int(fb.eligible(o).sum()) * min(H, fb.T - o) for o in range(cfg.first_origin, fb.T))
    assert t["rows_possible"] == by_hand
    # the rows further ahead: a random share of every `origin_step`-th start week
    candidates = sum(int(fb.eligible(o).sum()) * (min(H, fb.T - o) - cfg.dense_horizons)
                     for o in range(cfg.first_origin, fb.T) if (fb.T - o) % cfg.origin_step == 0)
    assert t["rows_far"] / candidates == pytest.approx(cfg.long_share, abs=0.01)
    assert (t["origin_step"], t["long_share"], t["dense_horizons"]) == (cfg.origin_step, cfg.long_share, cfg.dense_horizons)


def test_guard_is_reported_with_the_results(plan, parts):
    res, info = plan["results"], parts["guard"]
    assert res["model"]["guard"] == info and info["factor"] == FAST.forecast_cap == res["meta"]["config"]["forecast_cap"]
    for key in ("test", "train", "train_early", "plan", "fitted"):
        assert 0 <= info[key]["products"] <= info[key]["weeks"] <= info[key]["of_weeks"]
    assert info["test"]["of_weeks"] == res["model"]["products"]["week"]["test"]["n"]
    assert sum(info["test"]["by_origin"]) == info["test"]["weeks"] and len(info["test"]["by_origin"]) == FAST.n_folds


def test_model_is_described_as_it_is_built(plan):
    res = plan["results"]
    spec, cfg = res["model"]["spec"], FAST.model
    assert spec["estimator"] == "HistGradientBoostingRegressor" and spec["library"] == "scikit-learn"
    assert spec["loss"] == "poisson" and spec["link"] == "log" and spec["early_stopping"] is False
    assert (spec["trees"], spec["learning_rate"], spec["max_leaf_nodes"], spec["min_samples_leaf"], spec["l2_regularization"]) == (
        cfg.max_iter, cfg.learning_rate, cfg.max_leaf_nodes, cfg.min_samples_leaf, cfg.l2_regularization)
    assert spec["max_bins"] == 255 and spec["categorical"] == ["dept", "cat"] and spec["seed"] == cfg.seed
    import sklearn

    assert spec["version"] == sklearn.__version__ == res["meta"]["software"]["scikit_learn"]
    assert set(res["meta"]["software"]) == {"python", "numpy", "pandas", "scikit_learn"}


def test_first_week_of_every_product(plan, parts):
    y = parts["prep"].fb.y
    first = np.array(plan["results"]["products"]["first_week"])
    sold = (y > 0).any(axis=1)
    assert (first[~sold] == y.shape[1]).all()
    assert all(y[i, first[i]] > 0 and not y[i, : first[i]].any() for i in np.flatnonzero(sold))


def test_months_follow_from_the_published_weeks(plan, parts):
    """The plan by month can be rebuilt from the published values with plain whole-number arithmetic."""
    R = plan["results"]
    P, months, days = R["products"], R["data"]["months"], R["calendar"]["month_days"]
    assert len(months) == len(days) and all(len(row) == H for row in days)
    assert all(sum(days[m][w] for m in range(len(months))) == 7 for w in range(H))
    assert months[0]["start"] == R["data"]["plan_start"] and months[-1]["end"] == R["data"]["plan_end"]
    assert [sum(row) for row in days] == [m["days"] for m in months]
    T = R["data"]["n_weeks"]
    last = parts["prep"].fb.y[:, T - H :]  # the weeks of last year, in units

    def by_hand(total, weekly):
        share = [sum(d * w for d, w in zip(row, weekly)) for row in days]
        whole = 7 * sum(weekly)
        if whole == 0:
            share, whole = [sum(row) for row in days], sum(map(sum, days))
        base = [total * v // whole for v in share]
        rest = [total * v - b * whole for v, b in zip(share, base)]
        for m in sorted(range(len(days)), key=lambda m: (-rest[m], m))[: total - sum(base)]:
            base[m] += 1
        return base

    for i in range(len(P["id"])):
        assert sum(P["plan_months"][i]) == P["plan"][i] and sum(P["last_months"][i]) == P["last_year"][i]
        assert P["plan_months"][i] == by_hand(P["plan"][i], P["weekly"][i])
        assert P["last_months"][i] == by_hand(P["last_year"][i], [int(v) for v in last[i]])
    assert (np.array(P["status"]) == 2).sum() == 0 or all(
        sum(P["plan_months"][i]) == 0 for i in range(len(P["id"])) if P["status"][i] == 2)
    table = pd.read_csv(plan["dir"] / "plan_months.csv")
    keep = [i for i in range(len(P["id"])) if P["status"][i] != 2]
    assert table["item_id"].tolist() == [P["id"][i] for i in keep]
    for m, month in enumerate(months):
        assert table[f"{month['key']}_plan"].tolist() == [P["plan_months"][i][m] for i in keep]
        assert table[f"{month['key']}_year_before"].tolist() == [P["last_months"][i][m] for i in keep]
    words = {0: {-1: "less", 0: "same", 1: "more"}, 1: "new"}
    for row, i in zip(table["recommendation"], keep):
        want = words[1] if P["status"][i] == 1 else words[0][int(np.sign(P["plan"][i] - P["last_year"][i]))]
        assert row == want


def test_calendar_of_the_results(plan):
    res = plan["results"]
    cal = res["calendar"]
    n_weeks = res["data"]["n_weeks"]
    assert len(cal["weeks"]) == n_weeks + H
    assert cal["validation"]["same_week"] == cal["validation"]["events_in_file"]
    assert all(0 <= w["snap"] <= 7 for w in cal["weeks"])
    assert sum(len(w["events"]) for w in cal["weeks"][n_weeks:]) == len(cal["moves"]) > 20
    for mv in cal["moves"]:
        assert [mv["date"], mv["name"]] in cal["weeks"][n_weeks + mv["week"]]["events"]
        if mv["previous_date"] is not None:
            assert [mv["previous_date"], mv["name"]] in cal["weeks"][n_weeks - H + mv["previous_week"]]["events"]
            assert mv["shift"] == mv["week"] - mv["previous_week"] and abs(mv["shift"]) <= 5
    assert any(mv["shift"] not in (0, None) for mv in cal["moves"])  # some holidays move to another week
    effects = res["scopes"]["store"]["effects"]
    assert effects is not None and -0.5 < effects["snap_day"] < 0.5


def test_money_check_is_consistent(plan):
    mc = plan["results"]["money_check"]
    assert len(mc["folds"]) == FAST.n_folds
    for fold in mc["folds"]:
        assert fold["less"]["saving"] >= 0 and fold["more"]["profit"] >= 0
        assert fold["less"]["units"] <= 0 <= fold["more"]["units"]
    checked = [f for f in mc["folds"] if "expected" in f]
    assert len(checked) == mc["summary"]["folds_checked"] == 1  # only the last fold has a complete earlier fold
    for key, grp, fld in (("less_saving", "less", "saving"), ("more_profit", "more", "profit"),
                          ("less_profit", "less", "profit"), ("more_saving", "more", "saving")):
        assert mc["summary"][f"{key}_realised"] == pytest.approx(sum(f[grp][fld] for f in checked))
        assert mc["summary"][f"{key}_expected"] == pytest.approx(sum(f["expected"][key] for f in checked))
    assert 0 <= mc["summary"]["excess_last_share"] and 0 <= mc["summary"]["missed_last_share"]


def test_second_run_reads_the_cache_and_reproduces_the_plan(plan, m5_zip):
    log: list[str] = []
    path = pr.run_plan(m5_zip, plan["dir"], FAST, log=log.append)
    assert any("forecasts read from" in line for line in log)
    again = json.loads(path.read_text(encoding="utf-8"))
    for key in ("totals", "segments", "products", "scopes", "money_check", "spread", "calendar", "model"):
        assert again[key] == plan["results"][key], key


def test_cache_of_an_earlier_version_is_completed_not_recomputed(plan, m5_zip, tmp_path):
    """A cache without the plans of the early years: the final model is fitted once more and reproduces what is there."""
    prep = pr.prepare(m5_zip, FAST)
    source = next((plan["dir"] / "cache").glob("plan_*.npz"))
    with np.load(source) as z:
        full = {k: z[k] for k in z.files}
    old = {k: v for k, v in full.items() if k not in ("early_origins", "train_early")}
    np.savez_compressed(tmp_path / source.name, **old)
    log: list[str] = []
    fc = pr.forecasts(prep, FAST, tmp_path, log=log.append)
    assert any("plans of the early years added" in line for line in log) and not any("fold 1/" in line for line in log)
    assert set(fc) == set(full)
    for key in full:
        assert np.array_equal(fc[key], full[key], equal_nan=key in ("test", "train", "future", "fitted", "train_early")), key
    with np.load(tmp_path / source.name) as z:  # the completed cache is written back
        assert "train_early" in z.files
    # a cache that cannot be reproduced is not trusted: everything is computed again
    broken = dict(old)
    broken["future"] = old["future"] * 1.5
    np.savez_compressed(tmp_path / source.name, **broken)
    log.clear()
    fc = pr.forecasts(prep, FAST, tmp_path, log=log.append)
    assert any("computing the forecasts again" in line for line in log) and any("fold 1/" in line for line in log)
    assert np.array_equal(fc["future"], full["future"], equal_nan=True)


def test_cache_key_depends_on_the_model_settings_only(m5_zip):
    prep = pr.prepare(m5_zip, FAST)
    other = replace(FAST, model=replace(FAST.model, max_iter=31))
    assert pr._cache_key(prep, FAST) != pr._cache_key(prep, other)
    assert pr._cache_key(prep, FAST) == pr._cache_key(pr.prepare(m5_zip, FAST), FAST)
    # the weekly shape and the plan rule are applied after the cache: changing them must not retrain the model
    assert pr._cache_key(prep, FAST) == pr._cache_key(prep, replace(FAST, ridge=1.0, tolerance=0.1, margin=0.3, forecast_cap=1.5))
    assert pr._cache_key(prep, FAST) == pr._cache_key(prep, replace(FAST, members=("model", "season")))
    # another algorithm or another set of variables is another model
    keys = {pr._cache_key(prep, replace(FAST, model=replace(FAST.model, **change)))
            for change in ({}, {"learner": "boosting_squared"}, {"learner": "glm_poisson"}, {"groups": ("level", "season")})}
    assert len(keys) == 4


# ----------------------------------------------------------------------------- calibrations
def test_settings_are_written_as_one_line_and_read_back():
    assert pr.settings_code(pr.PlanConfig()) == "learner=boosting_poisson;groups=level,assortment,season,climate,events,calendar;line=model,copy,season"
    cfg = pr.parse_settings(" line=season,model ; learner=glm_poisson;groups=events,level", FAST)
    assert (cfg.model.learner, cfg.model.groups, cfg.members) == ("glm_poisson", ("level", "events"), ("model", "season"))
    assert pr.settings_code(cfg) == "learner=glm_poisson;groups=level,events;line=model,season"
    assert pr.parse_settings(pr.settings_code(cfg), FAST) == cfg and pr.parse_settings("", FAST) == FAST
    # everything else of the base configuration is kept: the tests, the margin, the trees
    assert (cfg.n_folds, cfg.margin, cfg.model.max_iter, cfg.model.seed) == (FAST.n_folds, FAST.margin, FAST.model.max_iter, FAST.model.seed)
    for bad in ("learner=lightgbm", "groups=", "groups=level,weather", "line=model,model", "line=", "margin=0.9", "learner=glm_poisson;learner=glm_poisson",
                "learner", "learner=glm_poisson;rm -rf /", "$(id)"):
        with pytest.raises(ValueError):
            pr.parse_settings(bad, FAST)
    with pytest.raises(ValueError):
        pr.PlanConfig(members=())
    assert pr.PlanConfig(members=("season", "model")).members == ("model", "season")


def test_a_calibration_is_named_by_its_settings_its_tests_and_its_data():
    files = [{"name": "a.csv", "sha256": "11"}, {"name": "b.csv", "sha256": "22"}]
    name = pr.calibration_id(FAST, files)
    assert len(name) == 10 and name == pr.calibration_id(FAST, files[::-1])
    others = {pr.calibration_id(cfg, f) for cfg, f in (
        (replace(FAST, members=("model", "copy")), files), (replace(FAST, model=replace(FAST.model, learner="glm_poisson")), files),
        (replace(FAST, model=replace(FAST.model, groups=("level",))), files), (replace(FAST, n_folds=6), files),
        (FAST, [files[0], {"name": "b.csv", "sha256": "23"}]))}
    assert len(others) == 5 and name not in others
    assert name == pr.calibration_id(replace(FAST, margin=0.4), files)  # the margin is a setting of the app, not of the model
    # the files of the macro-economic series count for a calibration that reads them, and for no other
    from magazyn import macro as mc

    with_macro = replace(FAST, model=replace(FAST.model, groups=(*ym.BASE_GROUPS, "macro")))
    read = pr.calibration_id(with_macro, files)
    changed = {"series": [dict(entry, sha256="0" * 64) for entry in mc.sources()["series"]]}
    try:
        original, mc.sources = mc.sources, lambda: changed
        assert pr.calibration_id(with_macro, files) != read and pr.calibration_id(FAST, files) == name
    finally:
        mc.sources = original
    assert pr.calibration_id(with_macro, files) == read and read not in others | {name}


def test_only_what_the_client_app_describes_can_be_published():
    assert pr.publishable(pr.PlanConfig()) == [] and pr.publishable(FAST) == []
    assert pr.publishable(replace(FAST, model=replace(FAST.model, groups=("level", "season")))) == []  # the app reads the groups from the results
    assert pr.publishable(replace(FAST, model=replace(FAST.model, learner="glm_poisson"))) == ["learner"]
    assert pr.publishable(replace(FAST, model=replace(FAST.model, learner="boosting_squared"), members=("model",))) == ["learner", "line"]
    assert pr.publishable(replace(FAST, members=("copy", "season"))) == ["line"]
    # the client app has words and sources for every group of variables, the macro-economic one included
    assert set(pr.CLIENT_GROUPS) == set(ym.GROUPS)
    assert pr.publishable(replace(FAST, model=replace(FAST.model, groups=(*ym.BASE_GROUPS, "macro")))) == []


def test_results_say_which_calibration_they_are(plan):
    res = plan["results"]
    cal = res["meta"]["calibration"]
    assert cal == {"id": pr.calibration_id(FAST, res["data"]["files"]), "code": pr.settings_code(FAST), "blocked": []}
    assert res["meta"]["config"]["members"] == list(ys.MEMBERS) == res["model"]["shape"]["members"]
    assert res["meta"]["config"]["model"]["learner"] == "boosting_poisson" == res["model"]["spec"]["learner"]
    assert res["model"]["groups_available"] == {**res["model"]["feature_groups"], "macro": 4} and list(res["model"]["importance"]) == list(ym.BASE_GROUPS)
    assert res["model"]["macro"] is None and list(res["model"]["groups_available"]) == list(ym.GROUPS)
    assert (plan["dir"] / "cache" / res["meta"]["forecasts"]).is_file()
    from magazyn import __version__

    assert res["meta"]["version"] == __version__


@pytest.mark.parametrize("members", [("model",), ("copy", "season"), ("model", "season")])
def test_plan_line_is_the_mean_of_the_chosen_forecasts(parts, members):
    """The same cached forecasts with another make-up of the line: totals of a department stay, its weeks change."""
    prep, fc = parts["prep"], parts["fc"]
    cfg = replace(FAST, members=members)
    sh, full = pr.shape(prep, fc, cfg), parts["sh"]
    lines = sh["lines"]
    T = prep.panel.n_weeks
    in_plan = np.isfinite(fc["future"][:, 0])
    for j in range(len(prep.dept_names)):
        m = in_plan & (prep.fb.dept == j)
        if not m.any():
            continue
        for name in ("model", "copy", "season"):  # the three forecasts themselves do not depend on the choice
            assert np.allclose(lines[name][j], full["lines"][name][j])
        expected = np.mean([lines[name][j] for name in members], axis=0)
        assert np.allclose(lines["plan"][j], expected) and lines["members"][j] == len(members)
        assert np.allclose(sh["future"][m].sum(axis=0), expected)
        assert sh["future"][m].sum() == pytest.approx(fc["future"][m].sum())  # the yearly total is the model's
    assert not np.allclose(sh["future"][in_plan], full["future"][in_plan])
    complete = 0
    for k, o in enumerate(sh["origins"]):  # the tests are shaped by the same rule
        tested = np.isfinite(fc["test"][k][:, 0])
        fold = sh["fold_lines"][k]
        assert np.allclose(sh["test"][k][tested].sum(axis=0), fold["plan"].sum(axis=0))
        for j in np.flatnonzero(fold["members"] == len(members)):  # a department that has every chosen forecast
            assert np.allclose(fold["plan"][j], np.mean([fold[name][j] for name in members], axis=0))
            complete += 1
        # the oldest test has no season line yet: a department then averages the chosen forecasts it has, or keeps the model's curve
        assert (fold["members"] >= 1).all() and (fold["members"] <= len(members)).all()
    assert complete >= len(prep.dept_names) * (len(sh["origins"]) - 1)
    assert pr.shape_comparison(prep.fb.y, sh)["pair"] == pr.shape_comparison(prep.fb.y, full)["pair"]  # the reference lines stay what they were
    assert T == prep.fb.T


def test_a_department_without_any_chosen_forecast_keeps_the_models_curve():
    model = np.full((4, H), 2.0)
    last = np.tile(np.r_[np.full(26, 1.0), np.full(26, 3.0)], (4, 1))
    in_plan, dept = np.ones(4, dtype=bool), np.array([0, 0, 1, 1])
    comparable = np.array([True, True, False, False])  # the second department is young: nothing to copy
    change, profile = np.ones((2, H)), np.full((2, H), np.nan)  # and no regression anywhere
    out, lines = ys.shape_year(model, last, in_plan, comparable, dept, change, profile, members=("copy", "season"))
    assert lines["members"].tolist() == [1, 1]
    assert np.allclose(lines["plan"][0], lines["copy"][0]) and not np.allclose(lines["plan"][0], lines["model"][0])
    assert np.allclose(lines["plan"][1], lines["model"][1]) and np.allclose(out[2:], model[2:])
    with pytest.raises(ValueError):
        ys.shape_year(model, last, in_plan, comparable, dept, change, profile, members=("model", "weather"))
    with pytest.raises(ValueError):
        ys.shape_year(model, last, in_plan, comparable, dept, change, profile, members=())
