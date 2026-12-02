"""End-to-end run: data -> classes -> forecasts -> safety stock -> simulation -> optimisation.

Every figure the dashboard shows is computed here and written to
`results.json`; the report layer only formats what it finds there.

Evaluation design (weeks are counted backwards from the last full week T):

    training      everything before the calibration year
    calibration   52 decision weeks: model choice, error quantiles, service-level allocation
    test          52 decision weeks: only used to report what the decisions achieved
"""

from __future__ import annotations

import hashlib
import json
import platform
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
import pandas as pd

from . import __version__
from .bootstrap import capital_at_fill, equal_fill_capital, policy_difference
from .config import Config
from .data import Panel, file_fingerprints, load_m5
from .forecast import BENCHMARKS, MODELS, Design, fill_price, first_sale_col, make_design, run_forecasts
from .inventory import calibrate, coverage, expected_shortage, order_up_to, simulate
from .metrics import bias, insample_mae, insample_scale, pinball, rmsse, wape, weighted_mean
from .optimize import max_value, min_cost
from .segments import ABC, PATTERNS, abc_classes, adi_cv2, demand_pattern, pooling_groups

M5_ZENODO_MD5 = "86f57416a314197f40a17cc6fc60cbb4"  # md5 published on zenodo.org/records/12636070


