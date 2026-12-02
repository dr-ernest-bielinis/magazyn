"""Independent recomputation of the numbers the app shows, from the raw M5 files.

    python checks/verify_plan.py <M5 folder or zip> <results folder>

Uses numpy and pandas only, no function of the `magazyn` package. Inputs: the
raw CSV files and the cached model forecasts (results/cache/plan_*.npz). What
lies between them and the app is written again here, in its own words:

    weekly sales            daily file -> Walmart weeks, store filter, shelf prices
    who is in the plan      weeks since the first sale, sales in the last 52 weeks
    bound on forecasts      no weekly forecast above a multiple of the product's highest week so far
    calendar                SNAP days, closed days and events of every week against the calendar file
    calendar effects        the ridge regression per department and the change of the plan year's calendar
    weekly shape            last year's weeks on the new calendar, averaged with the model, products scaled
    order plan              yearly sums, rounding rule, tolerance, segments (ABC and demand pattern)
    spread of demand        ratio actual / forecast on the test folds, by forecast size
    money                   expected units gained and stock avoided, margin, totals; the check on the folds
    accuracy                R2 and errors of the yearly quantity per product, weekly and yearly store sales,
                            on the test folds and, for the final model, on every year of the past
    the fit                 the final model's one-week-ahead values against the sales of the whole past,
                            and the count of its training rows

Every recomputed number is compared with results/plan.json; the script prints
each comparison and ends with ALL CHECKS PASSED or the list of differences.
What it cannot recompute is the model itself: its forecasts are taken from the
cache as they are (the test suite covers the model: no look-ahead, same result
on a second run).
"""

from __future__ import annotations

import datetime as dt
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


