"""Independent recomputation of the numbers the app shows, from the raw M5 files.

    python checks/verify_plan.py <M5 folder or zip> <results folder> [--cache <folder>] [--record <file>]

Uses numpy and pandas only, no function of the `magazyn` package. Inputs: the
raw CSV files and the cached model forecasts (the file plan.json names, looked
for in <results folder>/cache or in the folder given with --cache). What lies
between them and the app is written again here, in its own words:

    weekly sales            daily file -> Walmart weeks, store filter, shelf prices
    who is in the plan      weeks since the first sale, sales in the last 52 weeks
    bound on forecasts      no weekly forecast above a multiple of the product's highest week so far
    calendar                SNAP days, closed days and events of every week against the calendar file
    calendar effects        the ridge regression per department and the change of the plan year's calendar
    weekly shape            the model's curve, last year's weeks on the new calendar and the season line
                            (the regression's own forecast), averaged; products scaled to the line
    lines of the shape      every forecast of the shape alone, the mean of two, the mean of three and the
                            season line of hindsight on the store's tested weeks; how the choice was made;
                            what season and calendar leave unexplained
    order plan              yearly sums, rounding rule, tolerance, segments (ABC and demand pattern)
    spread of demand        ratio actual / forecast on the test folds, by forecast size
    money                   expected units gained and stock avoided, margin, totals; the check on the folds
    accuracy                R2 and errors of the yearly and of the monthly quantity per product, also against
                            ordering as last year; weekly and yearly store sales; on the test folds and, for
                            the final model, on every year of the past
    the fit                 the final model's one-week-ahead values against the sales of the whole past,
                            and the count of its training rows
    macro-economic series   for a calibration that reads them: the checksums of the three files, the last month
                            published on the day of the plan and of every test, and the four variables on
                            those days, computed again from the files with the publication rule
    the calibration         which forecasts the plan line is made of, as the settings say; with --record,
                            the record the workbench shows against plan.json and the means of its tests

Every recomputed number is compared with results/plan.json; the script prints
each comparison and ends with ALL CHECKS PASSED or the list of differences.
With --record and no difference, the record is stamped with the number of
comparisons: the workbench shows only stamped records.
What it cannot recompute is the model itself: its forecasts are taken from the
cache as they are (the test suite covers the model: no look-ahead, same result
on a second run).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

H = 52
MAJOR = ("Christmas", "Thanksgiving", "Easter", "SuperBowl", "IndependenceDay", "Halloween")


def read_csv(source: Path, name: str, **kw) -> pd.DataFrame:
    if source.is_dir():
        return pd.read_csv(source / name, **kw)
    with zipfile.ZipFile(source) as archive:
        member = next(n for n in archive.namelist() if n.rsplit("/", 1)[-1] == name)
        return pd.read_csv(io.BytesIO(archive.read(member)), **kw)


class Report:
    def __init__(self) -> None:
        self.failed: list[str] = []
        self.n = 0

    def check(self, name: str, mine, theirs, tol: float = 1e-9) -> None:
        self.n += 1
        if isinstance(mine, (int, np.integer)) and isinstance(theirs, (int, np.integer)):
            ok = int(mine) == int(theirs)
        elif isinstance(mine, str) or isinstance(theirs, str):
            ok = mine == theirs
        else:
            ok = math.isclose(float(mine), float(theirs), rel_tol=tol, abs_tol=tol)
        print(f"  {'ok  ' if ok else 'DIFF'} {name}: {mine} | plan.json: {theirs}")
        if not ok:
            self.failed.append(name)

    def same(self, name: str, mine, theirs, tol: float = 0.0) -> None:
        """Two arrays, element by element; reports the largest gap."""
        a, b = np.asarray(mine, dtype=float), np.asarray(theirs, dtype=float)
        gap = float(np.abs(a - b).max()) if a.shape == b.shape and a.size else (0.0 if a.shape == b.shape else math.inf)
        self.check(f"{name} (largest gap over {a.size} values, allowed {tol})", "identical" if gap <= tol else f"gap {gap}", "identical")


def r2(a, f):
    return 1 - float(((a - f) ** 2).sum() / ((a - a.mean()) ** 2).sum())


def mape(a, f):
    return float(np.mean(np.abs(a - f) / a))


def wape(a, f):
    return float(np.abs(a - f).sum() / a.sum())


def main(m5: Path, res_dir: Path, cache_dir: Path | None = None, record_path: Path | None = None) -> bool:
    R = json.loads((res_dir / "plan.json").read_text(encoding="utf-8"))
    cfg, P = R["meta"]["config"], R["products"]
    cache_dir = cache_dir or res_dir / "cache"
    if R["meta"].get("forecasts"):  # the results name the forecasts they were made from
        caches = [cache_dir / R["meta"]["forecasts"]]
    else:  # results written before they did: the newest file of the folder
        caches = sorted(cache_dir.glob("plan_*.npz"), key=lambda p: p.stat().st_mtime)
    if not caches or not caches[-1].is_file():
        sys.exit(f"no cached forecasts in {cache_dir}; run `magazyn plan` first")
    with np.load(caches[-1]) as archive:  # read every array once; the archive itself decompresses on each access
        fc = {key: archive[key] for key in archive.files}
    chosen = cfg.get("members", ["model", "copy", "season"])  # the forecasts the plan line is the mean of
    origins = [int(o) for o in fc["origins"]]
    rep = Report()

    # ---- weekly sales and prices, written again ------------------------------------------
    print("Weekly sales and prices")
    cal = read_csv(m5, "calendar.csv", parse_dates=["date"])
    sales = read_csv(m5, "sales_train_evaluation.csv")
    sales = sales[sales["store_id"] == cfg["store"]].reset_index(drop=True)
    day_cols = [c for c in sales.columns if c.startswith("d_")]
    week_of_day = cal.set_index("d")["wm_yr_wk"].reindex(day_cols)
    days_per_week = week_of_day.value_counts()
    full_weeks = sorted(w for w, k in days_per_week.items() if k == 7)
    daily = sales[day_cols].T
    daily["week"] = week_of_day.to_numpy()
    weekly = daily[daily["week"].isin(full_weeks)].groupby("week").sum().T.to_numpy(dtype=float)  # products x weeks
    n, T = weekly.shape
    ids = sales["item_id"].tolist()
    depts = sorted(sales["dept_id"].unique())
    dept = np.array([depts.index(d) for d in sales["dept_id"]])
    rep.check("products", n, R["data"]["n_products"])
    rep.check("full weeks", T, R["data"]["n_weeks"])
    rep.check("product codes in the same order", "yes" if ids == P["id"] else "no", "yes")
    rep.check("departments", "yes" if depts == R["data"]["dept_names"] and dept.tolist() == P["dept"] else "no", "yes")
    first_day = cal.loc[cal["wm_yr_wk"] == full_weeks[0], "date"].min().date()
    rep.check("first week starts", str(first_day), R["data"]["first_week"])
    rep.check("last week ends", str(first_day + dt.timedelta(days=7 * T - 1)), R["data"]["last_week_end"])
    plan_start = first_day + dt.timedelta(days=7 * T)
    rep.check("plan starts", str(plan_start), R["data"]["plan_start"])
    rep.check("plan ends", str(plan_start + dt.timedelta(days=7 * H - 1)), R["data"]["plan_end"])
    step = R["data"]["history_step"]
    periods = T // step
    hist = np.array([[weekly[i, T - (periods - k) * step : T - (periods - k - 1) * step].sum() for k in range(periods)] for i in range(n)])
    rep.same("history of every product in four-week totals", hist, P["history"])
    prices = read_csv(m5, "sell_prices.csv")
    prices = prices[prices["store_id"] == cfg["store"]]
    table = prices.pivot(index="item_id", columns="wm_yr_wk", values="sell_price").reindex(index=ids, columns=full_weeks)
    price = table.ffill(axis=1).bfill(axis=1).to_numpy()  # last known price forward, first known price back
    rep.same("latest shelf price of every product", np.round(price[:, T - 1], 2), P["price"])

    # ---- who is in the plan -------------------------------------------------------------
    print("Products in the plan")
    min_history = R["model"]["min_history"]
    first = np.array([int(np.flatnonzero(weekly[i] > 0)[0]) if (weekly[i] > 0).any() else T for i in range(n)])

    def planned(o: int) -> np.ndarray:
        return np.array([first[i] <= o - min_history and weekly[i, max(first[i], o - H) : o].sum() > 0 for i in range(n)])

    in_plan = planned(T)
    comparable = in_plan & (first <= T - H)
    status = np.where(comparable, 0, np.where(in_plan, 1, 2))
    rep.check("status of every product", "identical" if status.tolist() == P["status"] else "different", "identical")
    rep.check("in the plan", int(in_plan.sum()), R["data"]["n_plan"])
    rep.check("with a year of history", int(comparable.sum()), R["data"]["n_comparable"])
    rep.check("forecast exists exactly for planned products", "yes" if (np.isfinite(fc["future"][:, 0]) == in_plan).all() else "no", "yes")
    rep.check("week of the first sale of every product", "identical" if first.tolist() == P["first_week"] else "different", "identical")
    for k, o in enumerate(origins):
        if not (np.isfinite(fc["test"][k][:, 0]) == planned(o)).all():
            rep.check(f"test fold {k + 1}: forecast exists exactly for the products planned then", "no", "yes")
    early = [int(o) for o in fc["early_origins"]]
    rep.check("earlier yearly plans of the final model: start weeks", str(early), str([e["origin"] for e in R["model"]["early"]]))
    rep.check("earlier yearly plans: same step as the tests, back to the model's first forecast week",
              "yes" if early == list(range(origins[0] - cfg["fold_step"], cfg["model"]["first_origin"] - 1, -cfg["fold_step"]))[::-1] else "no", "yes")
    for k, o in enumerate(early):
        if not (np.isfinite(fc["train_early"][k][:, 0]) == planned(o)).all():
            rep.check(f"earlier plan from week {o + 1}: forecast exists exactly for the products planned then", "no", "yes")
        if R["model"]["early"][k]["plan_start"] != str(first_day + dt.timedelta(days=7 * o)):
            rep.check(f"earlier plan from week {o + 1}: start date", R["model"]["early"][k]["plan_start"], str(first_day + dt.timedelta(days=7 * o)))

    # ---- the bound on the model's weekly forecasts, written again -----------------------------
    print("Bound on weekly forecasts")
    factor, guard = cfg["forecast_cap"], R["model"]["guard"]
    rep.check("bound: multiple of the product's highest week so far", factor, guard["factor"])

    def bounded(values: np.ndarray, o: int):
        """Forecasts made after `o` known weeks, none above `factor` x the best week among those `o`."""
        limit = factor * weekly[:, :o].max(axis=1)
        limit = limit[:, None] if values.ndim == 2 else limit
        over = np.nan_to_num(values, nan=-1.0) > limit
        return np.where(over, limit, values), int(over.sum())

    changed = {}
    for key, starts in (("test", origins), ("train", origins), ("train_early", early)):
        done = [bounded(fc[key][k], o) for k, o in enumerate(starts)]
        fc[key], changed[key] = np.stack([d[0] for d in done]), sum(d[1] for d in done)
    fc["future"], changed["plan"] = bounded(fc["future"], T)
    fc["fitted"], changed["fitted"] = fc["fitted"].copy(), 0
    for t in range(1, T):
        if np.isfinite(fc["fitted"][:, t]).any():
            fc["fitted"][:, t], k_over = bounded(fc["fitted"][:, t], t)
            changed["fitted"] += k_over
    for key, k_over in changed.items():
        rep.check(f"weekly forecasts brought down to the bound: {key}", k_over, guard[key]["weeks"])
    rep.check("tested weekly forecasts in all", int(np.isfinite(fc["test"]).sum()), guard["test"]["of_weeks"])

    # ---- calendar of all 277 + 52 weeks ---------------------------------------------------
    print("Calendar")
    W = R["calendar"]["weeks"]
    rep.check("weeks in the calendar", len(W), T + H)
    cal["day"] = cal["date"].dt.date
    file_last = cal["day"].max()
    snap_col = f"snap_{R['meta']['state']}"
    bad = 0
    for w in range(T + H):
        days = [first_day + dt.timedelta(days=7 * w + k) for k in range(7)]
        rows = cal[(cal["day"] >= days[0]) & (cal["day"] <= days[-1])]
        closed = sum(d.month == 12 and d.day == 25 for d in days)
        if days[-1] <= file_last:  # the file covers the week: SNAP flags and events must be the file's
            names = sorted(str(v) for c in ("event_name_1", "event_name_2") for v in rows[c].dropna())
            bad += int(rows[snap_col].sum()) != W[w]["snap"] or names != sorted(e[1] for e in W[w]["events"])
        else:  # after the file: the SNAP rule of the state (first ten days of a month in California)
            bad += (R["meta"]["state"] == "CA" and sum(d.day <= 10 for d in days) != W[w]["snap"])
        bad += closed != W[w]["closed"]
        bad += any(not (str(days[0]) <= e[0] <= str(days[-1])) for e in W[w]["events"])
    rep.check("weeks whose SNAP days, closed days or events differ from the calendar file or the rules", bad, 0)
    snap = np.array([w["snap"] for w in W], dtype=float)
    closed = np.array([w["closed"] for w in W], dtype=float)
    names_of = [[e[1] for e in w["events"]] for w in W]
    moves = [m for m in R["calendar"]["moves"]]
    rep.check("events of the plan year", sum(len(x) for x in names_of[T:]), len(moves))
    wrong = sum(1 for m in moves if m["previous_date"] and (m["name"] not in names_of[T - H + m["previous_week"]] or m["shift"] != m["week"] - m["previous_week"]))
    rep.check("events of the plan year whose date a year earlier is wrong", wrong, 0)

    # ---- calendar effects: the regression, written again ------------------------------------
    print("Calendar effects and the weekly shape")
    doy = np.array([(first_day + dt.timedelta(days=7 * w + 3)).timetuple().tm_yday for w in range(T + H)], dtype=float)
    cols, shrunk, is_cal = [], [], []
    for k in range(1, R["model"]["shape"]["fourier"] + 1):
        for f in (np.sin, np.cos):
            cols.append(f(2 * np.pi * k * doy / 365.25)); shrunk.append(0.0); is_cal.append(False)
    for v in (snap, closed):
        cols.append(v); shrunk.append(0.0); is_cal.append(True)
    all_events = sorted({e for x in names_of for e in x} | {"NBAFinalsStart", "NBAFinalsEnd"})
    for name in all_events:
        cols.append(np.array([name in x for x in names_of], dtype=float)); shrunk.append(1.0); is_cal.append(True)
    for name in MAJOR:
        hits = [w for w, x in enumerate(names_of) if name in x]
        rel = np.full(T + H, 99)
        for w in range(T + H):
            nearest = min(hits, key=lambda hit: (abs(w - hit), hit))
            rel[w] = w - nearest
        for lead in R["model"]["shape"]["leads"]:
            cols.append((rel == lead).astype(float)); shrunk.append(1.0); is_cal.append(True)
    D, shrunk, is_cal = np.column_stack(cols), np.array(shrunk), np.array(is_cal)
    rep.check("columns of the calendar regression", D.shape[1], R["model"]["shape"]["columns"])
    ridge = R["model"]["shape"]["ridge"]
    rep.check("forecasts averaged into the plan line", " ".join(chosen), " ".join(R["model"]["shape"]["members"]))
    rep.check("the plan line is made of known forecasts, each once",
              "yes" if chosen and set(chosen) <= {"model", "copy", "season"} and len(set(chosen)) == len(chosen) else "no", "yes")

    def regression(series: np.ndarray, upto: int):
        """Ridge fit on the weeks before `upto`: log sales relative to the centred 52-week mean. Also the weeks used and their targets."""
        rows, target = [], []
        for t in range(26, upto - 26):
            centre = series[t - 26 : t + 26].mean()
            if series[t] > 0 and centre > 0:
                rows.append(t); target.append(math.log(series[t]) - math.log(centre))
        if len(rows) < R["model"]["shape"]["min_weeks"]:
            return None, rows, np.array(target)
        A = np.column_stack([np.ones(len(rows)), D[rows]])
        penalty = np.diag(np.r_[0.0, shrunk]) * ridge
        return np.linalg.solve(A.T @ A + penalty, A.T @ np.array(target)), rows, np.array(target)

    def effects(series: np.ndarray, upto: int):
        return regression(series, upto)[0]

    def season_of(beta, o: int):
        """Shares of the 52 weeks after `o` in their year by season curve and calendar alone; None without a regression."""
        if beta is None:
            return None
        height = np.exp(D[o : o + H] @ beta[1:])
        return height / height.sum()

    # the regression of every department on all weeks of the data: what hindsight would know (never used for a forecast)
    known = [effects(weekly[dept == j].sum(axis=0), T) for j in range(len(depts))]

    def change_of(beta, o: int) -> np.ndarray:
        if beta is None:
            return np.ones(H)
        effect = D[:, is_cal] @ beta[1:][is_cal]
        return np.exp(effect[o : o + H] - effect[o - H : o])

    LINES = ("model", "copy_plain", "copy", "season", "pair", "plan", "hindsight")

    def shaped(model: np.ndarray, o: int, members: np.ndarray):
        """Product forecasts whose department totals are the mean of the chosen forecasts the department has:
        the model's curve, last year's weeks on the new calendar, the season line of the regression.
        A department with none of the chosen ones keeps the model's curve."""
        out = np.full(model.shape, np.nan)
        lines = {name: np.zeros((len(depts), H)) for name in LINES} | {"change": np.ones((len(depts), H)), "count": [0] * len(depts)}
        full_year = members & (first <= o - H)
        for j in range(len(depts)):
            m = members & (dept == j)
            if not m.any():
                continue
            beta = effects(weekly[dept == j][:, :o].sum(axis=0), o)
            change = change_of(beta, o)
            old, young = m & full_year, m & ~full_year
            g = model[m].sum(axis=0)
            has = {"model": g}
            copy, plain, season, hindsight = g.copy(), g.copy(), g.copy(), g.copy()
            if old.any() and weekly[old, o - H : o].sum() > 0:
                last = weekly[old, o - H : o].sum(axis=0)
                copy = has["copy"] = last * change * model[old].sum() / (last * change).sum() + model[young].sum(axis=0)
                plain = last * model[old].sum() / last.sum() + model[young].sum(axis=0)
            shares = season_of(beta, o)
            if shares is not None and g.sum() > 0:
                season = has["season"] = g.sum() * shares
            averaged = [has[name] for name in ("model", "copy", "season") if name in chosen and name in has] or [g]
            if known[j] is not None and g.sum() > 0:
                hindsight = g.sum() * season_of(known[j], o)
            line = sum(averaged) / len(averaged)
            out[m] = model[m] * (line / g)
            for name, value in (("model", g), ("copy_plain", plain), ("copy", copy), ("season", season), ("pair", (g + copy) / 2),
                                ("plan", line), ("hindsight", hindsight), ("change", change)):
                lines[name][j] = value
            lines["count"][j] = len(averaged)
        return out, lines

    future, L = shaped(fc["future"], T, in_plan)
    for j, name in enumerate(depts):
        S = R["scopes"][name]
        rep.same(f"{name}: calendar change of the 52 plan weeks", L["change"][j], S["change"], tol=0.00006)
        rep.same(f"{name}: model line, copy of last year, season line and plan line",
                 np.r_[L["model"][j], L["copy"][j], L["season"][j], future[in_plan & (dept == j)].sum(axis=0)], S["model"] + S["copy"] + S["season"] + S["plan"], tol=0.051)
    rep.check("forecasts in the plan line of every department", str(L["count"]), str(R["model"]["shape"]["members_used"]))
    gaps = [abs(L[name][j].sum() / L["model"][j].sum() - 1) for name in ("copy", "season", "plan") for j in range(len(depts)) if L["count"][j]]
    rep.same("every line of the plan year keeps the model's yearly total (relative gap)", gaps, [0.0] * len(gaps), tol=1e-9)
    S = R["scopes"]["store"]
    rep.same("store: plan line", future[in_plan].sum(axis=0), S["plan"], tol=0.051)
    rep.same("store: model line, copy of last year and season line", np.r_[L["model"].sum(axis=0), L["copy"].sum(axis=0), L["season"].sum(axis=0)], S["model"] + S["copy"] + S["season"], tol=0.051 * len(depts))
    rep.same("store: last year's weeks of the planned products", weekly[in_plan, T - H :].sum(axis=0), S["last_year"])
    rep.same("store: weekly sales of the whole past", weekly.sum(axis=0), S["history"])
    last_w = np.array([weekly[comparable & (dept == j), T - H :].sum(axis=0) for j in range(len(depts))])
    rep.same("store: calendar change (departments weighted by last year's sales)", (last_w * L["change"]).sum(axis=0) / last_w.sum(axis=0), S["change"], tol=0.00006)
    rep.same("weekly plan of every product", np.where(in_plan[:, None], future, 0) * 100, P["weekly"], tol=0.51)
    test = [shaped(fc["test"][k], o, np.isfinite(fc["test"][k][:, 0])) for k, o in enumerate(origins)]
    train = [shaped(fc["train"][k], o, np.isfinite(fc["test"][k][:, 0]))[0] for k, o in enumerate(origins)]
    train_early = [shaped(fc["train_early"][k], o, np.isfinite(fc["train_early"][k][:, 0]))[0] for k, o in enumerate(early)]

    # ---- the order plan ---------------------------------------------------------------------
    print("Order plan")
    yearly = lambda x: np.round(x.sum(axis=1), 2)  # noqa: E731 - the published yearly forecast
    F = np.where(in_plan, yearly(np.where(in_plan[:, None], future, 0)), 0)
    B = weekly[:, T - H :].sum(axis=1)
    rep.same("yearly forecast of every product", F, P["forecast"], tol=0.011)
    rep.same("last year's units of every product", B, P["last_year"])
    F = np.array(P["forecast"])  # the plan rule is replayed from the published forecast
    Q = np.zeros(n)
    for i in range(n):
        if status[i] == 2:
            continue
        rounded = float(np.rint(F[i]))
        keep = status[i] == 0 and abs(rounded - B[i]) <= max(1.0, cfg["tolerance"] * B[i])
        Q[i] = B[i] if keep else rounded
    rep.same("plan quantity of every product", Q, P["plan"])
    direction = np.where(comparable, np.sign(Q - B), 0)

    # ---- segments -----------------------------------------------------------------------------
    print("Segments")
    revenue = (weekly[:, T - H :] * price[:, T - H :]).sum(axis=1)
    order = sorted(range(n), key=lambda i: -revenue[i])
    abc, before = np.full(n, 2), 0.0
    for i in order:
        if revenue[i] > 0:
            abc[i] = 0 if before / revenue.sum() < cfg["abc_cuts"][0] else 1 if before / revenue.sum() < cfg["abc_cuts"][1] else 2
        before += revenue[i]
    pattern = np.full(n, 4)
    for i in range(n):
        sizes = weekly[i, T - H :][weekly[i, T - H :] > 0]
        if len(sizes):
            adi, cv2 = H / len(sizes), (sizes.std() / sizes.mean()) ** 2
            pattern[i] = (0 if cv2 < cfg["cv2_cut"] else 1) if adi < cfg["adi_cut"] else (2 if cv2 < cfg["cv2_cut"] else 3)
    rep.check("ABC class of every product", "identical" if abc.tolist() == P["abc"] else "different", "identical")
    rep.check("demand pattern of every product", "identical" if pattern.tolist() == P["pattern"] else "different", "identical")
    rep.check("products of the plan in the segments", sum(c["n"] for c in R["segments"]["cells"]), int(in_plan.sum()))
    worst = max(abs(c["n"] - int((in_plan & (abc == c["abc"]) & (pattern == c["pattern"])).sum())) + abs(c["revenue_share"] - revenue[(abc == c["abc"]) & (pattern == c["pattern"])].sum() / revenue.sum())
                for c in R["segments"]["cells"])
    rep.check("largest gap in a segment's size or revenue share", worst, 0.0)

    # ---- spread of demand and the money ---------------------------------------------------------
    print("Spread of demand and money")

    def spread_of(folds: list[int]):
        f = np.concatenate([yearly(test[k][0][np.isfinite(test[k][0][:, 0])]) for k in folds])
        a = np.concatenate([weekly[np.isfinite(test[k][0][:, 0]), origins[k] : origins[k] + H].sum(axis=1) for k in folds])
        a, f = a[f > 0], f[f > 0]
        edges = np.unique(np.quantile(f, np.arange(1, 6) / 6))
        band = np.searchsorted(edges, f, side="right")
        probs = (np.arange(99) + 0.5) / 99
        q = np.array([np.quantile((a / f)[band == b], probs) if (band == b).sum() >= 30 else np.quantile(a / f, probs) for b in range(len(edges) + 1)])
        bias = [float(a[band == b].sum() / f[band == b].sum()) if (band == b).sum() >= 30 else float(a.sum() / f.sum()) for b in range(len(edges) + 1)]
        return edges, q, bias, np.bincount(band, minlength=len(edges) + 1)

    def expected(order_q, forecast, edges, q):
        ratio = q[np.searchsorted(edges, forecast, side="right")]
        return np.minimum(order_q[:, None], forecast[:, None] * ratio).mean(axis=1)

    edges, q, bias, counts = spread_of(list(range(len(origins))))
    rep.same("bands of the forecast size: edges", edges, R["spread"]["edges"], tol=1e-9)
    rep.check("bands: tested product-years per band", "identical" if counts.tolist() == R["spread"]["counts"] else "different", "identical")
    rep.same("bands: 10% and 90% quantile and mean ratio sales / forecast", np.r_[q[:, 9], q[:, 89], bias], R["spread"]["low"] + R["spread"]["high"] + R["spread"]["bias"], tol=1e-9)
    c = np.flatnonzero(comparable)
    gained, avoided = np.zeros(n), np.zeros(n)
    gained[c] = expected(Q[c], F[c], edges, q) - expected(B[c], F[c], edges, q)
    avoided[c] = (B[c] - Q[c]) + gained[c]
    rep.same("expected units gained of every product", gained, P["gained"], tol=0.00006)
    rep.same("expected stock avoided of every product", avoided, P["avoided"], tol=0.00006)
    ratio = q[np.searchsorted(edges, F, side="right")]
    rep.same("80% range of every planned product", np.where(in_plan[:, None], np.c_[F * ratio[:, 9], F * ratio[:, 89]], 0), np.c_[P["low"], P["high"]], tol=0.51)
    margin, shelf = cfg["margin"], np.array(P["price"])
    saving = np.array(P["avoided"]) * shelf * (1 - margin)  # money is built from the published units, as in the app
    profit = np.array(P["gained"]) * shelf * margin
    tot = R["totals"]
    for key, sel in (("less", direction < 0), ("more", direction > 0)):
        rep.check(f"order {key}: products", int(sel.sum()), tot[key]["n"])
        rep.check(f"order {key}: units against last year", float((Q - B)[sel].sum()), tot[key]["units"])
        rep.check(f"order {key}: unsold stock avoided, USD", float(saving[sel].sum()), tot[key]["saving"])
        rep.check(f"order {key}: margin, USD", float(profit[sel].sum()), tot[key]["profit"])
    rep.check("no change: products", int((comparable & (direction == 0)).sum()), tot["same"]["n"])
    rep.check("plan units", float(Q.sum()), tot["plan_units"])
    rep.check("plan value at shelf prices", float((Q * shelf).sum()), tot["plan_value"])
    worst = 0.0
    for scope, sel in [(R["scopes"][name]["totals"], dept == j) for j, name in enumerate(depts)] + [(cell, (abc == cell["abc"]) & (pattern == cell["pattern"])) for cell in R["segments"]["cells"]]:
        worst = max(worst, abs(scope["less"]["saving"] - saving[sel & (direction < 0)].sum()), abs(scope["more"]["profit"] - profit[sel & (direction > 0)].sum()),
                    abs(scope["less"]["n"] - (sel & (direction < 0)).sum()), abs(scope["more"]["n"] - (sel & (direction > 0)).sum()), abs(scope["plan_units"] - Q[sel].sum()))
    rep.check("largest gap in the totals of a department or a segment", worst, 0.0, tol=1e-6)

    # ---- the plan by calendar month ------------------------------------------------------------------
    print("The plan by month")

    def calendar_months(start: dt.date):
        """The calendar months of the 52 weeks from `start`, and how many days of every week fall in each."""
        keys, table = [], []
        for w in range(H):
            for k in range(7):
                day_ = start + dt.timedelta(days=7 * w + k)
                key = f"{day_.year}-{day_.month:02d}"
                if key not in keys:
                    keys.append(key)
                    table.append([0] * H)
                table[keys.index(key)][w] += 1
        return keys, table

    month_keys, days = calendar_months(plan_start)

    def by_month(total: int, shape: list[int]) -> list[int]:
        """Whole units per month that add up to `total`: the whole parts first, then the largest remainders."""
        share = [sum(d_ * v for d_, v in zip(row, shape)) for row in days]
        whole = 7 * sum(shape)
        if whole == 0:  # no weekly shape: by the number of days
            share, whole = [sum(row) for row in days], 7 * H
        base = [total * v // whole for v in share]
        rest = [total * v % whole for v in share]
        for m in sorted(range(len(days)), key=lambda m: (-rest[m], m))[: total - sum(base)]:
            base[m] += 1
        return base

    # the shape of a product is its published weekly plan (hundredths of a unit); last year's weeks come from the raw file
    plan_m = [by_month(int(q_), [int(v) for v in row]) for q_, row in zip(Q, P["weekly"])]
    last_m = [by_month(int(b_), [int(v) for v in row]) for b_, row in zip(B, weekly[:, T - H : T])]
    rep.check("months of the plan year", " ".join(month_keys), " ".join(m["key"] for m in R["data"]["months"]))
    rep.check("days of the plan year in each month", str([sum(row) for row in days]), str([m["days"] for m in R["data"]["months"]]))
    rep.check("days of every plan week in every month", "identical" if days == R["calendar"]["month_days"] else "different", "identical")
    rep.check("plan of every product in every month", "identical" if plan_m == P["plan_months"] else "different", "identical")
    rep.check("units sold a year earlier, every product in every month", "identical" if last_m == P["last_months"] else "different", "identical")
    adds_up = all(sum(a) == p_ and sum(b) == l_ for a, b, p_, l_ in zip(P["plan_months"], P["last_months"], P["plan"], P["last_year"]))
    rep.check("months of every product add up to its yearly plan and to its last year", "yes" if adds_up else "no", "yes")
    rep.check("plan units of all months", float(sum(map(sum, plan_m))), tot["plan_units"])

    # ---- accuracy ---------------------------------------------------------------------------------
    print("Accuracy")
    A, Ft, Fg, Bl, full = [], [], [], [], []
    Am, Fm, Gm, Bm, fullm, month_store = [], [], [], [], [], []
    store = {"mape": [], "seen": [], "year": [], "spread": [], "ratios": [[] for _ in range(4)], "r2": [], "seen_r2": []}
    line_err = {name: [] for name in LINES}  # per test: (mean weekly error, R2) of every line of the shape, summed over the departments
    dept_r2 = [[] for _ in depts]

    def to_months(values: np.ndarray, o: int) -> np.ndarray:
        """Weekly values of the year from week `o` laid out over its calendar months: a week counts by its days in the month."""
        table = np.array(calendar_months(first_day + dt.timedelta(days=7 * o))[1], dtype=float)
        return values @ (table.T / 7)

    for k, o in enumerate(origins):
        ok = np.isfinite(test[k][0][:, 0])
        a = weekly[ok, o : o + H].sum(axis=1)
        A.append(a); Ft.append(yearly(test[k][0][ok])); Fg.append(yearly(train[k][ok])); Bl.append(weekly[ok, o - H : o].sum(axis=1)); full.append(first[ok] <= o - H)
        fold = R["model"]["products"]["year"]["folds"][k]
        rep.check(f"test {k + 1} (plan from week {o + 1}): R2 of the yearly quantity per product", r2(a, Ft[-1]), fold["r2"])
        aw, fw, gw = weekly[ok, o : o + H].sum(axis=0), test[k][0][ok].sum(axis=0), train[k][ok].sum(axis=0)
        store["mape"].append(mape(aw, fw)); store["seen"].append(mape(aw, gw)); store["year"].append(abs(fw.sum() / aw.sum() - 1))
        store["r2"].append(r2(aw, fw)); store["seen_r2"].append(r2(aw, gw))
        store["spread"].append(math.sqrt(sum((v - aw.mean()) ** 2 for v in aw) / len(aw)) / aw.mean())
        for name in LINES:
            line_err[name].append((mape(aw, test[k][1][name].sum(axis=0)), r2(aw, test[k][1][name].sum(axis=0))))
        for quarter in range(4):
            store["ratios"][quarter].extend((aw / fw)[13 * quarter : 13 * quarter + 13])
        for j in range(len(depts)):
            mine = ok & (dept == j)
            dept_r2[j].append(r2(weekly[mine, o : o + H].sum(axis=0), test[k][0][mine].sum(axis=0)))
        # the same year by calendar month, as the purchase list lays out the plan
        am, fm = to_months(weekly[ok, o : o + H], o), to_months(test[k][0][ok], o)
        Am.append(am.ravel()); Fm.append(fm.ravel()); Gm.append(to_months(train[k][ok], o).ravel()); Bm.append(to_months(weekly[ok, o - H : o], o).ravel())
        fullm.append(np.repeat(first[ok] <= o - H, am.shape[1]))
        month_store.append(mape(am.sum(axis=0), fm.sum(axis=0)))
    # the final model on every year of the past: the earlier start weeks, which no fold tests, and the fold start weeks
    A_all, G_all, seen_mape, seen_year, seen_fit = list(A), list(Fg), list(store["seen"]), [], list(store["seen_r2"])
    for k, o in enumerate(origins):
        ok = np.isfinite(test[k][0][:, 0])
        seen_year.append(abs(train[k][ok].sum() / weekly[ok, o : o + H].sum() - 1))
    Am_all, Gm_all = list(Am), list(Gm)
    for k, o in enumerate(early):
        ok = np.isfinite(train_early[k][:, 0])
        A_all.append(weekly[ok, o : o + H].sum(axis=1)); G_all.append(yearly(train_early[k][ok]))
        aw, gw = weekly[ok, o : o + H].sum(axis=0), train_early[k][ok].sum(axis=0)
        seen_mape.append(mape(aw, gw)); seen_year.append(abs(gw.sum() / aw.sum() - 1)); seen_fit.append(r2(aw, gw))
        Am_all.append(to_months(weekly[ok, o : o + H], o).ravel()); Gm_all.append(to_months(train_early[k][ok], o).ravel())
    A_all, G_all = np.concatenate(A_all), np.concatenate(G_all)
    Am_all, Gm_all = np.concatenate(Am_all), np.concatenate(Gm_all)
    Am, Fm, Gm, Bm, fullm = (np.concatenate(v) for v in (Am, Fm, Gm, Bm, fullm))
    A, Ft, Fg, Bl, full = (np.concatenate(v) for v in (A, Ft, Fg, Bl, full))
    year = R["model"]["products"]["year"]
    rep.check("yearly quantity per product, R2, training on the whole past", r2(A_all, G_all), year["train_all"]["r2"])
    rep.check("yearly quantity per product, weighted error, training on the whole past", wape(A_all, G_all), year["train_all"]["wape"])
    rep.check("product-years the final model planned on the whole past", len(A_all), year["train_all"]["n"])
    rep.check("weekly store sales, mean error, training on the whole past", float(np.mean(seen_mape)), R["scopes"]["store"]["accuracy"]["train_all"]["mape"])
    rep.check("yearly store sales, error, training on the whole past", float(np.mean(seen_year)), R["scopes"]["store"]["accuracy"]["train_all"]["year_error"])
    rep.check("weekly store sales, R2 within the year, training on the whole past", float(np.mean(seen_fit)), R["scopes"]["store"]["accuracy"]["train_all"]["r2"])
    rep.check("yearly quantity per product, R2, test", r2(A, Ft), year["test"]["r2"])
    rep.check("yearly quantity per product, R2, training", r2(A, Fg), year["train"]["r2"])
    rep.check("yearly quantity per product, weighted error, test", wape(A, Ft), year["test"]["wape"])
    rep.check("yearly quantity per product, weighted error, training", wape(A, Fg), year["train"]["wape"])
    rep.check("tested product-years", len(A), year["test"]["n"])
    rep.check("products with a full year: R2 of the model", r2(A[full], Ft[full]), year["comparable"]["model_r2"])
    rep.check("products with a full year: R2 of ordering as last year", r2(A[full], Bl[full]), year["comparable"]["last_year_r2"])
    rep.check("products with a full year: error of the model", wape(A[full], Ft[full]), year["comparable"]["model_wape"])
    rep.check("products with a full year: error of ordering as last year", wape(A[full], Bl[full]), year["comparable"]["last_year_wape"])

    def against(actual, forecast, reference) -> float:
        """The share of the squared error of a reference forecast that the forecast removes."""
        return 1 - float(((actual - forecast) ** 2).sum()) / float(((actual - reference) ** 2).sum())

    rep.check("products with a full year: R2 of the plan against ordering as last year", against(A[full], Ft[full], Bl[full]), year["comparable"]["r2_against_last_year"])
    month = R["model"]["products"]["month"]
    rep.check("tested product-months", len(Am), month["test"]["n"])
    rep.check("monthly quantity per product, R2, test", r2(Am, Fm), month["test"]["r2"])
    rep.check("monthly quantity per product, weighted error, test", wape(Am, Fm), month["test"]["wape"])
    rep.check("monthly quantity per product, R2, training on the test years", r2(Am, Gm), month["train"]["r2"])
    rep.check("monthly quantity per product, weighted error, training on the test years", wape(Am, Gm), month["train"]["wape"])
    rep.check("product-months the final model planned on the whole past", len(Am_all), month["train_all"]["n"])
    rep.check("monthly quantity per product, R2, training on the whole past", r2(Am_all, Gm_all), month["train_all"]["r2"])
    rep.check("monthly quantity per product, weighted error, training on the whole past", wape(Am_all, Gm_all), month["train_all"]["wape"])
    rep.check("product-months of products with a full year", int(fullm.sum()), month["comparable"]["n"])
    rep.check("months, products with a full year: R2 of the model", r2(Am[fullm], Fm[fullm]), month["comparable"]["model_r2"])
    rep.check("months, products with a full year: R2 of the same months a year earlier", r2(Am[fullm], Bm[fullm]), month["comparable"]["last_year_r2"])
    rep.check("months, products with a full year: error of the model", wape(Am[fullm], Fm[fullm]), month["comparable"]["model_wape"])
    rep.check("months, products with a full year: error of the same months a year earlier", wape(Am[fullm], Bm[fullm]), month["comparable"]["last_year_wape"])
    rep.check("months, products with a full year: R2 of the plan against the same months a year earlier", against(Am[fullm], Fm[fullm], Bm[fullm]), month["comparable"]["r2_against_last_year"])
    rep.check("monthly store sales, mean error, test", float(np.mean(month_store)), month["store"]["mape"])
    rep.same("monthly store sales, smallest and largest error of a test", [min(month_store), max(month_store)], month["store"]["mape_range"], tol=1e-9)
    acc = R["scopes"]["store"]["accuracy"]
    rep.check("weekly store sales, mean error, test", float(np.mean(store["mape"])), acc["test"]["mape"])
    rep.check("weekly store sales, mean error, training", float(np.mean(store["seen"])), acc["train"]["mape"])
    rep.check("yearly store sales, error, test", float(np.mean(store["year"])), acc["test"]["year_error"])
    rep.check("weekly store sales, spread of the weeks around their yearly mean", float(np.mean(store["spread"])), acc["test"]["spread"])
    rep.check("weekly store sales, R2 within the tested year, test", float(np.mean(store["r2"])), acc["test"]["r2"])
    rep.same("weekly store sales, smallest and largest R2 of a test", [min(store["r2"]), max(store["r2"])], acc["test"]["r2_range"], tol=1e-9)
    rep.check("weekly store sales, R2 within the tested year, training on the test years", float(np.mean(store["seen_r2"])), acc["train"]["r2"])
    rep.same("weekly sales of every department, R2 within the tested year, test", [float(np.mean(v)) for v in dept_r2],
             [R["scopes"][name]["accuracy"]["test"]["r2"] for name in depts], tol=1e-9)
    # the lines of the weekly shape on the store's tested weeks: each forecast alone, the mean of two, the mean of three, hindsight
    cmp_ = R["model"]["shape"]["comparison"]
    said = {"model": "the model alone", "copy_plain": "last year on the old calendar", "copy": "last year on the new calendar", "season": "the season line",
            "pair": "the mean of the model and the copy", "plan": "the plan line, the mean of the three", "hindsight": "the season line of hindsight"}
    for name in LINES:
        errs, fits = [e for e, _ in line_err[name]], [f for _, f in line_err[name]]
        rep.check(f"weekly store sales, {said[name]}: mean error", float(np.mean(errs)), cmp_[name]["mape"])
        rep.check(f"weekly store sales, {said[name]}: R2", float(np.mean(fits)), cmp_[name]["r2"])
        rep.same(f"weekly store sales, {said[name]}: error and R2 of every test", errs + fits, cmp_[name]["mape_folds"] + cmp_[name]["r2_folds"], tol=1e-9)
    rep.same("the plan line of the comparison is the forecast of the tests", [f for _, f in line_err["plan"]], store["r2"], tol=1e-12)
    # how the make-up of the plan line was chosen: the older half of the tests; the later half and the last test show its worth
    half, choice = len(origins) // 2, cmp_["choice"]
    rep.check("tests the choice was made on (start weeks)", str(origins[:half]), str(choice["origins"]))
    for key, name in (("before", "pair"), ("after", "plan"), ("hindsight", "hindsight")):
        fits = [f for _, f in line_err[name]]
        rep.same(f"choice, {said[name]}: R2 on the tests of the choice, on the later tests, on the last test",
                 [float(np.mean(fits[:half])), float(np.mean(fits[half:])), fits[-1]], [choice[key][part] for part in ("chosen", "confirmed", "last")], tol=1e-9)
    rep.check("the last test shares no week with the tests of the choice", "yes" if origins[-1] >= origins[half - 1] + H else "no", "yes")
    # what season and calendar leave unexplained in the store's weeks, with the regression fitted to all of them
    beta, rows, target = regression(weekly.sum(axis=0), T)
    left = target - beta[0] - D[rows] @ beta[1:]
    deviation = dict(zip(rows, left - left.mean()))
    total = sum(v * v for v in deviation.values())
    memory = R["model"]["shape"]["residual"]
    rep.check("store weeks the season regression is judged on", len(rows), memory["weeks"])
    rep.check("store weeks: R2 of season and calendar fitted to the whole past", 1 - float((left**2).sum() / ((target - target.mean()) ** 2).sum()), memory["r2"])
    lags = sorted(int(lag) for lag in memory["autocorrelation"])
    rep.same(f"what is left: correlation with the week {lags} weeks earlier",
             [sum(v * deviation[t - lag] for t, v in deviation.items() if t - lag in deviation) / total for lag in lags],
             [memory["autocorrelation"][str(lag)] for lag in lags], tol=1e-9)
    band = [[float(np.quantile(r, 0.1)), float(np.quantile(r, 0.9))] for r in store["ratios"]]
    rep.same("band of the weekly plan line: quantiles per quarter of the horizon", band, acc["band"], tol=1e-9)
    plan_line = future[in_plan].sum(axis=0)
    rep.same("band drawn around the store's plan", np.r_[[plan_line[w] * band[w // 13][0] for w in range(H)], [plan_line[w] * band[w // 13][1] for w in range(H)]], S["low"] + S["high"], tol=0.051)
    for b in S["backtest"]:
        k = origins.index(b["origin"])
        ok = np.isfinite(test[k][0][:, 0])
        rep.same(f"back-test drawn for the year from week {b['origin'] + 1}: sales and forecast", np.r_[weekly[ok, b["origin"] : b["origin"] + H].sum(axis=0), test[k][0][ok].sum(axis=0)], b["actual"] + b["forecast"], tol=0.051)

    # ---- the final model against the whole past ------------------------------------------------------
    print("The final model on the whole past")
    fitted = fc["fitted"]
    seen = np.isfinite(fitted)
    start = int(np.flatnonzero(seen.any(axis=0))[0])
    facts = R["model"]["training"]
    rep.check("weeks the final model learned from", T, facts["weeks"])
    rep.check("first week with a fitted value (weeks of history the model starts from)", start, facts["first_origin"])
    forecast_then = np.array([planned(o) for o in range(start, T)]).T  # products x start weeks
    rep.check("fitted values exist exactly for the products forecast in that week", "yes" if (seen[:, start:] == forecast_then).all() else "no", "yes")
    rep.check("training rows one week ahead: one per fitted value", int(seen.sum()), facts["rows_near"])
    rep.check("training rows possible (product, start week, every week ahead with known sales)",
              int(sum(int(forecast_then[:, o - start].sum()) * min(H, T - o) for o in range(start, T))), facts["rows_possible"])
    rep.check("training rows of the final model", int(fc["rows_final"]), facts["rows"])
    rep.check("training rows further ahead", int(fc["rows_final"]) - int(seen.sum()), facts["rows_far"])
    for name, members in [("store", np.ones(n, dtype=bool))] + [(d_, dept == j) for j, d_ in enumerate(depts)]:
        both = seen & members[:, None]
        line = np.where(both, fitted, 0.0).sum(axis=0)[start:]
        sold = np.where(both, weekly, 0.0).sum(axis=0)[start:]
        fit = R["scopes"][name]["fit"]
        rep.same(f"{name}: the model's line and the sales of the same products over {T - start} weeks", np.r_[line, sold], fit["model"] + fit["actual"], tol=0.051)
        rep.check(f"{name}: R2 of the fit", r2(sold, line), fit["r2"])
        rep.check(f"{name}: mean weekly error of the fit", mape(sold[sold > 0], line[sold > 0]), fit["mape"])
        rep.check(f"{name}: share of the sales made by the fitted products", float(sold.sum() / weekly[members][:, start:].sum()), fit["covered"])
    week_fit = R["model"]["products"]["week"]["fit"]
    rep.check("fitted values per product and week: R2", r2(weekly[seen], fitted[seen]), week_fit["r2"])

    # ---- the check of the money on the folds -------------------------------------------------------
    print("Money on the test folds")
    sums = {key: 0.0 for key in ("excess_last", "excess_plan", "missed_last", "missed_plan")}
    money = {key: [0.0, 0.0] for key in ("less_saving", "more_profit", "less_profit", "more_saving")}
    checked = 0
    for k, o in enumerate(origins):
        ok = np.isfinite(test[k][0][:, 0]) & (first <= o - H)
        demand, last, f = weekly[ok, o : o + H].sum(axis=1), weekly[ok, o - H : o].sum(axis=1), yearly(test[k][0][ok])
        rounded = np.rint(f)
        plan_q = np.where(np.abs(rounded - last) <= np.maximum(1.0, cfg["tolerance"] * last), last, rounded)
        sums["excess_last"] += np.maximum(last - demand, 0).sum(); sums["excess_plan"] += np.maximum(plan_q - demand, 0).sum()
        sums["missed_last"] += np.maximum(demand - last, 0).sum(); sums["missed_plan"] += np.maximum(demand - plan_q, 0).sum()
        earlier = [j for j, oj in enumerate(origins) if oj + H <= o]
        if not earlier:
            continue
        checked += 1
        e, qq, _, _ = spread_of(earlier)
        p = price[ok, o - 1]
        g_real = np.minimum(plan_q, demand) - np.minimum(last, demand)
        g_exp = expected(plan_q, f, e, qq) - expected(last, f, e, qq)
        less, more = plan_q < last, plan_q > last
        for key, sel, kind in (("less_saving", less, "s"), ("more_profit", more, "p"), ("less_profit", less, "p"), ("more_saving", more, "s")):
            for slot, g in ((0, g_exp), (1, g_real)):
                units = g if kind == "p" else (last - plan_q) + g
                money[key][slot] += float((units[sel] * p[sel] * (margin if kind == "p" else 1 - margin)).sum())
    summary = R["money_check"]["summary"]
    rep.check("tests with a spread known before the plan", checked, summary["folds_checked"])
    rep.check("unsold stock cut against ordering as last year", 1 - sums["excess_plan"] / sums["excess_last"], summary["excess_cut"])
    rep.check("lost sales cut against ordering as last year", 1 - sums["missed_plan"] / sums["missed_last"], summary["missed_cut"])
    for key in money:
        rep.check(f"{key}: expected", money[key][0], summary[f"{key}_expected"], tol=1e-7)
        rep.check(f"{key}: realised", money[key][1], summary[f"{key}_realised"], tol=1e-7)

    # ---- the macro-economic variables, written again ---------------------------------------------
    macro = R["model"].get("macro")
    if macro:
        print("Macro-economic variables")
        folder = Path(__file__).resolve().parent.parent / "src" / "magazyn" / "assets" / "macro"
        monthly = {}
        for entry in macro["series"]:
            data = (folder / f"{entry['id']}.csv").read_bytes()
            rep.check(f"macro: checksum of {entry['id']}.csv", hashlib.sha256(data).hexdigest(), entry["sha256"])
            frame = pd.read_csv(io.BytesIO(data), parse_dates=["observation_date"])
            monthly[entry["id"]] = pd.Series(frame[entry["id"]].to_numpy(dtype=float), index=frame["observation_date"].dt.to_period("M"))
        rate, prices, fuel = monthly["UNRATENSA"], monthly["CPIAUCNS"], monthly["GASREGM"]
        variables = pd.DataFrame({
            "macro_unemployment_yoy": rate.rolling(3).mean() - rate.rolling(3).mean().shift(12),
            "macro_inflation_yoy": prices / prices.shift(12) - 1,
            "macro_fuel_yoy": np.log(fuel / fuel.shift(12)),
            "macro_fuel_quarter": np.log(fuel.rolling(3).mean() / fuel.rolling(3).mean().shift(3)),
        })
        rep.check("macro: the variables, in order", " ".join(variables.columns), " ".join(macro["names"]))
        lag = 2  # a month's value is used from the first day of the second month after it
        rep.check("macro: months between a value and its first use", lag, macro["lag_months"])

        def published_by(o: int) -> pd.Period:
            """The last month whose value was out on the day a plan is drawn after o weeks."""
            return pd.Period(first_day + dt.timedelta(days=7 * o), freq="M") - lag

        for name, o, theirs in [("the plan", T, macro["plan"])] + [(f"test from week {o + 1}", o, macro["tests"][k]) for k, o in enumerate(origins)]:
            rep.check(f"macro, {name}: day", str(first_day + dt.timedelta(days=7 * o)), theirs["day"])
            rep.check(f"macro, {name}: last month published", str(published_by(o)), theirs["latest_month"])
            rep.same(f"macro, {name}: the variables", variables.loc[published_by(o)].to_numpy(), theirs["values"], tol=1e-12)
        learned = np.vstack([variables.loc[published_by(o)].to_numpy() for o in range(cfg["model"]["first_origin"], T)])
        rep.same("macro: lowest values the final model learned from", learned.min(axis=0), macro["training"]["low"], tol=1e-12)
        rep.same("macro: highest values the final model learned from", learned.max(axis=0), macro["training"]["high"], tol=1e-12)
    rep.check("macro-economic series are published exactly when the calibration reads them",
              "yes" if bool(macro) == ("macro" in cfg["model"]["groups"]) else "no", "yes")

    # ---- the record of the calibration, as the workbench shows it ---------------------------
    record = None
    if record_path is not None:
        print("Record of the calibration")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        cal, acc = R["meta"]["calibration"], record["accuracy"]
        year, month, store = R["model"]["products"]["year"], R["model"]["products"]["month"], R["scopes"]["store"]
        code = f"learner={cfg['model']['learner']};groups={','.join(cfg['model']['groups'])};line={','.join(chosen)}"
        rep.check("record: settings as one line", code, record["code"])
        rep.check("record: the same settings in plan.json", cal["code"], record["code"])
        rep.check("record: name of the calibration", cal["id"], record["id"])
        rep.check("record: written for this run", R["meta"]["generated"], record["generated"])
        rep.check("record: algorithm, groups and line", " ".join([record["learner"], *record["groups"], *record["line"]]),
                  " ".join([cfg["model"]["learner"], *cfg["model"]["groups"], *chosen]))
        described = ("level", "assortment", "season", "climate", "events", "calendar", "macro")  # the groups the client app has words for
        blocked = [name for name, differs in (("learner", cfg["model"]["learner"] != "boosting_poisson"),
                                              ("line", chosen != ["model", "copy", "season"]),
                                              ("variables", any(g not in described for g in cfg["model"]["groups"]))) if differs]
        rep.check("record: what keeps it out of the client app", " ".join(blocked), " ".join(record["blocked"]))
        rep.check("record: the same in plan.json", " ".join(cal["blocked"]), " ".join(record["blocked"]))
        rep.check("record: variables", sum(R["model"]["feature_groups"].values()), record["model"]["features"])
        rep.check("record: groups of variables", " ".join(R["model"]["feature_groups"]), " ".join(record["groups"]))
        rep.check("record: macro-economic series and their values", json.dumps(macro, sort_keys=True), json.dumps(record["model"].get("macro"), sort_keys=True))
        rep.check("record: tests", len(R["model"]["folds"]), len(record["tests"]["folds"]))
        half = len(R["model"]["folds"]) // 2
        rep.check("record: tests that decide between approaches", half, record["tests"]["choice_folds"])
        for key, source, name in (("year_r2", year["folds"], "year"), ("week_r2", store["accuracy"]["folds"], "week")):
            values = [fold["r2"] for fold in source]
            rep.same(f"record: R2 of every test ({name})", values, [fold[key] for fold in record["tests"]["folds"]])
            rep.check(f"record: {name}, mean R2 of the tests that decide", float(np.mean(values[:half])), acc[name]["choice"]["chosen"])
            rep.check(f"record: {name}, mean R2 of the later tests", float(np.mean(values[half:])), acc[name]["choice"]["confirmed"])
            rep.check(f"record: {name}, R2 of the last test", values[-1], acc[name]["choice"]["last"])
        for name, mine, theirs in (
            ("year, test R2", year["test"]["r2"], acc["year"]["test_r2"]), ("year, training R2", year["train_all"]["r2"], acc["year"]["train_r2"]),
            ("year, test WAPE", year["test"]["wape"], acc["year"]["test_wape"]), ("year, training WAPE", year["train_all"]["wape"], acc["year"]["train_wape"]),
            ("year, R2 of ordering as last year", year["comparable"]["last_year_r2"], acc["year"]["last_year_r2"]),
            ("year, R2 against last year", year["comparable"]["r2_against_last_year"], acc["year"]["against_last_year"]),
            ("month, test R2", month["test"]["r2"], acc["month"]["test_r2"]), ("month, training R2", month["train_all"]["r2"], acc["month"]["train_r2"]),
            ("month, R2 against last year", month["comparable"]["r2_against_last_year"], acc["month"]["against_last_year"]),
            ("week, test R2", store["accuracy"]["test"]["r2"], acc["week"]["test_r2"]), ("week, training R2", store["accuracy"]["train_all"]["r2"], acc["week"]["train_r2"]),
            ("week, test MAPE", store["accuracy"]["test"]["mape"], acc["week"]["test_mape"]), ("week, R2 of the fit", store["fit"]["r2"], acc["week"]["fit_r2"]),
            ("store, error of the yearly total on the tests", store["accuracy"]["test"]["year_error"], acc["week"]["test_year_error"]),
            ("store, error of the yearly total in training", store["accuracy"]["train_all"]["year_error"], acc["week"]["train_year_error"]),
            ("week, R2 of hindsight", R["model"]["shape"]["comparison"]["hindsight"]["r2"], acc["week"]["hindsight_r2"]),
            ("plan, units", R["totals"]["plan_units"], record["plan"]["units"]), ("plan, value", R["totals"]["plan_value"], record["plan"]["value"]),
            ("plan, products ordered less", R["totals"]["less"]["n"], record["plan"]["less"]), ("plan, products ordered more", R["totals"]["more"]["n"], record["plan"]["more"]),
            ("training rows", R["model"]["training"]["rows"], record["model"]["rows"]),
            ("weeks changed by the bound in the tests", R["model"]["guard"]["test"]["weeks"], record["model"]["guard"]["test_weeks"]),
        ):
            rep.check(f"record: {name}", mine, theirs)

    print(f"\n{rep.n} comparisons, {len(rep.failed)} differences")
    if rep.failed:
        print("DIFFERENCES:")
        for name in rep.failed:
            print("  " + name)
        return False
    if record is not None:  # the stamp: this record is an extract of results that a second implementation reproduced
        record["checks"]["verify_plan"] = {"comparisons": rep.n, "differences": 0}
        record_path.write_text(json.dumps(record, ensure_ascii=False, allow_nan=False, indent=1) + "\n", encoding="utf-8")
        print(f"Stamped {record_path}")
    print("ALL CHECKS PASSED")
    return True


if __name__ == "__main__":
    args, options = [], {}
    argv = sys.argv[1:]
    while argv:
        arg = argv.pop(0)
        if arg in ("--cache", "--record") and argv:
            options[arg] = Path(argv.pop(0))
        elif arg.startswith("--"):
            sys.exit(__doc__)
        else:
            args.append(arg)
    if len(args) != 2:
        sys.exit(__doc__)
    sys.exit(0 if main(Path(args[0]), Path(args[1]), options.get("--cache"), options.get("--record")) else 1)