def file_md5(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def data_identity(panel: Panel, rows: np.ndarray) -> str:
    """Short hash of the series that are forecast; part of every forecast cache name."""
    h = hashlib.sha1()
    h.update(np.ascontiguousarray(panel.units[rows]).tobytes())
    h.update(np.ascontiguousarray(np.nan_to_num(panel.price[rows], nan=-1.0)).tobytes())
    h.update(",".join(panel.meta["uid"].iloc[rows]).encode())
    return h.hexdigest()[:16]


@dataclass
class Prepared:
    """Everything that is fixed before the first forecast: design, eligible series, classes."""

    design: Design
    first: np.ndarray  # (all series) 0-based column of the first sale
    price: np.ndarray  # (all series, weeks) shelf price with gaps filled
    n_price_gaps: int
    rows: np.ndarray  # indices of the eligible series
    excluded: dict[str, int]
    class_window: tuple[int, int]  # 0-based columns [start, end)
    meta: pd.DataFrame  # eligible series only, like every field below
    units: np.ndarray
    prices: np.ndarray
    revenue: np.ndarray  # revenue in the class window
    abc: np.ndarray
    adi: np.ndarray
    cv2: np.ndarray
    pattern: np.ndarray
    groups: np.ndarray  # pooling group of the forecast errors
    scale: np.ndarray  # RMSSE scale: mean squared week-to-week change in the training data
    mae_scale: np.ndarray  # mean absolute week-to-week change in the training data


def prepare(panel: Panel, cfg: Config) -> Prepared:
    """Evaluation design, eligibility rules and demand classes. Uses no data of the test year."""
    design = make_design(panel.n_weeks, cfg)
    first = first_sale_col(panel.units)
    price, n_price_gaps = fill_price(panel.price)

    # classes are computed on the weeks before the first test decision week
    c_end = design.first_test_week - 1
    c_start = c_end - cfg.class_window_weeks
    if c_start < 0:
        raise ValueError("class_window_weeks is longer than the history before the test year")
    win_units = panel.units[:, c_start:c_end]
    win_revenue = np.nansum(win_units * price[:, c_start:c_end], axis=1)

    never_sold = first < 0
    short_history = ~never_sold & (first + 1 > design.origins[0] - cfg.min_history_weeks + 1)
    no_recent_sales = ~never_sold & ~short_history & (win_units.sum(axis=1) <= 0)
    no_price = np.isnan(price[:, min(c_start, design.origins[0] - 1) :]).any(axis=1)
    no_price &= ~never_sold & ~short_history & ~no_recent_sales
    eligible = ~(never_sold | short_history | no_recent_sales | no_price)
    rows = np.flatnonzero(eligible)
    if len(rows) == 0:
        raise ValueError("no series pass the eligibility rules")
    if (first[rows] > c_start).any():
        raise ValueError("class window starts before the first sale of some series; shorten class_window_weeks")

    units = panel.units[rows]
    revenue = win_revenue[rows]
    abc = abc_classes(revenue, cfg.abc_cuts)
    adi, cv2 = adi_cv2(win_units[rows])
    pattern = demand_pattern(win_units[rows], cfg.adi_cut, cfg.cv2_cut)
    train_end = int(design.origins[0])
    return Prepared(
        design=design,
        first=first,
        price=price,
        n_price_gaps=n_price_gaps,
        rows=rows,
        excluded={
            "never_sold": int(never_sold.sum()),
            "short_history": int(short_history.sum()),
            "no_sales_in_class_window": int(no_recent_sales.sum()),
            "missing_price": int(no_price.sum()),
        },
        class_window=(c_start, c_end),
        meta=panel.meta.iloc[rows].reset_index(drop=True),
        units=units,
        prices=price[rows],
        revenue=revenue,
        abc=abc,
        adi=adi,
        cv2=cv2,
        pattern=pattern,
        groups=pooling_groups(abc, pattern, cfg.min_group_size),
        scale=insample_scale(units, first[rows], end=train_end),
        mae_scale=insample_mae(units, first[rows], end=train_end),
    )


def _accuracy(y: np.ndarray, f: np.ndarray, scale: np.ndarray, weight: np.ndarray) -> dict[str, float]:
    return {
        "wrmsse": weighted_mean(rmsse(y, f, scale), weight),
        "wape": wape(y, f),
        "bias": bias(y, f),
    }


def _policy_totals(sim: dict, choice: np.ndarray | int) -> dict[str, float]:
    """Totals of a policy; `choice` is one level index for all series or one index per series."""
    n = sim["inv_value"].shape[1]
    idx = np.arange(n)
    k = np.full(n, choice) if np.isscalar(choice) else choice
    served_v = sim["served_value"][k, idx].sum()
    demand_v = sim["demand_value"][k, idx].sum()
    served_u = sim["served_units"][k, idx].sum()
    demand_u = sim["demand_units"][k, idx].sum()
    return {
        "capital": float(sim["inv_value"][k, idx].sum()),
        "stock_units": float(sim["inv_units"][k, idx].sum()),
        "fill_value": float(served_v / demand_v),
        "fill_units": float(served_u / demand_u),
        "lost_value": float(demand_v - served_v),
        "stockout_weeks_share": float(sim["stockout_weeks"][k, idx].sum() / (n * sim["_weeks"])),
    }


def run(m5_path: str | Path, cfg: Config = Config(), out_dir: str | Path = "results", log=print) -> dict:
    t_start = time.time()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    m5_path = Path(m5_path)

    # ------------------------------------------------------------------ data
    log("1/6 reading M5 files")
    panel = load_m5(m5_path, cfg.stores)
    prep = prepare(panel, cfg)
    design, first, rows = prep.design, prep.first, prep.rows
    P, L = design.P, cfg.lead_time_weeks
    n_price_gaps, n = prep.n_price_gaps, len(rows)
    c_start, c_end = prep.class_window
    meta, units, prices, revenue = prep.meta, prep.units, prep.prices, prep.revenue
    abc, adi, cv2, pattern, groups, scale = prep.abc, prep.adi, prep.cv2, prep.pattern, prep.groups, prep.scale
    md5 = file_md5(m5_path)
    log(f"    {panel.n_series} series, {n} eligible, {panel.n_weeks} full weeks")

    # ------------------------------------------------------------- forecasts
    log("2/6 rolling-origin forecasts")
    cubes = run_forecasts(panel, rows, design, cfg, log, out_dir / "cache", data_identity(panel, rows))
    target_cols = design.target_cols()
    Y = units[:, target_cols]  # (n, windows, P)
    cal_w = slice(0, design.n_cal_scores)  # calibration windows that end before the test year
    test_w = design.test

    log("3/6 accuracy and model choice")
    accuracy: dict = {}
    for m in MODELS:
        accuracy[m] = {}
        for period, w in (("cal", cal_w), ("test", test_w)):
            accuracy[m][period] = {"all": _accuracy(Y[:, w], cubes[m][:, w], scale, revenue)}
            for p in PATTERNS:
                mask = pattern == p
                if mask.any():
                    accuracy[m][period][p] = _accuracy(Y[mask][:, w], cubes[m][mask][:, w], scale[mask], revenue[mask])

    chosen: dict[str, str] = {}
    for p in PATTERNS:
        if (pattern == p).any():
            scores = {m: accuracy[m]["cal"][p]["wrmsse"] for m in MODELS}
            chosen[p] = min(scores, key=lambda m: (np.inf if np.isnan(scores[m]) else scores[m]))
    model_of = np.array([chosen[p] for p in pattern], dtype=object)
    F = np.zeros_like(Y)
    for m in set(model_of):
        F[model_of == m] = cubes[m][model_of == m]
    accuracy["selected"] = {}
    for period, w in (("cal", cal_w), ("test", test_w)):
        accuracy["selected"][period] = {"all": _accuracy(Y[:, w], F[:, w], scale, revenue)}
        for p in PATTERNS:
            mask = pattern == p
            if mask.any():
                accuracy["selected"][period][p] = _accuracy(Y[mask][:, w], F[mask][:, w], scale[mask], revenue[mask])

    # ------------------------------------------------------------- inventory
    log("4/6 safety stock and policy simulation")
    levels = cfg.service_levels
    kb = levels.index(cfg.benchmark_level)
    demand_dec = units[:, design.origins]  # demand of each decision week
    price_dec = prices[:, design.origins]
    DP = Y.sum(axis=2)  # demand over the protection interval

    def stock_policy(forecast: np.ndarray):
        FP = forecast.sum(axis=2)
        cal = calibrate((DP - FP)[:, cal_w], groups, pattern, levels)
        S = order_up_to(FP, cal)
        sims = {}
        for name, w in (("cal", design.cal), ("test", design.test)):
            sim = simulate(S[:, :, w], demand_dec[:, w], price_dec[:, w], L, cfg.case_pack, review=cfg.review_weeks)
            sim["_weeks"] = S[:, :, w].shape[-1]
            sims[name] = sim
        cov = {"cal": coverage(DP[:, cal_w], S[:, :, cal_w]), "test": coverage(DP[:, test_w], S[:, :, test_w])}
        return cal, S, sims, cov

    cal, S, sims, cov = stock_policy(F)
    uniform = [
        {"level": a, "cal": _policy_totals(sims["cal"], k), "test": _policy_totals(sims["test"], k)}
        for k, a in enumerate(levels)
    ]
    coverage_by_group = {}
    for g in np.unique(groups):
        mask = groups == g
        coverage_by_group[str(g)] = {
            "n_series": int(mask.sum()),
            "test": coverage(DP[mask][:, test_w], S[:, mask][:, :, test_w]).tolist(),
        }

    # Quantile check: the same forecast and error scale, multiplier from the normal distribution
    # instead of the empirical quantile (the textbook z * sigma rule).
    z = np.array([NormalDist().inv_cdf(a) for a in levels])
    FP_sel = F.sum(axis=2)
    S_normal = np.clip(FP_sel[None, :, :] + z[:, None, None] * cal.scale[None, :, None], 0.0, None)
    sim_normal = simulate(
        S_normal[:, :, design.test], demand_dec[:, design.test], price_dec[:, design.test], L, cfg.case_pack, review=cfg.review_weeks
    )
    sim_normal["_weeks"] = design.n_test

    def scaled_pinball(S_levels: np.ndarray) -> list[float]:
        """Mean pinball loss of every quantile level on the test year, scaled per series (SQL)."""
        ok = prep.mae_scale > 0
        return [
            float((pinball(DP[ok][:, test_w], S_levels[k][ok][:, test_w], a).mean(axis=1) / prep.mae_scale[ok]).mean())
            for k, a in enumerate(levels)
        ]

    quantile_check = {
        "z": z.tolist(),
        "empirical": {
            "coverage_test": cov["test"].tolist(),
            "sql_test": scaled_pinball(S),
            "policy_test": [_policy_totals(sims["test"], k) for k in range(len(levels))],
        },
        "normal": {
            "coverage_test": coverage(DP[:, test_w], S_normal[:, :, test_w]).tolist(),
            "sql_test": scaled_pinball(S_normal),
            "policy_test": [_policy_totals(sim_normal, k) for k in range(len(levels))],
        },
    }

    # What a better forecast is worth in stock: the same policy and the same
    # safety-stock method, only the forecast changes. Models are compared at the
    # fill rate the selected forecasts reach with the benchmark service level.
    demand_units_test = demand_dec[:, design.test].sum(axis=1)
    sel = sims["test"]
    selected_curve = [{"level": a, **_policy_totals(sel, k)} for k, a in enumerate(levels)]
    target_fill = selected_curve[kb]["fill_units"]
    ladder: dict = {}
    for m in MODELS:
        _, _, sims_m, cov_m = stock_policy(cubes[m])
        sim_m = sims_m["test"]
        curve = [{"level": a, **_policy_totals(sim_m, k)} for k, a in enumerate(levels)]
        need = capital_at_fill(
            np.array([c["fill_units"] for c in curve]), np.array([c["capital"] for c in curve]), target_fill
        )
        ladder[m] = {
            "curve": curve,
            "coverage_test": cov_m["test"].tolist(),
            "capital_at_target": None if np.isnan(need) else need,
            # capital of the selected forecasts against this model's capital at the same fill rate
            "selected_vs_model": equal_fill_capital(
                sel["served_units"][kb], sel["inv_value"][kb], sim_m["served_units"], sim_m["inv_value"],
                demand_units_test, cfg.n_boot, cfg.seed,
            ),
        }
    forecast_value = {
        "level": cfg.benchmark_level,
        "benchmark_model": min(BENCHMARKS, key=lambda m: accuracy[m]["cal"]["all"]["wrmsse"]),
        "target_fill_units": target_fill,
        "models": ladder,
        "selected": {"curve": selected_curve, "capital_at_target": selected_curve[kb]["capital"]},
    }

    # ---------------------------------------------------------- optimisation
    log("5/6 service-level allocation under a capital budget")
    # Planning inputs (calibration year). Capital comes from the simulated stock path;
    # the shortage comes from the pooled error distribution, not from each item's own luck.
    n_weeks_cal = design.n_cal
    plan_price = price_dec[:, design.cal].mean(axis=1)
    short_units = expected_shortage(cal) * n_weeks_cal / cfg.review_weeks  # (n, K) expected units lost per year
    short_value = short_units * plan_price[:, None]
    demand_units_cal = demand_dec[:, design.cal].sum(axis=1)
    demand_value_cal = (demand_dec[:, design.cal] * price_dec[:, design.cal]).sum(axis=1)
    served = {
        "units": demand_units_cal[:, None] - short_units,
        "value": demand_value_cal[:, None] - short_value,
    }
    cost = sims["cal"]["inv_value"].T.copy()  # (n, K)
    idx = np.arange(n)
    tercile = np.digitize(plan_price, np.quantile(plan_price, [1 / 3, 2 / 3]))  # 0 low, 1 mid, 2 high
    price_bands = {
        "bounds": [float(x) for x in np.quantile(plan_price, [0, 1 / 3, 2 / 3, 1])],
        "n": np.bincount(tercile, minlength=3).tolist(),
    }

    def planned(choice: np.ndarray) -> dict[str, float]:
        return {
            "capital": float(cost[idx, choice].sum()),
            "fill_units": float(1 - short_units[idx, choice].sum() / demand_units_cal.sum()),
            "fill_value": float(1 - short_value[idx, choice].sum() / demand_value_cal.sum()),
        }

    def mix_of(choice: np.ndarray) -> dict[str, list[int]]:
        mix = {"all": np.bincount(choice, minlength=len(levels)).tolist()}
        for a in ABC:
            mix[a] = np.bincount(choice[abc == a], minlength=len(levels)).tolist()
        for b, name in enumerate(("price_low", "price_mid", "price_high")):
            mix[name] = np.bincount(choice[tercile == b], minlength=len(levels)).tolist()
        return mix

    def describe(alloc, budget: float | None) -> dict:
        return {
            "budget": budget,
            "planned": planned(alloc.choice),
            "test": _policy_totals(sims["test"], alloc.choice),
            "mix": mix_of(alloc.choice),
            "optimal": alloc.optimal,
            "gap": alloc.gap,
        }

    for k, row in enumerate(uniform):
        row["planned"] = planned(np.full(n, k))

    floor, ceiling = float(cost.min(axis=1).sum()), float(cost.max(axis=1).sum())
    budgets = np.linspace(floor, ceiling, cfg.n_budgets)
    budgets[0] = floor * (1 + 1e-9)

    served_test = {"units": sims["test"]["served_units"], "value": sims["test"]["served_value"]}
    demand_test = {"units": sims["test"]["demand_units"][0], "value": sims["test"]["demand_value"][0]}
    cost_test = sims["test"]["inv_value"]

    optimisation: dict = {}
    choices_by_objective: dict[str, np.ndarray] = {}
    key_choices: dict[str, dict[str, np.ndarray]] = {}
    for objective in ("units", "value"):
        log(f"  objective '{objective}': {len(budgets) + 2} allocation problems")
        v = served[objective]
        frontier, choices = [], []
        for b in budgets:
            alloc = max_value(v, cost, float(b), cfg.mip_rel_gap)
            frontier.append(describe(alloc, float(b)))
            choices.append(alloc.choice)
        same_budget = max_value(v, cost, float(cost[:, kb].sum()), cfg.mip_rel_gap)
        same_service = min_cost(v, cost, float(v[:, kb].sum()), cfg.mip_rel_gap)
        block = {"frontier": frontier}
        for name, alloc in (("same_budget", same_budget), ("same_service", same_service)):
            entry = describe(alloc, None)
            entry["vs_uniform"] = {}
            for metric in ("units", "value"):
                entry["vs_uniform"][metric] = policy_difference(
                    served_test[metric][alloc.choice, idx],
                    cost_test[alloc.choice, idx],
                    served_test[metric][kb],
                    cost_test[kb],
                    demand_test[metric],
                    cfg.n_boot,
                    cfg.seed,
                )
            block[name] = entry
        optimisation[objective] = block
        choices_by_objective[objective] = np.array(choices)
        key_choices[objective] = {"same_budget": same_budget.choice, "same_service": same_service.choice}

    # ----------------------------------------------------------------- output
    log("6/6 writing results")
    weeks = panel.weeks
    wk = lambda t: str(weeks["week_start"].iloc[int(t) - 1].date())  # noqa: E731
    wk_end = lambda t: str(weeks["week_end"].iloc[int(t) - 1].date())  # noqa: E731
    dec = design.decision_weeks

    class_matrix = []
    for a in ABC:
        for p in PATTERNS:
            mask = (abc == a) & (pattern == p)
            class_matrix.append(
                {
                    "abc": a,
                    "pattern": p,
                    "n": int(mask.sum()),
                    "revenue_share": float(revenue[mask].sum() / revenue.sum()),
                    "group": str(groups[mask][0]) if mask.any() else None,
                }
            )

    sku = meta.copy()
    sku["abc"] = abc
    sku["pattern"] = pattern
    sku["group"] = groups
    sku["model"] = model_of
    sku["adi"] = np.round(adi, 3)
    sku["cv2"] = np.round(cv2, 3)
    sku["revenue_104w"] = np.round(revenue, 2)
    sku["mean_weekly_units"] = np.round(units[:, c_start:c_end].mean(axis=1), 3)
    sku["price_last"] = prices[:, -1]
    sku["error_scale"] = np.round(cal.scale, 3)
    for k, a in enumerate(levels):
        sku[f"safety_stock_{a:g}"] = np.round(cal.q_series[:, k] * cal.scale, 2)
    sku["level_uniform"] = cfg.benchmark_level
    primary = cfg.objective
    sku["price_band"] = np.array(["low", "mid", "high"], dtype=object)[tercile]
    for objective in ("units", "value"):
        sku[f"level_same_budget_{objective}"] = np.array(levels)[key_choices[objective]["same_budget"]]
        sku[f"level_same_service_{objective}"] = np.array(levels)[key_choices[objective]["same_service"]]
    sku["order_up_to_last_week"] = np.round(S[key_choices[primary]["same_budget"], idx, -1], 2)
    sku.to_csv(out_dir / "sku_parameters.csv", index=False)

    explorer = _explorer(
        meta, units, prices, abc, pattern, model_of, revenue, cal, F, S, design, cfg,
        key_choices[primary]["same_budget"], key_choices[primary]["same_service"],
        choices_by_objective[primary], demand_dec, price_dec, weeks,
    )

    results = {
        "meta": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "runtime_seconds": round(time.time() - t_start, 1),
            "package_version": __version__,
            "python": platform.python_version(),
            "libraries": {p: version(p) for p in ("numpy", "pandas", "scipy", "scikit-learn", "statsforecast", "mlforecast")},
            "config": cfg.to_dict(),
        },
        "data": {
            **panel.source,
            "md5": md5,
            "md5_matches_zenodo": (md5 == M5_ZENODO_MD5) if md5 else None,
            "files": file_fingerprints(m5_path),
            "n_series_loaded": panel.n_series,
            "n_eligible": n,
            "excluded": prep.excluded,
            "price_gaps_filled": n_price_gaps,
            "n_weeks": panel.n_weeks,
            "first_week": wk(1),
            "last_week_end": wk_end(panel.n_weeks),
            "zero_share_weekly": float((units[:, c_start:] == 0).mean()),
            "departments": sorted(meta["dept_id"].unique().tolist()),
            "categories": sorted(meta["cat_id"].unique().tolist()),
        },
        "design": {
            "protection_weeks": P,
            "n_windows": design.n_windows,
            "class_window": [wk(c_start + 1), wk_end(c_end)],
            "calibration": [wk(dec[0]), wk_end(dec[design.n_cal - 1])],
            "calibration_error_windows": design.n_cal_scores,
            "test": [wk(dec[design.n_cal]), wk_end(dec[-1])],
            "training_end": wk_end(design.origins[0]),
            "revenue_class_window": float(revenue.sum()),
            "demand_value_test": float(demand_test["value"].sum()),
            "demand_units_test": float(demand_test["units"].sum()),
            "demand_value_cal": float(demand_value_cal.sum()),
            "demand_units_cal": float(demand_units_cal.sum()),
        },
        "classes": {
            "matrix": class_matrix,
            "abc": {a: int((abc == a).sum()) for a in ABC},
            "pattern": {p: int((pattern == p).sum()) for p in PATTERNS},
        },
        "accuracy": accuracy,
        "chosen_model": chosen,
        "calibration": {
            "levels": list(levels),
            "coverage_test": cov["test"].tolist(),
            "coverage_cal": cov["cal"].tolist(),
            "coverage_by_group": coverage_by_group,
            "q_group": cal.q_group,
            "loss_group": cal.loss_group,
            "n_scores": cal.n_scores,
            "n_zero_scale": cal.n_zero_scale,
        },
        "quantile_check": quantile_check,
        "uniform": uniform,
        "benchmark_index": kb,
        "forecast_value": forecast_value,
        "price_bands": price_bands,
        "primary_objective": primary,
        "optimisation": optimisation,
        "explorer": explorer,
    }
    (out_dir / "results.json").write_text(json.dumps(_round(results), ensure_ascii=False, allow_nan=False))
    log(f"done in {results['meta']['runtime_seconds']} s -> {out_dir / 'results.json'}")
    return results


