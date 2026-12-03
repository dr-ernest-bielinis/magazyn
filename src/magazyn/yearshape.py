"""The weekly shape of a plan year: three forecasts of it, averaged with equal weights.

The model (yearmodel) says how much of every product sells in a year. Its
weekly curve is smooth: a forecast a year ahead cannot know which weeks will
run hot. The weeks of the year just ended show the real rhythm of the store,
but on last year's calendar and with last year's accidents. A regression of
the department's weekly sales on the season and the calendar gives the rhythm
that repeats, estimated from every year of the history. This module joins the
three, department by department:

    1. calendar effects   a regression of the department's weekly sales (log,
                          relative to their centred 52-week mean) on the season
                          curve, the number of SNAP days, closed days, one flag
                          per event and the weeks around the major holidays;
                          the event effects are shrunk (ridge)
    2. calendar change    for every week of the plan year, the effect of its
                          own calendar divided by the effect of the calendar of
                          the same week one year earlier: exactly 1 where the
                          two weeks have the same events, SNAP days and opening
                          days
    3. copy of last year  last year's weekly sales of the department times the
                          calendar change, scaled to the model's yearly total
    4. season line        the regression's own forecast of the year: the season
                          curve and the calendar effects of every week of the
                          plan year, as shares of the model's yearly total
                          (a harmonic regression with calendar variables)
    5. the plan line      the average of the model's weekly curve, the copy and
                          the season line
    6. products           every product keeps the model's own weekly curve,
                          multiplied week by week by plan line / model curve of
                          its department, so the products add up to the line

Averaging forecasts with equal weights is the standard, hard-to-beat way of
combining them; the weights are not fitted. Whether the joint line is better
than its parts is measured on the test folds (planrun). The yearly total of a
department always stays the model's.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import events
from .yearmodel import HORIZON, Drivers

FOURIER = 4  # harmonics of the yearly season curve
LEADS = (-2, -1, 1)  # weeks around a major event with an effect of their own
RIDGE = 3.0  # shrinkage of the event effects
HALF = HORIZON // 2  # half-width of the centred yearly mean
MIN_WEEKS = 78  # usable weeks a department needs before it gets calendar effects of its own
MEMBERS = ("model", "copy", "season")  # the forecasts averaged into the plan line, each with the same weight


@dataclass
class CalendarDesign:
    D: np.ndarray  # (weeks, k): season curve and calendar columns for every week, past and future
    penalty: np.ndarray  # (k,) 1 for the shrunk columns
    names: list[str]
    calendar: np.ndarray  # (k,) True for the columns that describe the calendar, False for the season curve


def calendar_design(drivers: Drivers) -> CalendarDesign:
    names = drivers.names

    def col(name: str) -> np.ndarray:
        return drivers.X[:, names.index(name)].astype(float)

    doy = col("day_of_year")
    cols, labels, penalty, is_calendar = [], [], [], []

    def add(values, label, shrunk, calendar):
        cols.append(values); labels.append(label); penalty.append(float(shrunk)); is_calendar.append(calendar)

    for k in range(1, FOURIER + 1):
        add(np.sin(2 * np.pi * k * doy / 365.25), f"sin{k}", False, False)
        add(np.cos(2 * np.pi * k * doy / 365.25), f"cos{k}", False, False)
    add(col("snap_days"), "snap_days", False, True)
    add(col("closed_days"), "closed_days", False, True)
    for name in names:
        if name.startswith("ev_"):
            add(col(name), name, True, True)
    for major in events.MAJOR:
        rel = col("rel_" + major)
        for r in LEADS:
            add((rel == r).astype(float), f"{major}{r:+d}", True, True)
    return CalendarDesign(np.column_stack(cols), np.array(penalty), labels, np.array(is_calendar))


def fit_calendar(series: np.ndarray, upto: int, design: CalendarDesign, ridge: float = RIDGE) -> np.ndarray | None:
    """Coefficients (intercept first) from the weeks before `upto`; None when the history is too short.

    The target of week t is log(sales) - log(mean sales of the 52 weeks centred
    on t), so level and trend are out and only season and calendar remain.
    Nothing at or after `upto` is read.
    """
    series = np.asarray(series, dtype=float)[:upto]
    idx = np.arange(HALF, upto - HALF)
    if len(idx) == 0:
        return None
    cs = np.r_[0.0, np.cumsum(series)]
    centred = (cs[idx + HALF] - cs[idx - HALF]) / (2 * HALF)
    ok = (series[idx] > 0) & (centred > 0)
    if ok.sum() < MIN_WEEKS:
        return None
    idx, centred = idx[ok], centred[ok]
    target = np.log(series[idx]) - np.log(centred)
    A = np.column_stack([np.ones(len(idx)), design.D[idx]])
    P = np.diag(np.r_[0.0, design.penalty]) * ridge
    return np.linalg.solve(A.T @ A + P, A.T @ target)


def residual_memory(series: np.ndarray, upto: int, design: CalendarDesign, ridge: float = RIDGE,
                    lags: tuple[int, ...] = (1, 4, 13, 52)) -> dict | None:
    """What season and calendar leave unexplained in a weekly series, and whether it comes back a year later.

    The regression is fitted to all weeks before `upto` and judged on the same weeks: the share of the
    weekly deviations from the yearly level it explains (as good as it can get), and the autocorrelation
    of what is left. A residual that is related to last week's but not to last year's cannot be forecast
    a year ahead by any model of season and calendar. A lag pairs weeks that many weeks apart; weeks the
    regression could not use (no sale) take no part.
    """
    beta = fit_calendar(series, upto, design, ridge)
    if beta is None:
        return None
    series = np.asarray(series, dtype=float)[:upto]
    idx = np.arange(HALF, upto - HALF)
    cs = np.r_[0.0, np.cumsum(series)]
    centred = (cs[idx + HALF] - cs[idx - HALF]) / (2 * HALF)
    ok = (series[idx] > 0) & (centred > 0)
    idx, centred = idx[ok], centred[ok]
    target = np.log(series[idx]) - np.log(centred)
    residual = target - beta[0] - design.D[idx] @ beta[1:]
    by_week = np.full(upto, np.nan)
    by_week[idx] = residual - residual.mean()
    total = float(np.nansum(by_week**2))
    out = {"weeks": int(len(idx)), "r2": 1 - float((residual**2).sum()) / float(((target - target.mean()) ** 2).sum()), "autocorrelation": {}}
    for lag in lags:
        pairs = by_week[lag:] * by_week[:-lag] if lag < upto else np.array([np.nan])
        out["autocorrelation"][str(lag)] = float(np.nansum(pairs)) / total if np.isfinite(pairs).any() and total > 0 else None
    return out


def calendar_effect(beta: np.ndarray, design: CalendarDesign, t: np.ndarray) -> np.ndarray:
    """Log effect of the calendar columns (SNAP days, closed days, events) in the weeks `t`."""
    return design.D[np.asarray(t)][:, design.calendar] @ beta[1:][design.calendar]


def calendar_change(beta: np.ndarray | None, design: CalendarDesign, t_new: np.ndarray, shift: int = HORIZON) -> np.ndarray:
    """Factor per week: effect of its calendar over the effect of the calendar `shift` weeks earlier."""
    t_new = np.asarray(t_new)
    if beta is None:
        return np.ones(len(t_new))
    return np.exp(calendar_effect(beta, design, t_new) - calendar_effect(beta, design, t_new - shift))


def season_profile(beta: np.ndarray | None, design: CalendarDesign, t_new: np.ndarray) -> np.ndarray:
    """The regression's forecast of the weeks `t_new` as shares of their total: season curve and calendar effects.

    NaN when the department has no regression (too short a history).
    """
    t_new = np.asarray(t_new)
    if beta is None:
        return np.full(len(t_new), np.nan)
    effect = np.exp(design.D[t_new] @ beta[1:])
    return effect / effect.sum()


def department_changes(y: np.ndarray, dept: np.ndarray, n_dept: int, origin: int, design: CalendarDesign,
                       ridge: float = RIDGE, upto: int | None = None) -> tuple[np.ndarray, np.ndarray, list]:
    """Calendar change and season profile of the 52 weeks after `origin` for every department.

    The coefficients come from the weeks before `origin`. `upto` moves that limit: with the number of
    all weeks it gives the coefficients of hindsight, used only to say how far a forecast could get.
    """
    t_new = np.arange(origin, origin + HORIZON)
    limit = origin if upto is None else upto
    change = np.ones((n_dept, HORIZON))
    profile = np.full((n_dept, HORIZON), np.nan)
    betas = []
    for j in range(n_dept):
        beta = fit_calendar(y[dept == j][:, :limit].sum(axis=0), limit, design, ridge)
        betas.append(beta)
        change[j] = calendar_change(beta, design, t_new)
        profile[j] = season_profile(beta, design, t_new)
    return change, profile, betas


def shape_year(model: np.ndarray, last_year: np.ndarray, in_plan: np.ndarray, comparable: np.ndarray,
               dept: np.ndarray, change: np.ndarray, profile: np.ndarray,
               members: tuple[str, ...] = MEMBERS) -> tuple[np.ndarray, dict]:
    """Weekly forecasts per product whose department totals follow the plan line.

    model       (n, 52) weekly forecasts of the model; rows outside `in_plan` are ignored
    last_year   (n, 52) sales of the 52 weeks before the plan year
    comparable  products of the plan with a full year of history: only they are copied
    change      (n_dept, 52) calendar change per department
    profile     (n_dept, 52) season profile per department (shares of the year), NaN without a regression
    members     the forecasts the plan line is made of (a selection of MEMBERS); all three by default

    The plan line is the mean of the chosen forecasts a department has: the model's curve, the copy
    when it has products with a full year behind them, the season line when it has a regression.
    A department that has none of the chosen ones keeps the model's curve. Returns the shaped
    forecasts (NaN outside the plan) and, per department, the lines: model, copy, season, plan, and
    how many forecasts went into the plan line. A missing copy or season line is shown as the
    model's curve; all three lines are returned whatever the selection, so they can be compared.
    """
    unknown = [name for name in members if name not in MEMBERS]
    if unknown or not members:
        raise ValueError(f"members must be a non-empty selection of {MEMBERS}; got {tuple(members)}")
    n_dept = change.shape[0]
    out = np.full(model.shape, np.nan)
    lines = {name: np.zeros((n_dept, HORIZON)) for name in ("model", "copy", "season", "plan")}
    lines["members"] = np.zeros(n_dept, dtype=int)
    for j in range(n_dept):
        m = in_plan & (dept == j)
        if not m.any():
            continue
        mc, my = m & comparable, m & ~comparable
        g = model[m].sum(axis=0)
        has = {"model": g}
        copy, season = g.copy(), g.copy()
        if mc.any():
            moved = last_year[mc].sum(axis=0) * change[j]
            if moved.sum() > 0:
                copy = has["copy"] = moved * (model[mc].sum() / moved.sum()) + model[my].sum(axis=0)
        if np.isfinite(profile[j]).all() and g.sum() > 0:
            season = has["season"] = g.sum() * profile[j]
        parts = [has[name] for name in MEMBERS if name in members and name in has] or [g]
        line = np.mean(parts, axis=0)
        factor = np.divide(line, g, out=np.ones(HORIZON), where=g > 0)
        out[m] = model[m] * factor
        lines["model"][j], lines["copy"][j], lines["season"][j], lines["plan"][j] = g, copy, season, line
        lines["members"][j] = len(parts)
    return out, lines
