"""What else was tried before the season line joined the plan line, measured on the tests of the choice.

    python checks/alternatives.py <M5 folder or zip> <results folder>

Version 0.6 added the season line to the weekly shape of the plan. The decision was made on the
older half of the test folds (plan.json: model.shape.comparison.choice.origins); the later half took
no part in it. This script repeats, on those older folds only, the comparisons the decision rests on,
with the pipeline's own functions and the cached model forecasts:

    yearly quantity per product   the model's (M), last year's (N), a second model trained directly on
                                  yearly totals (Y), and their equal-weight averages
    weekly shape of the store     every combination of the three forecasts (the model's curve, last
                                  year on the new calendar, the season line), copies of two and three
                                  years back, and the season line with 2 to 12 harmonics

Two of its numbers are in plan.json as well (the mean of the model and the copy, and the mean of the
three) and must come out the same to the last digit. Writes <results folder>/alternatives.json and
prints the tables. About a minute once `magazyn plan` has written its cache; nothing here is used by
the plan.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

from magazyn import planrun as pr, yearmodel as ym, yearshape as ys

H = ym.HORIZON
SHAPES = {  # name: the forecasts averaged into the weekly line of a department
    "model": ["model"],
    "last_year": ["copy"],
    "season": ["season"],
    "model+last_year": ["model", "copy"],
    "model+season": ["model", "season"],
    "last_year+season": ["copy", "season"],
    "model+last_year+season": ["model", "copy", "season"],
    "model+last_two_years+season": ["model", "copy", "copy2", "season"],
    "model+last_three_years+season": ["model", "copy", "copy2", "copy3", "season"],
}
HARMONICS = (2, 4, 6, 8, 12)
DEPT_COLUMN = 10  # position of the department among the variables of the yearly model


def yearly_rows(fb: ym.FeatureBuilder, o: int, rows: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """One row per product for a forecast of its next 52 weeks in one number: what is known after week `o`."""
    first, level, dept = fb.first[rows], fb.level(o, rows), fb.dept[rows]

    def mean_of_last(weeks: int) -> np.ndarray:
        lo = np.maximum(first, o - weeks)
        return (fb.cs[rows, o] - fb.cs[rows, lo]) / np.maximum(o - lo, 1)

    def share_of_weeks_with_a_sale(weeks: int) -> np.ndarray:
        lo = np.maximum(first, o - weeks)
        return 1 - (fb.cz[rows, o] - fb.cz[rows, lo]) / np.maximum(o - lo, 1)

    nothing = np.full(len(rows), np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        before = np.where(first <= o - 2 * H, (fb.cs[rows, o - H] - fb.cs[rows, max(o - 2 * H, 0)]) / H, np.nan) if o >= H else nothing
        dept_level = (fb.dcs[dept, o] - fb.dcs[dept, max(o - H, 0)]) / min(o, H)
        dept_growth = dept_level / ((fb.dcs[dept, o - H] - fb.dcs[dept, o - 2 * H]) / H) if o >= 2 * H else nothing
        store_growth = (fb.scs[o] - fb.scs[o - H]) / (fb.scs[o - H] - fb.scs[o - 2 * H]) if o >= 2 * H else np.nan
        price = fb.price[rows, o - 1]
        columns = [
            np.log(level), mean_of_last(4) / level, mean_of_last(13) / level, mean_of_last(26) / level,
            np.where(before > 0, level / before, np.nan), np.minimum(o - first, 260),
            share_of_weeks_with_a_sale(52), share_of_weeks_with_a_sale(13),
            np.log(price), price / np.nanmean(fb.price[rows, max(o - H, 0) : o], axis=1), dept.astype(float),
            dept_growth, np.full(len(rows), store_growth), np.log(level / dept_level),
            np.full(len(rows), np.sin(2 * np.pi * o / 52.18)), np.full(len(rows), np.cos(2 * np.pi * o / 52.18)),
        ]
    return np.column_stack(columns), level


def yearly_model(fb: ym.FeatureBuilder, cfg: ym.ModelConfig, origin: int):
    """Boosted trees with the settings of the plan's model, trained on yearly totals that ended before `origin`."""
    X, weight, target = [], [], []
    for o in range(cfg.first_origin, origin - H + 1):
        rows = np.flatnonzero(fb.eligible(o))
        features, level = yearly_rows(fb, o, rows)
        X.append(features); weight.append(level); target.append(fb.y[rows, o : o + H].sum(axis=1) / (H * level))
    X, weight, target = np.vstack(X), np.concatenate(weight), np.concatenate(target)
    X[:, np.isnan(X).all(axis=0)] = 0.0  # scikit-learn cannot bin a column without a single value
    model = ym.estimator(cfg, [DEPT_COLUMN])
    model.fit(X, target, sample_weight=weight / weight.mean())
    return model, len(target)