def _explorer(
    meta, units, prices, abc, pattern, model_of, revenue, cal, F, S, design, cfg,
    choice_budget, choice_service, choices, demand_dec, price_dec, weeks, per_group: int = 3, history: int = 156,
) -> dict:
    """A small, fixed sample of series for the SKU view: the top sellers of every class."""
    kb = cfg.service_levels.index(cfg.benchmark_level)
    picked: list[int] = []
    for a in ABC:
        for p in PATTERNS:
            idx = np.flatnonzero((abc == a) & (pattern == p))
            picked += idx[np.argsort(-revenue[idx], kind="stable")][:per_group].tolist()
    picked = np.array(picked, dtype=int)
    T = units.shape[1]
    h0 = max(0, T - history)
    test = design.test
    n_test = design.n_test

    S_uni = S[kb][picked][:, test]
    S_opt = S[choice_budget[picked], picked][:, test]
    sim_uni = simulate(S_uni, demand_dec[picked][:, test], price_dec[picked][:, test], cfg.lead_time_weeks, cfg.case_pack, True, cfg.review_weeks)
    sim_opt = simulate(S_opt, demand_dec[picked][:, test], price_dec[picked][:, test], cfg.lead_time_weeks, cfg.case_pack, True, cfg.review_weeks)

    series = []
    for j, i in enumerate(picked):
        series.append(
            {
                "uid": meta["uid"].iloc[i],
                "item": meta["item_id"].iloc[i],
                "dept": meta["dept_id"].iloc[i],
                "cat": meta["cat_id"].iloc[i],
                "store": meta["store_id"].iloc[i],
                "abc": abc[i],
                "pattern": pattern[i],
                "model": model_of[i],
                "price": float(prices[i, -1]),
                "revenue": float(revenue[i]),
                "scale": float(cal.scale[i]),
                "level_same_budget": cfg.service_levels[int(choice_budget[i])],
                "level_same_service": cfg.service_levels[int(choice_service[i])],
                "choice_by_budget": choices[:, i].tolist(),
                "units": units[i, h0:].tolist(),
                "forecast_h1": F[i, :, 0].tolist(),
                "S_uniform": S_uni[j].tolist(),
                "S_optimised": S_opt[j].tolist(),
                "stock_uniform": sim_uni["paths"]["start"][j].tolist(),
                "stock_optimised": sim_opt["paths"]["start"][j].tolist(),
                "sales_uniform": sim_uni["paths"]["sales"][j].tolist(),
                "sales_optimised": sim_opt["paths"]["sales"][j].tolist(),
            }
        )
    return {
        "history_weeks": [str(d.date()) for d in weeks["week_start"].iloc[h0:]],
        "decision_weeks": [str(weeks["week_start"].iloc[int(t) - 1].date()) for t in design.decision_weeks],
        "n_cal": design.n_cal,
        "n_test": n_test,
        "series": series,
    }


def _round(obj, digits: int = 6):
    """Round floats for a compact file and turn NaN into null (strict JSON)."""
    if isinstance(obj, dict):
        return {str(k): _round(v, digits) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_round(v, digits) for v in obj]
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        if not np.isfinite(f):
            return None
        return float(f"{f:.{digits}g}") if abs(f) < 1e6 else round(f, 2)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return _round(obj.tolist(), digits)
    return obj