def main(m5: Path, res_dir: Path) -> bool:
    R = json.loads((res_dir / "plan.json").read_text(encoding="utf-8"))
    cfg, P = R["meta"]["config"], R["products"]
    caches = sorted((res_dir / "cache").glob("plan_*.npz"), key=lambda p: p.stat().st_mtime)
    if not caches:
        sys.exit(f"no cached forecasts in {res_dir / 'cache'}; run `magazyn plan` first")
    with np.load(caches[-1]) as archive:  # read every array once; the archive itself decompresses on each access
        fc = {key: archive[key] for key in archive.files}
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
    ridge, weight = R["model"]["shape"]["ridge"], R["model"]["shape"]["weight"]

    def effects(series: np.ndarray, upto: int):
        """Ridge fit on the weeks before `upto`: log sales relative to the centred 52-week mean."""
        rows, target = [], []
        for t in range(26, upto - 26):
            centre = series[t - 26 : t + 26].mean()
            if series[t] > 0 and centre > 0:
                rows.append(t); target.append(math.log(series[t]) - math.log(centre))
        if len(rows) < R["model"]["shape"]["min_weeks"]:
            return None
        A = np.column_stack([np.ones(len(rows)), D[rows]])
        penalty = np.diag(np.r_[0.0, shrunk]) * ridge
        return np.linalg.solve(A.T @ A + penalty, A.T @ np.array(target))

    def change_of(beta, o: int) -> np.ndarray:
        if beta is None:
            return np.ones(H)
        effect = D[:, is_cal] @ beta[1:][is_cal]
        return np.exp(effect[o : o + H] - effect[o - H : o])

    def shaped(model: np.ndarray, o: int, members: np.ndarray):
        """Product forecasts whose department totals are the mean of the model and of last year on the new calendar."""
        out = np.full(model.shape, np.nan)
        lines = {"model": np.zeros((len(depts), H)), "copy": np.zeros((len(depts), H)), "plain": np.zeros((len(depts), H)), "change": np.ones((len(depts), H))}
        full_year = members & (first <= o - H)
        for j in range(len(depts)):
            m = members & (dept == j)
            if not m.any():
                continue
            change = change_of(effects(weekly[dept == j][:, :o].sum(axis=0), o), o)
            old, young = m & full_year, m & ~full_year
            g = model[m].sum(axis=0)
            copy, plain = g.copy(), g.copy()
            if old.any() and weekly[old, o - H : o].sum() > 0:
                last = weekly[old, o - H : o].sum(axis=0)
                copy = last * change * model[old].sum() / (last * change).sum() + model[young].sum(axis=0)
                plain = last * model[old].sum() / last.sum() + model[young].sum(axis=0)
            line = (1 - weight) * g + weight * copy
            out[m] = model[m] * (line / g)
            lines["model"][j], lines["copy"][j], lines["plain"][j], lines["change"][j] = g, copy, plain, change
        return out, lines

    future, L = shaped(fc["future"], T, in_plan)
    for j, name in enumerate(depts):
        S = R["scopes"][name]
        rep.same(f"{name}: calendar change of the 52 plan weeks", L["change"][j], S["change"], tol=0.00006)
        rep.same(f"{name}: model line, copy of last year and plan line", np.r_[L["model"][j], L["copy"][j], future[in_plan & (dept == j)].sum(axis=0)], S["model"] + S["copy"] + S["plan"], tol=0.051)
    S = R["scopes"]["store"]
    rep.same("store: plan line", future[in_plan].sum(axis=0), S["plan"], tol=0.051)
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
    month_keys, days = [], []
    for w in range(H):
        for k in range(7):
            day_ = plan_start + dt.timedelta(days=7 * w + k)
            key = f"{day_.year}-{day_.month:02d}"
            if key not in month_keys:
                month_keys.append(key)
                days.append([0] * H)
            days[month_keys.index(key)][w] += 1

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
    store = {"mape": [], "seen": [], "year": [], "spread": [], "ratios": [[] for _ in range(4)], "model": [], "copy": [], "plain": []}
    for k, o in enumerate(origins):
        ok = np.isfinite(test[k][0][:, 0])
        a = weekly[ok, o : o + H].sum(axis=1)
        A.append(a); Ft.append(yearly(test[k][0][ok])); Fg.append(yearly(train[k][ok])); Bl.append(weekly[ok, o - H : o].sum(axis=1)); full.append(first[ok] <= o - H)
        fold = R["model"]["products"]["year"]["folds"][k]
        rep.check(f"test {k + 1} (plan from week {o + 1}): R2 of the yearly quantity per product", r2(a, Ft[-1]), fold["r2"])
        aw, fw, gw = weekly[ok, o : o + H].sum(axis=0), test[k][0][ok].sum(axis=0), train[k][ok].sum(axis=0)
        store["mape"].append(mape(aw, fw)); store["seen"].append(mape(aw, gw)); store["year"].append(abs(fw.sum() / aw.sum() - 1))
        store["spread"].append(math.sqrt(sum((v - aw.mean()) ** 2 for v in aw) / len(aw)) / aw.mean())
        for name in ("model", "copy", "plain"):
            store[name].append(mape(aw, test[k][1][name].sum(axis=0)))
        for quarter in range(4):
            store["ratios"][quarter].extend((aw / fw)[13 * quarter : 13 * quarter + 13])
    # the final model on every year of the past: the earlier start weeks, which no fold tests, and the fold start weeks
    A_all, G_all, seen_mape, seen_year = list(A), list(Fg), list(store["seen"]), []
    for k, o in enumerate(origins):
        ok = np.isfinite(test[k][0][:, 0])
        seen_year.append(abs(train[k][ok].sum() / weekly[ok, o : o + H].sum() - 1))
    for k, o in enumerate(early):
        ok = np.isfinite(train_early[k][:, 0])
        A_all.append(weekly[ok, o : o + H].sum(axis=1)); G_all.append(yearly(train_early[k][ok]))
        aw, gw = weekly[ok, o : o + H].sum(axis=0), train_early[k][ok].sum(axis=0)
        seen_mape.append(mape(aw, gw)); seen_year.append(abs(gw.sum() / aw.sum() - 1))
    A_all, G_all = np.concatenate(A_all), np.concatenate(G_all)
    A, Ft, Fg, Bl, full = (np.concatenate(v) for v in (A, Ft, Fg, Bl, full))
    year = R["model"]["products"]["year"]
    rep.check("yearly quantity per product, R2, training on the whole past", r2(A_all, G_all), year["train_all"]["r2"])
    rep.check("yearly quantity per product, weighted error, training on the whole past", wape(A_all, G_all), year["train_all"]["wape"])
    rep.check("product-years the final model planned on the whole past", len(A_all), year["train_all"]["n"])
    rep.check("weekly store sales, mean error, training on the whole past", float(np.mean(seen_mape)), R["scopes"]["store"]["accuracy"]["train_all"]["mape"])
    rep.check("yearly store sales, error, training on the whole past", float(np.mean(seen_year)), R["scopes"]["store"]["accuracy"]["train_all"]["year_error"])
    rep.check("yearly quantity per product, R2, test", r2(A, Ft), year["test"]["r2"])
    rep.check("yearly quantity per product, R2, training", r2(A, Fg), year["train"]["r2"])
    rep.check("yearly quantity per product, weighted error, test", wape(A, Ft), year["test"]["wape"])
    rep.check("yearly quantity per product, weighted error, training", wape(A, Fg), year["train"]["wape"])
    rep.check("tested product-years", len(A), year["test"]["n"])
    rep.check("products with a full year: R2 of the model", r2(A[full], Ft[full]), year["comparable"]["model_r2"])
    rep.check("products with a full year: R2 of ordering as last year", r2(A[full], Bl[full]), year["comparable"]["last_year_r2"])
    rep.check("products with a full year: error of the model", wape(A[full], Ft[full]), year["comparable"]["model_wape"])
    rep.check("products with a full year: error of ordering as last year", wape(A[full], Bl[full]), year["comparable"]["last_year_wape"])
    acc = R["scopes"]["store"]["accuracy"]
    rep.check("weekly store sales, mean error, test", float(np.mean(store["mape"])), acc["test"]["mape"])
    rep.check("weekly store sales, mean error, training", float(np.mean(store["seen"])), acc["train"]["mape"])
    rep.check("yearly store sales, error, test", float(np.mean(store["year"])), acc["test"]["year_error"])
    rep.check("weekly store sales, spread of the weeks around their yearly mean", float(np.mean(store["spread"])), acc["test"]["spread"])
    cmp_ = R["model"]["shape"]["comparison"]
    rep.check("weekly store sales, the model alone", float(np.mean(store["model"])), cmp_["model"]["mape"])
    rep.check("weekly store sales, last year on the new calendar", float(np.mean(store["copy"])), cmp_["copy"]["mape"])
    rep.check("weekly store sales, last year on the old calendar", float(np.mean(store["plain"])), cmp_["copy_plain"]["mape"])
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

    print(f"\n{rep.n} comparisons, {len(rep.failed)} differences")
    if rep.failed:
        print("DIFFERENCES:")
        for name in rep.failed:
            print("  " + name)
        return False
    print("ALL CHECKS PASSED")
    return True


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(0 if main(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