def main(m5: Path, res_dir: Path) -> None:
    t0 = time.time()
    cfg = pr.PlanConfig()
    published = json.loads((res_dir / "plan.json").read_text(encoding="utf-8"))
    comparison = published["model"]["shape"]["comparison"]
    prep = pr.prepare(m5, cfg)
    fc, _ = pr.guard(prep, pr.forecasts(prep, cfg, res_dir / "cache", log=lambda *_: None), cfg)
    fb = prep.fb
    y, n_dept = fb.y, len(prep.dept_names)
    origins = [int(o) for o in fc["origins"]]
    folds = [origins.index(o) for o in comparison["choice"]["origins"]]  # the tests the choice was made on, nothing later
    record = np.maximum.accumulate(y, axis=1)

    # ---- the yearly quantity per product, before the weekly shape ---------------------------------
    levels: dict[str, list] = {name: [] for name in ("M", "N", "Y", "M+N", "M+Y", "M+N+Y")}
    for k in folds:
        o = origins[k]
        rows = np.flatnonzero(np.isfinite(fc["test"][k][:, 0]))
        actual = y[rows, o : o + H].sum(axis=1)
        M = fc["test"][k][rows].sum(axis=1)
        full = fb.first[rows] <= o - H  # products with a year behind them: only they have a last year to order by
        N = y[rows, o - H : o].sum(axis=1)
        model, n_rows = yearly_model(fb, cfg.model, o)
        features, level = yearly_rows(fb, o, rows)
        Y = np.minimum(model.predict(features) * H * level, cfg.forecast_cap * H * record[rows, o - 1])  # the same bound as on the weekly forecasts
        mixes = {"M": M, "N": np.where(full, N, M), "Y": Y, "M+N": np.where(full, (M + N) / 2, M), "M+Y": (M + Y) / 2,
                 "M+N+Y": np.where(full, (M + N + Y) / 3, (M + Y) / 2)}
        for name, forecast in mixes.items():
            levels[name].append({"r2": pr.r2(actual, forecast), "wape": pr.wape(actual, forecast)})
        print(f"  plan after week {o}: {len(rows)} products, yearly model on {n_rows:,} rows", flush=True)

    # ---- the weekly shape of the store, with the model's yearly quantity ------------------------------
    def members_of(k: int, design: ys.CalendarDesign) -> tuple[dict, np.ndarray]:
        """Every forecast of the weekly line of every department in fold `k`, and which departments have it."""
        o = origins[k]
        raw = fc["test"][k]
        in_plan = np.isfinite(raw[:, 0])
        change, profile, betas = ys.department_changes(y, fb.dept, n_dept, o, design, cfg.ridge)
        _, lines = ys.shape_year(raw, y[:, o - H : o], in_plan, in_plan & (fb.first <= o - H), fb.dept, change, profile)
        has_season = np.isfinite(profile).all(axis=1)
        has_copy = (lines["members"] - 1 - has_season).astype(bool)
        members = {"model": (lines["model"], lines["members"] > 0), "copy": (lines["copy"], has_copy), "season": (lines["season"], has_season)}
        for back in (2, 3):  # the same weeks two and three years earlier, moved to the calendar of the plan year
            if o - back * H < 0:
                continue
            moved = np.array([ys.calendar_change(beta, design, np.arange(o, o + H), shift=back * H) for beta in betas])
            _, older = ys.shape_year(raw, y[:, o - back * H : o - (back - 1) * H], in_plan, in_plan & (fb.first <= o - back * H),
                                     fb.dept, moved, np.full_like(profile, np.nan))
            members[f"copy{back}"] = (older["copy"], older["members"] == 2)
        return members, y[in_plan, o : o + H].sum(axis=0)

    def store_line(members: dict, recipe: list[str]) -> np.ndarray:
        """The store's weekly line: per department the mean of the listed forecasts it has (the model's curve when it has none)."""
        total = np.zeros(H)
        for j in range(n_dept):
            have = [members[name][0][j] for name in recipe if name in members and members[name][1][j]]
            total += np.mean(have, axis=0) if have else members["model"][0][j]
        return total

    design = ys.calendar_design(prep.drivers)
    shapes: dict[str, list] = {name: [] for name in SHAPES}
    for k in folds:
        members, actual = members_of(k, design)
        for name, recipe in SHAPES.items():
            line = store_line(members, recipe)
            shapes[name].append({"r2": pr.r2(actual, line), "mape": pr.mape(actual, line)})
    harmonics: dict[str, list] = {str(K): [] for K in HARMONICS}
    built_with = ys.FOURIER
    try:
        for K in HARMONICS:
            ys.FOURIER = K
            wider = ys.calendar_design(prep.drivers)
            for k in folds:
                members, actual = members_of(k, wider)
                line = store_line(members, SHAPES["model+last_year+season"])
                harmonics[str(K)].append({"r2": pr.r2(actual, line), "mape": pr.mape(actual, line)})
    finally:
        ys.FOURIER = built_with

    def summary(runs: dict[str, list], keys: tuple[str, str]) -> dict:
        return {name: {key: [v[key] for v in values] for key in keys} | {f"{key}_mean": float(np.mean([v[key] for v in values])) for key in keys}
                for name, values in runs.items()}

    out = {
        "origins": [origins[k] for k in folds], "plan_starts": [str(prep.drivers.weeks["week_start"].iloc[origins[k]])[:10] for k in folds],
        "yearly_quantity_per_product": summary(levels, ("r2", "wape")),
        "weekly_shape_of_the_store": summary(shapes, ("r2", "mape")),
        "harmonics_of_the_season_line": summary(harmonics, ("r2", "mape")),
        "harmonics_of_the_pipeline": built_with,
    }
    # the two lines the app reports as well: the same numbers must come out here
    same = {"model+last_year": "pair", "model+last_year+season": "plan"}
    out["reproduces_plan_json"] = {
        name: bool(np.allclose(out["weekly_shape_of_the_store"][name]["r2"], [comparison[theirs]["r2_folds"][k] for k in folds], rtol=0, atol=1e-12)
                   and np.allclose(out["weekly_shape_of_the_store"][name]["mape"], [comparison[theirs]["mape_folds"][k] for k in folds], rtol=0, atol=1e-12))
        for name, theirs in same.items()}
    out["reproduces_plan_json"]["harmonics"] = bool(np.allclose(out["harmonics_of_the_season_line"][str(built_with)]["r2"],
                                                                out["weekly_shape_of_the_store"]["model+last_year+season"]["r2"], rtol=0, atol=1e-12))
    (res_dir / "alternatives.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print(f"\nTests of the choice: plans from {out['plan_starts'][0]} to {out['plan_starts'][-1]} (after weeks {out['origins']})")
    print("\nYearly quantity per product: R2 in each test | mean R2 | mean weighted error")
    for name, v in out["yearly_quantity_per_product"].items():
        print(f"  {name:6s} {' '.join(f'{x:.3f}' for x in v['r2'])} | {v['r2_mean']:.4f} | {v['wape_mean']:.4f}")
    print("\nWeekly shape of the store, the model's yearly quantity: R2 within the year in each test | mean R2 | mean weekly error")
    for name, v in out["weekly_shape_of_the_store"].items():
        print(f"  {name:32s} {' '.join(f'{x:6.3f}' for x in v['r2'])} | {v['r2_mean']:.4f} | {v['mape_mean']:.4f}")
    print("\nThe mean of the three with a season line of K harmonics: mean R2 | mean weekly error")
    for name, v in out["harmonics_of_the_season_line"].items():
        print(f"  K = {name:2s} {v['r2_mean']:.4f} | {v['mape_mean']:.4f}")
    print(f"\nThe lines of plan.json come out the same: {out['reproduces_plan_json']}")
    print(f"Wrote {res_dir / 'alternatives.json'} ({time.time() - t0:.0f} s)")
    if not all(out["reproduces_plan_json"].values()):
        sys.exit("the numbers of plan.json were not reproduced")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
