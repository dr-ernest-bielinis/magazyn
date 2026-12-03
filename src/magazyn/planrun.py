"""The year plan end to end: M5 files -> model -> order plan -> one results file for the app.

Steps (each one a function below):

    prepare      weekly panel of one store, calendar of 277 + 52 weeks, feature builder
    forecasts    rolling-origin test folds and the final model, which learns from every week
                 of the data (cached: this is the slow part)
    guard        one bound of plausibility on every weekly forecast
    shape        the model's weekly curve joined with last year's weeks on the new calendar and
                 with the season line, for every test fold and for the plan year
    assemble     the fit of the final model to the whole past, accuracy on training and
                 test data, the order plan, segments, money, everything the app shows

A calibration is one choice of three things (PlanConfig): the algorithm, the groups of
variables it may use, and the forecasts the weekly plan line is made of. settings_code
writes the choice as one line of text, parse_settings reads it back, calibration_id
names it together with the data, and publishable says whether the client app can
describe it.

Nothing here formats text for people; the app does that. Per-product numbers
are published rounded, and every total is built from the published values, so
the app, which adds up the same arrays, arrives at the same figures.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import platform
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.linear_model import PoissonRegressor

from . import __version__, events, macro as mc, orderplan as op, segments, yearmodel as ym, yearshape as ys
from .climate import LATITUDE_CA
from .data import CALENDAR_FILE, _open, file_fingerprints, load_m5

H = ym.HORIZON
QUARTER = 13  # weeks; accuracy is also reported by quarter of the horizon
UNIT_DECIMALS = 4  # precision of the expected units gained / stock avoided that are published per product
PATTERN_CODE = {name: code for code, name in enumerate(segments.PATTERNS)}  # smooth 0, erratic 1, intermittent 2, lumpy 3
NO_PATTERN = len(segments.PATTERNS)  # no sale in the window
FEATURE_GROUPS = ym.GROUPS  # the variables of the model in groups (kept under the old name)


@dataclass(frozen=True)
class PlanConfig:
    store: str = "CA_1"
    n_folds: int = 8  # rolling-origin test folds
    fold_step: int = 13  # weeks between two fold origins
    margin: float = 0.25  # default gross margin in the app (Walmart FY2017 gross profit rate: 24.9%)
    tolerance: float = op.TOLERANCE
    abc_cuts: tuple[float, float] = (0.80, 0.95)
    adi_cut: float = 1.32  # Syntetos, Boylan and Croston (2005)
    cv2_cut: float = 0.49
    forecast_cap: float = 3.0  # a weekly forecast may not exceed this multiple of the product's highest weekly sales so far
    ridge: float = ys.RIDGE  # shrinkage of the event effects in the calendar regression
    history_step: int = 4  # weeks per point of the product history carried into the app
    model: ym.ModelConfig = field(default_factory=ym.ModelConfig)
    members: tuple[str, ...] = ys.MEMBERS  # the forecasts the weekly plan line is the mean of

    def __post_init__(self):
        chosen = tuple(self.members)
        unknown = [name for name in chosen if name not in ys.MEMBERS]
        if unknown or not chosen or len(set(chosen)) != len(chosen):
            raise ValueError(f"members must be a non-empty selection of {', '.join(ys.MEMBERS)} without repeats; got {list(chosen)}")
        object.__setattr__(self, "members", tuple(name for name in ys.MEMBERS if name in chosen))  # one order for one selection

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- calibrations
SETTINGS = ("learner", "groups", "line")  # the three choices of a calibration, in the order they are written


def settings_code(cfg: PlanConfig) -> str:
    """The choices of a calibration as one line of text, e.g. learner=glm_poisson;groups=level,season;line=model,copy."""
    return f"learner={cfg.model.learner};groups={','.join(cfg.model.groups)};line={','.join(cfg.members)}"


def parse_settings(text: str, base: PlanConfig | None = None) -> PlanConfig:
    """The configuration a line of settings_code stands for; a part that is left out keeps the value of `base`.

    Strict on purpose: the line comes from a text field of a workflow, so anything it does not know is an error.
    """
    base = base or PlanConfig()
    chosen: dict[str, str] = {}
    for part in filter(None, (piece.strip() for piece in text.strip().split(";"))):
        key, sep, value = part.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key not in SETTINGS or key in chosen or not value:
            raise ValueError(f"cannot read {part!r}: expected each of {', '.join(SETTINGS)} at most once, as name=value")
        chosen[key] = value

    def names(value: str) -> tuple[str, ...]:
        return tuple(name.strip() for name in value.split(","))

    model = base.model
    if "learner" in chosen or "groups" in chosen:
        model = ym.ModelConfig(**{**asdict(base.model), "learner": chosen.get("learner", base.model.learner),
                                  "groups": names(chosen["groups"]) if "groups" in chosen else base.model.groups})
    members = names(chosen["line"]) if "line" in chosen else base.members
    return PlanConfig(**{**{f: getattr(base, f) for f in base.__dataclass_fields__}, "model": model, "members": members})


def calibration_id(cfg: PlanConfig, files: list[dict]) -> str:
    """A short name for one calibration: its settings, the tests it was measured on and the data files.

    The files of the macro-economic series count for a calibration that reads them, and only for it.
    """
    parts = [settings_code(cfg), cfg.n_folds, cfg.fold_step, sorted(f["sha256"] for f in files)]
    if "macro" in cfg.model.groups:
        parts.append(sorted(entry["sha256"] for entry in mc.sources()["series"]))
    h = hashlib.sha1()
    h.update(json.dumps(parts).encode())
    return h.hexdigest()[:10]


# The groups of variables the client app has words for (app.views.js: variablesText, economyText, NAMES.group, the sources).
CLIENT_GROUPS = ("level", "assortment", "season", "climate", "events", "calendar", "macro")


def publishable(cfg: PlanConfig) -> list[str]:
    """Why the client app cannot take this calibration as its input; an empty list when it can.

    The client app explains its model in words and equations. They are written for boosted trees with a
    Poisson loss and for a plan line made of all three forecasts; the groups of variables it reads from
    the results, and it has words for each group of CLIENT_GROUPS. A calibration it cannot describe
    truthfully can be measured and compared, not published.
    """
    blocked = []
    if cfg.model.learner != ym.LEARNERS[0]:
        blocked.append("learner")
    if tuple(cfg.members) != tuple(ys.MEMBERS):
        blocked.append("line")
    if any(g not in CLIENT_GROUPS for g in cfg.model.groups):
        blocked.append("variables")
    return blocked


@dataclass
class Prepared:
    panel: object
    cal: pd.DataFrame
    drivers: ym.Drivers
    fb: ym.FeatureBuilder
    dept_names: list[str]
    cat_names: list[str]
    files: list[dict]


def prepare(m5_path: str | Path, cfg: PlanConfig) -> Prepared:
    m5_path = Path(m5_path)
    panel = load_m5(m5_path, stores=(cfg.store,))
    with _open(m5_path, CALENDAR_FILE) as fh:
        cal = pd.read_csv(fh, parse_dates=["date"])
    first_start = panel.weeks["week_start"].iloc[0].date()
    state = panel.meta["state_id"].iloc[0]
    drivers = ym.build_drivers(first_start, panel.n_weeks + H, cal, state)
    dept, dept_names = pd.factorize(panel.meta["dept_id"], sort=True)
    cat, cat_names = pd.factorize(panel.meta["cat_id"], sort=True)
    # the macro-economic variables exist only for a calibration that chooses them: every other one keeps the table
    # of variables (and with it the cached forecasts) of the published plan
    macro = mc.origin_table(first_start, panel.n_weeks + 1) if "macro" in cfg.model.groups else None
    fb = ym.FeatureBuilder(panel.units, panel.price, dept, cat, drivers, macro)
    return Prepared(panel, cal, drivers, fb, list(dept_names), list(cat_names), file_fingerprints(m5_path))


def fold_origins(n_weeks: int, cfg: PlanConfig) -> list[int]:
    """Origins of the test folds, oldest first; the last fold is tested on the final 52 weeks of the data."""
    return [n_weeks - H - cfg.fold_step * k for k in range(cfg.n_folds)][::-1]


def early_origins(n_weeks: int, cfg: PlanConfig) -> list[int]:
    """Origins before the first test fold, in the same step, back to the first week the model forecasts from.

    The final model has learned from every week of the data. Its yearly plans
    from these origins and from the fold origins together show how it does on
    the whole past it has seen; only the fold origins can also be tested.
    """
    first_fold = fold_origins(n_weeks, cfg)[0]
    return list(range(first_fold - cfg.fold_step, cfg.model.first_origin - 1, -cfg.fold_step))[::-1]


def _cache_key(prep: Prepared, cfg: PlanConfig) -> str:
    h = hashlib.sha1()
    h.update(np.ascontiguousarray(prep.panel.units).tobytes())
    h.update(np.nan_to_num(prep.panel.price, nan=-1.0).tobytes())
    h.update(prep.drivers.X.tobytes())
    h.update(json.dumps([ym.cache_identity(cfg.model), cfg.n_folds, cfg.fold_step, ym.MIN_HISTORY, prep.fb.names]).encode())
    if prep.fb.macro is not None:
        h.update(np.ascontiguousarray(prep.fb.macro).tobytes())
    return h.hexdigest()[:16]


def _yearly_plans(model, fb: ym.FeatureBuilder, origins: list[int]) -> np.ndarray:
    """52-week forecasts of one model from several origins: (origins, products, 52), NaN where not forecast."""
    out = np.full((len(origins), fb.n, H), np.nan)
    for k, o in enumerate(origins):
        rows, pred = ym.predict(model, fb, o)
        out[k, rows] = pred
    return out


def _final_model(prep: Prepared, cfg: PlanConfig, log=print) -> tuple[object, np.ndarray]:
    """The model the plan comes from: trained on every week of the data. Returns it with its plan."""
    fb, T = prep.fb, prep.panel.n_weeks
    t0 = time.time()
    final = ym.fit(fb, T, cfg.model)
    log(f"  final model: all {T} weeks, {final.n_rows_:,} training rows, {time.time() - t0:.0f} s")
    return final, _yearly_plans(final, fb, [T])[0]


def forecasts(prep: Prepared, cfg: PlanConfig, cache_dir: Path | None = None, log=print) -> dict:
    """Test forecasts of every fold; fitted values, yearly plans on the past and the plan of the final model."""
    fb, T = prep.fb, prep.panel.n_weeks
    origins, early = fold_origins(T, cfg), early_origins(T, cfg)
    cache = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache = cache_dir / f"plan_{_cache_key(prep, cfg)}.npz"
        if cache.is_file():
            with np.load(cache) as z:
                out = {k: z[k] for k in z.files}
            if "train_early" in out:
                log(f"  forecasts read from {cache.name}")
                return out
            # a cache written before the plans of the early years existed: the final model is fitted once more
            final, future = _final_model(prep, cfg, log)
            if np.allclose(future, out["future"], rtol=1e-9, atol=1e-9, equal_nan=True):
                out["early_origins"], out["train_early"] = np.array(early), _yearly_plans(final, fb, early)
                np.savez_compressed(cache, **out)
                log(f"  forecasts read from {cache.name}; plans of the early years added")
                return out
            log(f"  {cache.name} cannot be reproduced on this machine: computing the forecasts again")
    n = fb.n
    test = np.full((len(origins), n, H), np.nan)
    rows_used = []
    importance: dict[str, list[float]] = {}
    for k, o in enumerate(origins):
        t0 = time.time()
        model = ym.fit(fb, o, cfg.model)
        rows, pred = ym.predict(model, fb, o)
        test[k, rows] = pred
        rows_used.append(model.n_rows_)
        if k == len(origins) - 1:  # the most recent fold: forecasts the model has not seen
            importance = group_importance(model, fb, o, first_origin=cfg.model.first_origin)
        log(f"  fold {k + 1}/{len(origins)}: plan drawn after week {o}, {len(rows)} products, "
            f"{model.n_rows_:,} training rows, {time.time() - t0:.0f} s")
    final, future = _final_model(prep, cfg, log)
    out = {
        "origins": np.array(origins), "test": test, "train": _yearly_plans(final, fb, origins), "future": future,
        "fitted": ym.fitted_one_week(final, fb, cfg.model.first_origin, T - 1),
        "early_origins": np.array(early), "train_early": _yearly_plans(final, fb, early),
        "rows_final": np.array(final.n_rows_), "rows_folds": np.array(rows_used),
        "importance_groups": np.array(list(importance)), "importance_values": np.array(list(importance.values())),
    }
    if cache is not None:
        np.savez_compressed(cache, **out)
    return out


def guard(prep: Prepared, fc: dict, cfg: PlanConfig) -> tuple[dict, dict]:
    """The model's forecasts with one bound of plausibility: a copy of `fc`, and what the bound changed.

    A forecast is the product's level times a multiplier. For a product that
    barely sold in its last 52 weeks the level is close to zero, and boosted
    trees with a log link can then return a multiplier in the thousands: one
    such product can outweigh a whole store. So no weekly forecast may exceed
    `forecast_cap` times the highest weekly sales the product had in any week
    before the forecast was made. The bound uses nothing from the origin on.
    It is applied to every forecast alike (tests, the final model on the past,
    fitted values, the plan), after the cache, so the cache keeps the model's
    own output.
    """
    y = prep.fb.y
    record = np.maximum.accumulate(y, axis=1)  # highest weekly sales up to and including each week
    out = dict(fc)
    info: dict = {"factor": cfg.forecast_cap}

    def bound(values: np.ndarray, origin: int) -> tuple[np.ndarray, np.ndarray]:
        cap = cfg.forecast_cap * record[:, origin - 1]
        cap = cap[:, None] if values.ndim == 2 else cap
        with np.errstate(invalid="ignore"):
            over = values > cap  # False where there is no forecast (NaN)
        return np.where(over, cap, values), over

    def count(overs: list[np.ndarray], values: np.ndarray) -> dict:
        weeks = int(sum(o.sum() for o in overs))
        products = int(sum((o.any(axis=1) if o.ndim == 2 else o).sum() for o in overs))
        return {"weeks": weeks, "products": products, "of_weeks": int(np.isfinite(values).sum())}

    for key, origins in (("test", fc["origins"]), ("train", fc["origins"]), ("train_early", fc["early_origins"])):
        pairs = [bound(fc[key][k], int(o)) for k, o in enumerate(origins)]
        out[key] = np.stack([p[0] for p in pairs]) if pairs else fc[key]
        info[key] = count([p[1] for p in pairs], fc[key])
        info[key]["by_origin"] = [int(p[1].sum()) for p in pairs]
    out["future"], over = bound(fc["future"], y.shape[1])
    info["plan"] = count([over], fc["future"])
    fitted, overs = fc["fitted"].copy(), []
    for o in np.flatnonzero(np.isfinite(fitted).any(axis=0)):
        fitted[:, o], over = bound(fitted[:, o], int(o))
        overs.append(over)
    out["fitted"] = fitted
    info["fitted"] = count(overs, fc["fitted"])
    return out, info


_group_columns = ym.group_columns


def group_importance(model, fb: ym.FeatureBuilder, origin: int, seed: int = 7, first_origin: int = 0) -> dict[str, list[float]]:
    """How much worse a fold's test forecasts get when one group of variables is scrambled.

    Rows are the 52-week forecasts from `origin` by a model that saw nothing
    after it; a group is scrambled by shuffling its columns together across
    rows. Two relative rises are returned per group: of the product-week error
    sum|error| / sum(actual), and of the MAPE of the weekly store totals.
    0 means the model does not use the group. A group the model was not given
    is not listed.

    The macro-economic variables are the same in every row of one plan, so
    shuffling them between its rows would change nothing. Each row gets instead
    the values of a plan drawn on an earlier day, picked at random from the
    origins `first_origin` to `origin` - 1 (the days the model learned from).
    """
    X, level, target, _, horizon = fb.block(origin, np.arange(1, H + 1))
    ok = np.isfinite(target)
    X, level, horizon, actual = X[ok], level[ok], horizon[ok], target[ok] * level[ok]
    store_actual = np.bincount(horizon - 1, weights=actual, minlength=H)

    def errors(features: np.ndarray) -> tuple[float | None, float | None]:
        pred = ym.raw_predict(model, features) * level
        store = np.bincount(horizon - 1, weights=pred, minlength=H)
        return wape(actual, pred), mape(store_actual, store)

    def rise(new: float | None, old: float | None) -> float:
        return new / old - 1 if new is not None and old else float("nan")  # NaN: not defined on this data

    base = errors(X)
    rng = np.random.default_rng(seed)
    out = {}
    used = getattr(model, "columns_", None)
    for group, cols in ym.group_columns(fb.names).items():
        if not cols or (used is not None and not set(cols) & set(used)):
            continue
        Xp = X.copy()
        if group == "macro":
            Xp[:, cols] = fb.macro[rng.integers(first_origin, origin, size=len(X))]
        else:
            Xp[:, cols] = X[rng.permutation(len(X))][:, cols]
        err = errors(Xp)
        out[group] = [rise(err[0], base[0]), rise(err[1], base[1])]
    return out


def macro_block(fb: ym.FeatureBuilder, first_start: dt.date, origins: list[int], cfg: PlanConfig) -> dict | None:
    """What a calibration that reads the macro-economic series was given; None for one that does not.

    The sources with their checksums, the publication rule, and the values on the day of the plan and of every
    test, each with the last month that had been published by then. `training` is the range of each variable
    over the days the final model learned from, so that a plan day outside it can be seen.
    """
    if fb.macro is None:
        return None
    src = mc.sources()

    def at(o: int) -> dict:
        day = first_start + dt.timedelta(days=7 * int(o))
        last = mc.latest_usable(day)
        return {"origin": int(o), "day": str(day), "latest_month": f"{last // 12}-{last % 12 + 1:02d}",
                "values": [float(v) for v in fb.macro[int(o)]]}

    seen = fb.macro[cfg.model.first_origin : fb.T]
    return {
        "database": src["database"], "retrieved": src["retrieved"], "terms": src["terms"], "lag_months": mc.LAG_MONTHS,
        "series": src["series"], "names": list(mc.NAMES),
        "plan": at(fb.T), "tests": [at(o) for o in origins],
        "training": {"first": at(cfg.model.first_origin)["day"], "last": at(fb.T - 1)["day"],
                     "low": [float(v) for v in seen.min(axis=0)], "high": [float(v) for v in seen.max(axis=0)]},
    }


# --------------------------------------------------------------------------- accuracy
def r2(actual: np.ndarray, pred: np.ndarray) -> float | None:
    """Share of the variance of `actual` explained by `pred`; None when `actual` does not vary."""
    total = ((actual - actual.mean()) ** 2).sum() if len(actual) else 0.0
    return float(1 - ((actual - pred) ** 2).sum() / total) if total > 0 else None


def mape(actual: np.ndarray, pred: np.ndarray) -> float | None:
    """Mean absolute percentage error over the values with actual > 0; None when there is none."""
    ok = actual > 0
    return float(np.mean(np.abs(actual[ok] - pred[ok]) / actual[ok])) if ok.any() else None


def wape(actual: np.ndarray, pred: np.ndarray) -> float | None:
    """Sum of absolute errors over the sum of actuals; None when nothing was sold."""
    total = actual.sum()
    return float(np.abs(actual - pred).sum() / total) if total > 0 else None


def _mean(values) -> float | None:
    """Mean of the defined values; None when none is defined."""
    known = [v for v in values if v is not None]
    return float(np.mean(known)) if known else None


def _range(values) -> list | None:
    known = [v for v in values if v is not None]
    return [float(min(known)), float(max(known))] if known else None


def _ratio(numerator: float, denominator: float) -> float | None:
    return float(numerator / denominator) if denominator else None


def yearly(weekly: np.ndarray) -> np.ndarray:
    """Yearly forecast per product as it is published: the sum of its 52 weeks, to two decimals."""
    return np.round(weekly.sum(axis=1), 2)


# --------------------------------------------------------------------------- the weekly shape
def shape(prep: Prepared, fc: dict, cfg: PlanConfig) -> dict:
    """The model's forecasts joined with last year's weeks on the new calendar and with the season line (yearshape).

    The plan line is the mean of the forecasts chosen in `cfg.members`: all three unless a calibration says otherwise.

    Done the same way everywhere: for every test fold (calendar effects from
    the weeks before the fold's origin only), for the final model's forecasts
    from the same origins and from the earlier ones (training: years the model
    has seen), and for the plan year. An origin with less than a year behind it
    has no last year to copy, and one with too short a history has no calendar
    effects yet; the rule is the same as for a young product or department.

    For every test fold the season line is also drawn with the coefficients of
    hindsight (estimated from all weeks, the tested year included). No forecast
    uses it: it only says how far the weekly shape could be known at best.
    """
    fb, T = prep.fb, prep.panel.n_weeks
    y = fb.y
    design = ys.calendar_design(prep.drivers)
    n_dept = len(prep.dept_names)
    origins = [int(o) for o in fc["origins"]]
    test = np.full(fc["test"].shape, np.nan)
    train = np.full(fc["train"].shape, np.nan)
    fold_lines = []
    for k, o in enumerate(origins):
        change, profile, _ = ys.department_changes(y, fb.dept, n_dept, o, design, cfg.ridge)
        in_plan = np.isfinite(fc["test"][k][:, 0])
        comparable = in_plan & (fb.first <= o - H)
        last = y[:, o - H : o]
        test[k], lines = ys.shape_year(fc["test"][k], last, in_plan, comparable, fb.dept, change, profile, cfg.members)
        train[k], _ = ys.shape_year(fc["train"][k], last, in_plan, comparable, fb.dept, change, profile, cfg.members)
        _, plain = ys.shape_year(fc["test"][k], last, in_plan, comparable, fb.dept, np.ones_like(change), profile)
        lines["copy_plain"] = plain["copy"]  # last year's weeks without the calendar change, for the comparison
        _, known, _ = ys.department_changes(y, fb.dept, n_dept, o, design, cfg.ridge, upto=T)
        _, hind = ys.shape_year(fc["test"][k], last, in_plan, comparable, fb.dept, change, known)
        lines["hindsight"] = hind["season"]  # the season line with coefficients from all weeks: a limit, never a forecast
        lines["pair"] = (lines["model"] + lines["copy"]) / 2  # the plan line before the season line joined it (version 0.5)
        fold_lines.append(lines)
    early = [int(o) for o in fc["early_origins"]]
    train_early = np.full(fc["train_early"].shape, np.nan)
    for k, o in enumerate(early):
        change, profile, _ = ys.department_changes(y, fb.dept, n_dept, o, design, cfg.ridge)
        in_plan = np.isfinite(fc["train_early"][k][:, 0])
        comparable = in_plan & (fb.first <= o - H)  # nobody when the origin has less than a year behind it
        last = y[:, o - H : o] if o >= H else np.zeros((fb.n, H))
        train_early[k], _ = ys.shape_year(fc["train_early"][k], last, in_plan, comparable, fb.dept, change, profile, cfg.members)
    change, profile, betas = ys.department_changes(y, fb.dept, n_dept, T, design, cfg.ridge)
    in_plan = np.isfinite(fc["future"][:, 0])
    comparable = in_plan & (fb.first <= T - H)
    future, lines = ys.shape_year(fc["future"], y[:, T - H :], in_plan, comparable, fb.dept, change, profile, cfg.members)
    return {
        "origins": origins, "test": test, "train": train, "future": future,
        "early_origins": early, "train_early": train_early,
        "change": change, "lines": lines, "fold_lines": fold_lines,
        "design": design, "betas": betas, "store_beta": ys.fit_calendar(y.sum(axis=0), T, design, cfg.ridge),
    }


def shape_comparison(y: np.ndarray, sh: dict) -> dict:
    """Weekly store totals on the test folds: every forecast of the shape alone, the plan line, and the limit of hindsight."""
    names = ("model", "copy_plain", "copy", "season", "pair", "plan", "hindsight")
    rows = {name: [] for name in names}
    moved_weeks, moved_err = 0, {"copy_plain": [], "copy": []}
    for k, o in enumerate(sh["origins"]):
        in_plan = np.isfinite(sh["test"][k][:, 0])
        a = y[in_plan, o : o + H].sum(axis=0)
        lines = {name: sh["fold_lines"][k][name].sum(axis=0) for name in names}
        for name in names:
            rows[name].append((mape(a, lines[name]), r2(a, lines[name])))
        with np.errstate(divide="ignore", invalid="ignore"):
            moved = (np.abs(lines["copy"] / lines["copy_plain"] - 1) > 0.01) & (a > 0)
        moved_weeks += int(moved.sum())
        for name in moved_err:
            moved_err[name].append(np.abs(a[moved] - lines[name][moved]) / a[moved])
    out = {name: {"mape": _mean(m for m, _ in v), "r2": _mean(r for _, r in v), "mape_folds": [m for m, _ in v],
                  "r2_folds": [r for _, r in v]}
           for name, v in rows.items()}
    out["moved_weeks"] = {"n": moved_weeks} | {
        name: float(np.concatenate(v).mean()) if moved_weeks else None for name, v in moved_err.items()}
    # How the season line was chosen (version 0.6): on the earlier half of the tests. The later half took
    # no part in the choice and shows what the choice is worth; the last test is shown on its own.
    half = len(sh["origins"]) // 2
    r2_of = {name: [r for _, r in rows[name]] for name in ("pair", "plan", "hindsight")}
    out["choice"] = {
        "folds": half, "origins": [int(o) for o in sh["origins"][:half]],
        "before": {"chosen": _mean(r2_of["pair"][:half]), "confirmed": _mean(r2_of["pair"][half:]), "last": r2_of["pair"][-1]},
        "after": {"chosen": _mean(r2_of["plan"][:half]), "confirmed": _mean(r2_of["plan"][half:]), "last": r2_of["plan"][-1]},
        "hindsight": {"chosen": _mean(r2_of["hindsight"][:half]), "confirmed": _mean(r2_of["hindsight"][half:]), "last": r2_of["hindsight"][-1]},
    }
    return out


def scope_accuracy(mask: np.ndarray, y: np.ndarray, sh: dict) -> dict:
    """Weekly and yearly totals of one group of products on the test folds.

    `test` rows come from models that saw nothing after the fold's origin,
    `train` rows from the final model, which did. Sales and forecasts are
    summed over the same products (those planned at the origin). `train_all`
    is the final model on every year of the past: the early origins, which
    cannot be tested, and the fold origins.
    """
    quarters = np.arange(H) // QUARTER
    n_q = H // QUARTER
    folds, ratios = [], [[] for _ in range(n_q)]
    for k, o in enumerate(sh["origins"]):
        ok = np.isfinite(sh["test"][k][:, 0]) & mask
        a = y[ok, o : o + H].sum(axis=0)
        f = sh["test"][k][ok].sum(axis=0)
        g = sh["train"][k][ok].sum(axis=0)
        bias, seen_bias = _ratio(f.sum() - a.sum(), a.sum()), _ratio(g.sum() - a.sum(), a.sum())
        folds.append({
            "origin": o, "n": int(ok.sum()),
            "mape": mape(a, f), "r2": r2(a, f), "bias": bias, "year_error": None if bias is None else abs(bias),
            "mape_quarters": [mape(a[quarters == q], f[quarters == q]) for q in range(n_q)],
            "train_mape": mape(a, g), "train_r2": r2(a, g), "train_year_error": None if seen_bias is None else abs(seen_bias),
            # how far the weeks of the tested year lie from their own mean: the room a weekly forecast has to explain
            "spread": _ratio(float(np.std(a)), float(np.mean(a))),
        })
        for q in range(n_q):
            sel = (quarters == q) & (f > 0)
            ratios[q].extend((a[sel] / f[sel]).tolist())
    early = []
    for k, o in enumerate(sh["early_origins"]):
        ok = np.isfinite(sh["train_early"][k][:, 0]) & mask
        a, g = y[ok, o : o + H].sum(axis=0), sh["train_early"][k][ok].sum(axis=0)
        seen_bias = _ratio(g.sum() - a.sum(), a.sum())
        early.append({"origin": o, "n": int(ok.sum()), "train_mape": mape(a, g), "train_r2": r2(a, g),
                      "train_year_error": None if seen_bias is None else abs(seen_bias)})

    def over(key):
        return _mean(x[key] for x in folds)

    def over_all(key):
        return _mean(x[key] for x in early + folds)
    return {
        "folds": folds,
        "test": {"mape": over("mape"), "mape_range": _range(x["mape"] for x in folds),
                 "r2": over("r2"), "r2_range": _range(x["r2"] for x in folds),
                 "year_error": over("year_error"), "year_error_range": _range(x["year_error"] for x in folds),
                 "bias": over("bias"), "spread": over("spread"),
                 "mape_quarters": [_mean(x["mape_quarters"][q] for x in folds) for q in range(n_q)]},
        "train": {"mape": over("train_mape"), "r2": over("train_r2"), "year_error": over("train_year_error")},
        "early": early,
        "train_all": {"mape": over_all("train_mape"), "r2": over_all("train_r2"), "year_error": over_all("train_year_error"),
                      "origins": len(early) + len(folds)},
        # 80% of the tested weeks of each quarter of the horizon lay between these two multiples of the forecast
        "band": [[float(np.quantile(r, 0.1)), float(np.quantile(r, 0.9))] if r else None for r in ratios],
    }


def fit_block(mask: np.ndarray, y: np.ndarray, fitted: np.ndarray) -> dict:
    """The final model against the sales it learned from, for one group of products.

    `fitted` holds its one-week-ahead forecasts for every week of the past it
    can forecast (fitted values in the textbook sense). Both lines are summed,
    week by week, over the products the model forecast that week, so their
    difference is the error of the model and nothing else; `covered` is the
    share of the group's sales those products make.
    """
    start = int(np.flatnonzero(np.isfinite(fitted).any(axis=0))[0])  # the first week with a fitted value
    ok = np.isfinite(fitted) & mask[:, None]
    model = np.where(ok, fitted, 0.0).sum(axis=0)[start:]
    actual = np.where(ok, y, 0.0).sum(axis=0)[start:]
    return {
        "start": start, "weeks": int(len(model)), "model": _r(model, 1), "actual": _r(actual, 0),
        "r2": r2(actual, model), "mape": mape(actual, model), "bias": _ratio(model.sum() - actual.sum(), actual.sum()),
        "covered": _ratio(actual.sum(), y[mask][:, start:].sum()),
    }


def scope_block(mask: np.ndarray, y: np.ndarray, sh: dict, T: int, fitted: np.ndarray) -> dict:
    """Everything the app draws for one group of products: the past with the model's fit, the plan year, the back-test."""
    in_plan = np.isfinite(sh["future"][:, 0]) & mask
    acc = scope_accuracy(mask, y, sh)
    plan = sh["future"][in_plan].sum(axis=0)
    quarters = np.arange(H) // QUARTER
    lo = np.array([acc["band"][q][0] if acc["band"][q] else np.nan for q in quarters])
    hi = np.array([acc["band"][q][1] if acc["band"][q] else np.nan for q in quarters])
    backtest = []
    for k, o in enumerate(sh["origins"]):
        if (T - H - o) % H:  # only the folds whose test years tile the end of the history without overlap
            continue
        ok = np.isfinite(sh["test"][k][:, 0]) & mask
        actual = y[ok, o : o + H].sum(axis=0)
        backtest.append({
            "origin": o, "forecast": _r(sh["test"][k][ok].sum(axis=0), 1), "actual": _r(actual, 0),
            "covered": _ratio(actual.sum(), y[mask, o : o + H].sum()),
        })
    return {
        "n_plan": int(in_plan.sum()), "n_all": int(mask.sum()),
        "history": _r(y[mask].sum(axis=0), 0),
        "plan": _r(plan, 1), "last_year": _r(y[in_plan, T - H :].sum(axis=0), 0),
        "low": _r(plan * lo, 1), "high": _r(plan * hi, 1),
        "fit": fit_block(mask, y, fitted), "backtest": backtest, "accuracy": acc,
    }


def _against(actual: np.ndarray, forecast: np.ndarray, reference: np.ndarray) -> float | None:
    """R2 of a forecast against a reference forecast: the share of the reference's squared error it removes."""
    base = float(((actual - reference) ** 2).sum())
    return 1 - float(((actual - forecast) ** 2).sum()) / base if base > 0 else None


def product_accuracy(y: np.ndarray, sh: dict, first: np.ndarray, fitted: np.ndarray, starts: list) -> dict:
    """Accuracy at the levels the plan is used: units per product per year and per calendar month (and per week, for reference).

    `starts` holds the first day of every week, so that the weeks of each tested year can be laid out
    over its calendar months exactly as the purchase list does (a week counts with the share of its days).
    """
    A, F, G, B, has_b, aw, fw, folds = [], [], [], [], [], [], [], []
    Am, Fm, Gm, Bm, cm, month_mape = [], [], [], [], [], []
    for k, o in enumerate(sh["origins"]):
        ok = np.isfinite(sh["test"][k][:, 0])
        a, b = y[ok, o : o + H].sum(axis=1), y[ok, o - H : o].sum(axis=1)
        f, g = yearly(sh["test"][k][ok]), yearly(sh["train"][k][ok])
        A.append(a); F.append(f); G.append(g); B.append(b); has_b.append(first[ok] <= o - H)
        aw.append(y[ok, o : o + H].ravel()); fw.append(sh["test"][k][ok].ravel())
        folds.append({"origin": o, "n": int(ok.sum()), "r2": r2(a, f), "wape": wape(a, f),
                      "train_r2": r2(a, g), "train_wape": wape(a, g)})
        share = op.month_table(dt.date.fromisoformat(str(starts[o])[:10]), H)[1].T / 7  # (weeks, months)
        am, fm = y[ok, o : o + H] @ share, sh["test"][k][ok] @ share
        Am.append(am.ravel()); Fm.append(fm.ravel()); Gm.append((sh["train"][k][ok] @ share).ravel())
        Bm.append((y[ok, o - H : o] @ share).ravel()); cm.append(np.repeat(first[ok] <= o - H, share.shape[1]))
        month_mape.append(mape(am.sum(axis=0), fm.sum(axis=0)))
    Ae, Ge, Ame, Gme, early = [], [], [], [], []
    for k, o in enumerate(sh["early_origins"]):  # years the final model has seen and no fold can test
        ok = np.isfinite(sh["train_early"][k][:, 0])
        a, g = y[ok, o : o + H].sum(axis=1), yearly(sh["train_early"][k][ok])
        Ae.append(a); Ge.append(g)
        early.append({"origin": o, "n": int(ok.sum()), "train_r2": r2(a, g), "train_wape": wape(a, g)})
        share = op.month_table(dt.date.fromisoformat(str(starts[o])[:10]), H)[1].T / 7
        Ame.append((y[ok, o : o + H] @ share).ravel()); Gme.append((sh["train_early"][k][ok] @ share).ravel())
    Am_all, Gm_all = np.concatenate(Ame + Am), np.concatenate(Gme + Gm)
    Am, Fm, Gm, Bm, cm = (np.concatenate(v) for v in (Am, Fm, Gm, Bm, cm))
    A_all, G_all = np.concatenate(Ae + A), np.concatenate(Ge + G)
    A, F, G, B, has_b = (np.concatenate(v) for v in (A, F, G, B, has_b))
    aw, fw = np.concatenate(aw), np.concatenate(fw)
    sold = A > 0
    c = has_b
    seen = np.isfinite(fitted)
    return {
        "year": {
            "test": {"r2": r2(A, F), "wape": wape(A, F), "n": int(len(A)), "r2_range": _range(x["r2"] for x in folds),
                     "r2_log": r2(np.log1p(A), np.log1p(F)),
                     "median_ape": float(np.median(np.abs(A[sold] - F[sold]) / A[sold])) if sold.any() else None},
            "train": {"r2": r2(A, G), "wape": wape(A, G)},
            # the final model on every year of the past: the early origins and the fold origins
            "train_all": {"r2": r2(A_all, G_all), "wape": wape(A_all, G_all), "n": int(len(A_all)), "origins": len(early) + len(folds)},
            "folds": folds, "early": early,
            "comparable": {
                "n": int(c.sum()),
                "model_r2": r2(A[c], F[c]), "model_wape": wape(A[c], F[c]), "model_r2_log": r2(np.log1p(A[c]), np.log1p(F[c])),
                "last_year_r2": r2(A[c], B[c]), "last_year_wape": wape(A[c], B[c]),
                "last_year_r2_log": r2(np.log1p(A[c]), np.log1p(B[c])),
                # how much of the squared error of "order as last year" the plan removes (out-of-sample R2)
                "r2_against_last_year": _against(A[c], F[c], B[c]),
            },
        },
        # the plan by calendar month, as the purchase list uses it: a week counts with the share of its days
        "month": {
            "test": {"r2": r2(Am, Fm), "wape": wape(Am, Fm), "n": int(len(Am))},
            "train": {"r2": r2(Am, Gm), "wape": wape(Am, Gm)},
            "train_all": {"r2": r2(Am_all, Gm_all), "wape": wape(Am_all, Gm_all), "n": int(len(Am_all))},
            "comparable": {"n": int(cm.sum()), "model_r2": r2(Am[cm], Fm[cm]), "last_year_r2": r2(Am[cm], Bm[cm]),
                           "model_wape": wape(Am[cm], Fm[cm]), "last_year_wape": wape(Am[cm], Bm[cm]),
                           "r2_against_last_year": _against(Am[cm], Fm[cm], Bm[cm])},
            # monthly totals of the store: only the error is reported. Their R2 inside a year says nothing:
            # in units it is carried by the length of the months, per day the months hardly differ.
            "store": {"mape": _mean(month_mape), "mape_range": _range(month_mape)},
        },
        "week": {
            "test": {"r2": r2(aw, fw), "wape": wape(aw, fw), "n": int(len(aw))},
            # one-week-ahead fitted values of the final model, every product and week it can forecast
            "fit": {"r2": r2(y[seen], fitted[seen]), "wape": wape(y[seen], fitted[seen]), "n": int(seen.sum())},
        },
    }


# --------------------------------------------------------------------------- the final model
def training_facts(fb: ym.FeatureBuilder, cfg: ym.ModelConfig, rows_final: int) -> dict:
    """What the final model learned from, counted in rows (one row: a product, a start week, a week ahead).

    Every week of the data is used. A start week needs `first_origin` weeks
    behind it, so the earliest weeks enter as history only. Every start week
    gives its nearest weeks ahead in full (`dense_horizons`); the weeks further
    ahead come from every `origin_step`-th start week, and a random share
    (`long_share`) of them is kept: rows of neighbouring start weeks and
    horizons describe almost the same sales.
    """
    T = fb.T
    starts = np.arange(cfg.first_origin, T)
    planned = np.array([int(fb.eligible(int(o)).sum()) for o in starts])
    ahead = np.minimum(H, T - starts)  # weeks ahead with known sales
    near = int((planned * np.minimum(ahead, cfg.dense_horizons)).sum())
    possible = int((planned * ahead).sum())
    return {
        "weeks": T, "first_origin": cfg.first_origin, "start_weeks": int(len(starts)),
        "rows": rows_final, "rows_near": near, "rows_far": rows_final - near,
        "rows_possible": possible, "rows_far_possible": possible - near,
        "dense_horizons": cfg.dense_horizons, "origin_step": cfg.origin_step, "long_share": cfg.long_share,
    }


def model_spec(fb: ym.FeatureBuilder, cfg: ym.ModelConfig) -> dict:
    """The estimator as it is built for a fit, read back from scikit-learn itself."""
    use = ym.used_columns(fb.names, cfg)
    cat_columns = [j for j in fb.categorical if use is None or j in use]
    categorical = [fb.names[j] for j in cat_columns]
    model = ym.estimator(cfg, cat_columns if use is None else [use.index(j) for j in cat_columns])
    params = model.get_params()
    spec = {"learner": cfg.learner, "library": "scikit-learn", "version": sklearn.__version__, "categorical": categorical}
    if cfg.learner == "glm_poisson":
        inner = PoissonRegressor(alpha=params["alpha"], solver=params["solver"], max_iter=params["max_iter"]).get_params()
        return spec | {
            "estimator": PoissonRegressor.__name__, "loss": "poisson", "link": "log",
            "alpha": inner["alpha"], "solver": inner["solver"], "max_iter": inner["max_iter"], "tail": params["tail"],
        }
    return spec | {
        "estimator": type(model).__name__,
        "loss": params["loss"], "link": "log" if params["loss"] == "poisson" else "identity",  # the Poisson loss of scikit-learn works on the log scale
        "trees": params["max_iter"], "learning_rate": params["learning_rate"], "max_leaf_nodes": params["max_leaf_nodes"],
        "min_samples_leaf": params["min_samples_leaf"], "l2_regularization": params["l2_regularization"],
        "max_bins": params["max_bins"], "max_depth": params["max_depth"], "early_stopping": bool(params["early_stopping"]),
        "seed": params["random_state"],
    }


# --------------------------------------------------------------------------- segments
def classes(units: np.ndarray, price: np.ndarray, cfg: PlanConfig) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """ABC class (0 A, 1 B, 2 C), demand pattern (PATTERN_CODE) and revenue of every product in a 52-week window."""
    revenue = (units * price).sum(axis=1)
    abc = np.array([segments.ABC.index(c) for c in segments.abc_classes(revenue, cfg.abc_cuts)])
    pattern = np.array([PATTERN_CODE.get(p, NO_PATTERN) for p in segments.demand_pattern(units, cfg.adi_cut, cfg.cv2_cut)])
    return abc, pattern, revenue


def segment_accuracy(y: np.ndarray, price: np.ndarray, sh: dict, first: np.ndarray, cfg: PlanConfig) -> dict:
    """Yearly test error per segment; a product's segment is the one it had at the fold's origin."""
    A, F, B, cell, has_b = [], [], [], [], []
    for k, o in enumerate(sh["origins"]):
        ok = np.isfinite(sh["test"][k][:, 0])
        abc, pattern, _ = classes(y[:, o - H : o], price[:, o - H : o], cfg)
        A.append(y[ok, o : o + H].sum(axis=1)); F.append(yearly(sh["test"][k][ok])); B.append(y[ok, o - H : o].sum(axis=1))
        cell.append(abc[ok] * 10 + pattern[ok]); has_b.append(first[ok] <= o - H)
    A, F, B, cell, has_b = (np.concatenate(v) for v in (A, F, B, cell, has_b))
    out = {}
    for c in np.unique(cell):
        m, mc = cell == c, (cell == c) & has_b
        out[int(c)] = {
            "n": int(m.sum()), "wape": wape(A[m], F[m]),
            # the same products against ordering last year's quantity (only products with a full year of history)
            "n_comparable": int(mc.sum()), "model_wape": wape(A[mc], F[mc]), "last_year_wape": wape(A[mc], B[mc]),
        }
    return out


# --------------------------------------------------------------------------- money on the folds
def fold_money(y: np.ndarray, price: np.ndarray, sh: dict, first: np.ndarray, cfg: PlanConfig) -> dict:
    """The plan against last year's order on every test fold, with the demand that occurred.

    Where earlier folds were complete before a fold's origin, the expected
    effect is computed from those earlier folds only and set beside the
    realised one: this is the check of the money shown for the plan year.
    """
    origins = sh["origins"]
    per_fold = []
    totals = {k: 0.0 for k in ("excess_last", "excess_plan", "missed_last", "missed_plan", "demand")}
    for k, o in enumerate(origins):
        ok = np.isfinite(sh["test"][k][:, 0]) & (first <= o - H)
        D = y[ok, o : o + H].sum(axis=1)
        B = y[ok, o - H : o].sum(axis=1)
        F = yearly(sh["test"][k][ok])
        Q = op.plan_quantity(F, B, cfg.tolerance)
        p = price[ok, o - 1]
        gained, avoided = op.realised_effect(Q, B, D)
        d = op.direction(Q, B)
        profit, saving = op.money(gained, avoided, p, cfg.margin)
        row = {
            "origin": int(o), "n": int(ok.sum()),
            "less": {"n": int((d < 0).sum()), "saving": float(saving[d < 0].sum()), "profit": float(profit[d < 0].sum()),
                     "units": float((Q - B)[d < 0].sum())},
            "more": {"n": int((d > 0).sum()), "saving": float(saving[d > 0].sum()), "profit": float(profit[d > 0].sum()),
                     "units": float((Q - B)[d > 0].sum())},
        }
        totals["excess_last"] += float(np.maximum(B - D, 0).sum())
        totals["excess_plan"] += float(np.maximum(Q - D, 0).sum())
        totals["missed_last"] += float(np.maximum(D - B, 0).sum())
        totals["missed_plan"] += float(np.maximum(D - Q, 0).sum())
        totals["demand"] += float(D.sum())
        earlier = [j for j, oj in enumerate(origins) if oj + H <= o]
        if earlier:
            Fe, Ae = [], []
            for j in earlier:
                okj = np.isfinite(sh["test"][j][:, 0])
                Fe.append(yearly(sh["test"][j][okj])); Ae.append(y[okj, origins[j] : origins[j] + H].sum(axis=1))
            spread = op.DemandSpread(np.concatenate(Fe), np.concatenate(Ae))
            e_gained, e_avoided = op.expected_effect(Q, B, F, spread)
            e_profit, e_saving = op.money(e_gained, e_avoided, p, cfg.margin)
            row["expected"] = {
                "folds_used": len(earlier),
                "less_saving": float(e_saving[d < 0].sum()), "more_profit": float(e_profit[d > 0].sum()),
                "less_profit": float(e_profit[d < 0].sum()), "more_saving": float(e_saving[d > 0].sum()),
            }
        per_fold.append(row)
    checked = [r for r in per_fold if "expected" in r]
    summary = {
        "excess_cut": _ratio(totals["excess_last"] - totals["excess_plan"], totals["excess_last"]),
        "missed_cut": _ratio(totals["missed_last"] - totals["missed_plan"], totals["missed_last"]),
        "excess_last_share": _ratio(totals["excess_last"], totals["demand"]),
        "missed_last_share": _ratio(totals["missed_last"], totals["demand"]),
        "folds_checked": len(checked),
    }
    if checked:
        for key, grp, fld in (("less_saving", "less", "saving"), ("more_profit", "more", "profit"),
                              ("less_profit", "less", "profit"), ("more_saving", "more", "saving")):
            exp = sum(r["expected"][key] for r in checked)
            real = sum(r[grp][fld] for r in checked)
            summary[f"{key}_expected"] = exp
            summary[f"{key}_realised"] = real
            summary[f"{key}_ratio"] = _ratio(real, exp)
    return {"folds": per_fold, "summary": summary, "margin": cfg.margin}


# --------------------------------------------------------------------------- assemble
def _r(x, digits: int = 1):
    """Round an array for the app; NaN becomes None."""
    arr = np.round(np.asarray(x, dtype=float), digits)
    if digits == 0:
        return [None if not np.isfinite(v) else int(v) for v in arr.ravel()] if arr.ndim == 1 else [
            [None if not np.isfinite(v) else int(v) for v in row] for row in arr]
    return [None if not np.isfinite(v) else float(v) for v in arr.ravel()] if arr.ndim == 1 else [
        [None if not np.isfinite(v) else float(v) for v in row] for row in arr]


def plan_totals(sel: np.ndarray, in_plan: np.ndarray, comparable: np.ndarray, d: np.ndarray, Q: np.ndarray,
                B: np.ndarray, price: np.ndarray, profit: np.ndarray, saving: np.ndarray) -> dict:
    """Counts, units and money of the plan for one selection of products, at the default margin."""
    less, more, same = sel & comparable & (d < 0), sel & comparable & (d > 0), sel & comparable & (d == 0)
    new = sel & in_plan & ~comparable

    def side(m):
        return {"n": int(m.sum()), "units": float((Q - B)[m].sum()), "saving": float(saving[m].sum()),
                "profit": float(profit[m].sum())}

    return {
        "n": int((sel & in_plan).sum()),
        "less": side(less), "more": side(more), "same": {"n": int(same.sum())},
        "new": {"n": int(new.sum()), "units": float(Q[new].sum())},
        "plan_units": float(Q[sel & in_plan].sum()), "plan_units_comparable": float(Q[sel & comparable].sum()),
        "last_year_units": float(B[sel & comparable].sum()),
        "plan_value": float((Q * price)[sel & in_plan].sum()), "last_year_value": float((B * price)[sel & comparable].sum()),
    }


def calendar_effects(beta: np.ndarray | None, design: ys.CalendarDesign) -> dict | None:
    """Estimated calendar effects as relative changes of weekly sales (0.03 = +3%)."""
    if beta is None:
        return None
    coef = dict(zip(design.names, beta[1:]))
    events_, around = {}, {}
    for name, is_calendar in zip(design.names, design.calendar):
        if not is_calendar or name in ("snap_days", "closed_days"):
            continue
        (events_ if name.startswith("ev_") else around)[name.removeprefix("ev_")] = float(np.expm1(coef[name]))
    return {
        "snap_day": float(np.expm1(coef["snap_days"])), "snap_week": float(np.expm1(7 * coef["snap_days"])),
        "closed_day": float(np.expm1(coef["closed_days"])), "events": events_, "around": around,
        # the store is closed on 25 December every year, so the closed day and the Christmas flag always
        # fall in the same week and only their sum is identified: the effect of the week with Christmas
        "christmas_week": float(np.expm1(coef["closed_days"] + coef.get("ev_Christmas", 0.0))),
    }


def calendar_moves(weeks: pd.DataFrame, T: int) -> list[dict]:
    """Every event of the plan year with its date one year earlier and the number of weeks it moves in the plan."""
    previous = {}
    for i in range(T - H, T):
        for day, name, _ in weeks["events"].iloc[i]:
            previous[name] = (day, i - (T - H))
    out = []
    for i in range(T, T + H):
        for day, name, typ in weeks["events"].iloc[i]:
            before = previous.get(name)
            out.append({
                "name": name, "type": typ, "date": str(day), "week": i - T,
                "previous_date": str(before[0]) if before else None,
                "previous_week": before[1] if before else None,
                "shift": (i - T) - before[1] if before else None,
            })
    return out


def assemble(prep: Prepared, fc: dict, sh: dict, cfg: PlanConfig, guard_info: dict | None = None) -> dict:
    panel, fb = prep.panel, prep.fb
    y, T, n = fb.y, fb.T, fb.n
    weeks = prep.drivers.weeks
    first_start = weeks["week_start"].iloc[0]
    plan_start = weeks["week_start"].iloc[T]

    # --- who is in the plan ---------------------------------------------------
    in_plan = np.isfinite(sh["future"][:, 0])
    comparable = in_plan & (fb.first <= T - H)
    status = np.where(comparable, 0, np.where(in_plan, 1, 2))  # 0 plan with comparison, 1 new, 2 not planned

    # --- spread of yearly demand around the forecast, from every test fold --------
    Ff, Af = [], []
    for k, o in enumerate(sh["origins"]):
        ok = np.isfinite(sh["test"][k][:, 0])
        Ff.append(yearly(sh["test"][k][ok]))
        Af.append(y[ok, o : o + H].sum(axis=1))
    spread = op.DemandSpread(np.concatenate(Ff), np.concatenate(Af))

    # --- the order plan ------------------------------------------------------------
    future = np.where(np.isfinite(sh["future"]), sh["future"], 0.0)
    F = yearly(future)
    B = y[:, T - H :].sum(axis=1)
    Q = np.where(comparable, op.plan_quantity(F, B, cfg.tolerance), np.rint(F))
    Q[~in_plan] = 0
    gained, avoided = np.zeros(n), np.zeros(n)
    c = np.flatnonzero(comparable)
    gained[c], avoided[c] = op.expected_effect(Q[c], B[c], F[c], spread)
    # Units are published to four decimals, and every total below is built from the published values,
    # so the app, which sums the same arrays, arrives at the same money to the cent.
    gained, avoided = np.round(gained, UNIT_DECIMALS), np.round(avoided, UNIT_DECIMALS)
    lo, hi = np.zeros(n), np.zeros(n)
    p = np.flatnonzero(in_plan)
    lo[p], hi[p] = spread.interval(F[p])
    price = np.round(fb.price[:, T - 1], 2)  # shelf prices are in cents; rounding only removes float noise
    abc, pattern, revenue = classes(y[:, T - H :], fb.price[:, T - H :], cfg)
    adi, cv2 = segments.adi_cv2(y[:, T - H :])

    # --- totals the app shows at the default margin (also the reference for the checks) ---
    d = np.where(comparable, op.direction(Q, B), 0)
    profit, saving = op.money(gained, avoided, price, cfg.margin)
    everything = np.ones(n, dtype=bool)
    totals = plan_totals(everything, in_plan, comparable, d, Q, B, price, profit, saving)

    # --- segments: ABC by revenue x demand pattern -----------------------------------
    seg_test = segment_accuracy(y, fb.price, sh, fb.first, cfg)
    cells = []
    for a in range(len(segments.ABC)):
        for pt in range(len(segments.PATTERNS)):
            sel = (abc == a) & (pattern == pt)
            if not (sel & in_plan).any():
                continue
            t = plan_totals(sel, in_plan, comparable, d, Q, B, price, profit, saving)
            t.update({"abc": a, "pattern": pt, "revenue_share": _ratio(revenue[sel].sum(), revenue.sum()),
                      "test": seg_test.get(a * 10 + pt)})
            cells.append(t)

    # --- weekly series and accuracy per scope --------------------------------------
    masks = {"store": everything} | {name: fb.dept == j for j, name in enumerate(prep.dept_names)}
    scopes = {}
    last_comparable = np.where(comparable[:, None], y[:, T - H :], 0.0)
    for key, mask in masks.items():
        block = scope_block(mask, y, sh, T, fc["fitted"])
        block["totals"] = plan_totals(mask, in_plan, comparable, d, Q, B, price, profit, saving)
        scopes[key] = block
    for j, name in enumerate(prep.dept_names):
        scopes[name]["model"] = _r(sh["lines"]["model"][j], 1)
        scopes[name]["copy"] = _r(sh["lines"]["copy"][j], 1)
        scopes[name]["season"] = _r(sh["lines"]["season"][j], 1)
        scopes[name]["change"] = _r(sh["change"][j], 4)
        scopes[name]["effects"] = calendar_effects(sh["betas"][j], sh["design"])
    scopes["store"]["model"] = _r(sh["lines"]["model"].sum(axis=0), 1)
    scopes["store"]["copy"] = _r(sh["lines"]["copy"].sum(axis=0), 1)
    scopes["store"]["season"] = _r(sh["lines"]["season"].sum(axis=0), 1)
    # the store's calendar change: the departments' changes weighted by what they sold in the same week last year
    weight = np.array([last_comparable[fb.dept == j].sum(axis=0) for j in range(len(prep.dept_names))])
    with np.errstate(divide="ignore", invalid="ignore"):
        store_change = np.where(weight.sum(axis=0) > 0, (weight * sh["change"]).sum(axis=0) / weight.sum(axis=0), 1.0)
    scopes["store"]["change"] = _r(store_change, 4)
    scopes["store"]["effects"] = calendar_effects(sh["store_beta"], sh["design"])

    # --- calendar of the history and of the plan year -----------------------------------
    cal_rows = []
    for _, row in weeks.iterrows():
        cal_rows.append({
            "snap": int(row["snap_days"]), "closed": int(row["closed_days"]),
            "events": [[str(d_), name] for d_, name, _ in row["events"]],
        })
    validation = events.validate(prep.cal)

    # --- the plan by calendar month ------------------------------------------------------
    # The published weekly values give each product its shape; whole units that add up to the yearly
    # plan. The units sold in the same weeks a year earlier are laid out over the same months.
    weekly_pub = np.rint(future * 100).astype(np.int64)  # hundredths of a unit, as published below
    months, month_days = op.month_table(dt.date.fromisoformat(str(plan_start)[:10]), H)
    plan_months = op.allocate(np.rint(Q).astype(np.int64), weekly_pub, month_days)
    last_months = op.allocate(np.rint(B).astype(np.int64), np.rint(y[:, T - H :]).astype(np.int64), month_days)

    step = cfg.history_step
    periods = T // step
    products = {
        "id": panel.meta["item_id"].tolist(),
        "dept": fb.dept.tolist(),
        "status": status.tolist(),
        "first_week": fb.first.tolist(),  # index of the week of the first sale; the number of weeks when nothing was ever sold
        "abc": abc.tolist(),
        "pattern": pattern.tolist(),
        "adi": _r(adi, 2),
        "cv2": _r(cv2, 2),
        "price": _r(price, 2),
        "last_year": _r(B, 0),
        "forecast": _r(F, 2),
        "plan": _r(Q, 0),
        "gained": _r(gained, UNIT_DECIMALS),
        "avoided": _r(avoided, UNIT_DECIMALS),
        "low": _r(lo, 0),
        "high": _r(hi, 0),
        "weekly": weekly_pub.tolist(),  # hundredths of a unit
        "plan_months": plan_months.tolist(),  # the plan in whole units per calendar month; adds up to `plan`
        "last_months": last_months.tolist(),  # units sold in the same weeks a year earlier; adds up to `last_year`
        # the whole past in totals of `history_step` weeks, the last one ending with the data
        "history": _r(y[:, T - periods * step :].reshape(n, periods, step).sum(axis=2), 0),
    }

    importance = {g: {"product_week": float(v[0]) if np.isfinite(v[0]) else None,
                      "store_week": float(v[1]) if np.isfinite(v[1]) else None}
                  for g, v in zip(fc["importance_groups"].tolist(), fc["importance_values"])}
    design = sh["design"]
    use = ym.used_columns(fb.names, cfg.model)
    names = fb.names if use is None else [fb.names[j] for j in use]
    groups = {g: len(cols) for g, cols in ym.group_columns(fb.names).items() if g in cfg.model.groups}

    return {
        "meta": {
            "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "version": __version__,
            "store": cfg.store, "state": panel.meta["state_id"].iloc[0],
            "config": cfg.to_dict(),
            # which calibration these results are: its name, its settings, and what keeps it out of the client app (nothing: [])
            "calibration": {"id": calibration_id(cfg, prep.files), "code": settings_code(cfg), "blocked": publishable(cfg)},
            "software": {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
                         "scikit_learn": sklearn.__version__},
        },
        "data": {
            "files": prep.files, "source": panel.source,
            "n_products": n, "n_weeks": T, "horizon": H,
            "first_week": str(first_start), "last_week_end": str(weeks["week_end"].iloc[T - 1]),
            "plan_start": str(plan_start), "plan_end": str(weeks["week_end"].iloc[T + H - 1]),
            "dept_names": prep.dept_names, "cat_names": prep.cat_names,
            "n_plan": int(in_plan.sum()), "n_comparable": int(comparable.sum()),
            "n_new": int((status == 1).sum()), "n_not_planned": int((status == 2).sum()),
            "history_step": step,
            "months": months,
        },
        "totals": totals,
        "segments": {"cells": cells, "abc": list(segments.ABC), "patterns": list(segments.PATTERNS),
                     "abc_cuts": list(cfg.abc_cuts), "adi_cut": cfg.adi_cut, "cv2_cut": cfg.cv2_cut, "window_weeks": H},
        "calendar": {"weeks": cal_rows, "validation": validation, "latitude": LATITUDE_CA,
                     "moves": calendar_moves(weeks, T), "month_days": month_days.tolist()},
        "scopes": scopes,
        "products": products,
        "spread": {
            "edges": [float(e) for e in spread.edges], "counts": spread.counts.tolist(),
            "bias": [float(v) for v in spread.bias],
            "low": [float(v) for v in spread.quantiles[:, int(round(0.1 * spread.quantiles.shape[1] - 0.5))]],
            "high": [float(v) for v in spread.quantiles[:, int(round(0.9 * spread.quantiles.shape[1] - 0.5))]],
            "n_quantiles": int(spread.quantiles.shape[1]),
        },
        "model": {
            "features": len(names), "feature_names": names, "feature_groups": groups,
            # every group the model could be given, with its number of variables (a calibration may use fewer)
            "groups_available": {**{g: len(cols) for g, cols in ym.group_columns(fb.names).items()}, "macro": len(mc.NAMES)},
            # the macro-economic series a calibration read, as it read them; null when it reads none
            "macro": macro_block(fb, first_start.date() if hasattr(first_start, "date") else first_start,
                                 [int(o) for o in sh["origins"]], cfg),
            "importance": importance,
            "rows_final": int(fc["rows_final"]), "rows_folds": [int(v) for v in fc["rows_folds"]],
            "min_history": ym.MIN_HISTORY,
            "spec": model_spec(fb, cfg.model),
            "guard": guard_info,
            "training": training_facts(fb, cfg.model, int(fc["rows_final"])),
            "early": [{"origin": int(o), "plan_start": str(weeks["week_start"].iloc[int(o)]),
                       "test_end": str(weeks["week_end"].iloc[int(o) + H - 1]),
                       "n": int(np.isfinite(sh["train_early"][k][:, 0]).sum())} for k, o in enumerate(sh["early_origins"])],
            "folds": [{"origin": int(o), "plan_start": str(weeks["week_start"].iloc[int(o)]),
                       "test_end": str(weeks["week_end"].iloc[int(o) + H - 1]),
                       "n": int(np.isfinite(sh["test"][k][:, 0]).sum())} for k, o in enumerate(sh["origins"])],
            "products": product_accuracy(y, sh, fb.first, fc["fitted"], weeks["week_start"].tolist()),
            "shape": {
                "members": list(cfg.members), "members_used": [int(v) for v in sh["lines"]["members"]],
                "ridge": cfg.ridge, "fourier": ys.FOURIER, "leads": list(ys.LEADS),
                "columns": len(design.names), "calendar_columns": int(design.calendar.sum()),
                "min_weeks": ys.MIN_WEEKS, "comparison": shape_comparison(y, sh),
                # what season and calendar cannot explain in the store's weeks, even fitted to all of them
                "residual": ys.residual_memory(y.sum(axis=0), T, design, cfg.ridge),
            },
        },
        "money_check": fold_money(y, fb.price, sh, fb.first, cfg),
    }


def write_tables(results: dict, out_dir: Path) -> None:
    """The plan as plain CSV files next to plan.json: per product, per product and week, per product and month."""
    P = results["products"]
    depts = results["data"]["dept_names"]
    status = {0: "plan", 1: "new", 2: "not planned"}
    patterns = results["segments"]["patterns"] + ["none"]
    table = pd.DataFrame({
        "item_id": P["id"], "dept_id": [depts[j] for j in P["dept"]], "status": [status[s] for s in P["status"]],
        "abc": [results["segments"]["abc"][a] for a in P["abc"]], "demand_pattern": [patterns[q] for q in P["pattern"]],
        "price_usd": P["price"], "last_year_units": P["last_year"], "forecast_units": P["forecast"],
        "plan_units": P["plan"], "range_low": P["low"], "range_high": P["high"],
        "expected_units_gained": P["gained"], "expected_stock_avoided": P["avoided"],
    })
    table.to_csv(out_dir / "plan_products.csv", index=False)
    start = dt.date.fromisoformat(results["data"]["plan_start"])
    cols = [str(start + dt.timedelta(days=7 * w)) for w in range(H)]
    weekly = pd.DataFrame(np.array(P["weekly"], dtype=float) / 100, columns=cols)
    weekly.insert(0, "dept_id", [depts[j] for j in P["dept"]])
    weekly.insert(0, "item_id", P["id"])
    planned = np.array(P["status"]) != 2
    weekly[planned].to_csv(out_dir / "plan_weeks.csv", index=False)
    keys = [m["key"] for m in results["data"]["months"]]
    plan_m, last_m = np.array(P["plan_months"]), np.array(P["last_months"])
    monthly = pd.DataFrame({"item_id": P["id"], "dept_id": [depts[j] for j in P["dept"]]})
    monthly["recommendation"] = [
        "not planned" if s == 2 else "new" if s == 1 else ("less", "same", "more")[int(np.sign(q - b)) + 1]
        for s, q, b in zip(P["status"], P["plan"], P["last_year"])]
    for m, key in enumerate(keys):
        monthly[f"{key}_plan"] = plan_m[:, m]
        monthly[f"{key}_year_before"] = last_m[:, m]
    monthly[planned].to_csv(out_dir / "plan_months.csv", index=False)


def run_plan(m5_path: str | Path, out_dir: str | Path, cfg: PlanConfig | None = None, log=print,
             cache_dir: str | Path | None = None) -> Path:
    """Compute the plan and write plan.json with its tables into `out_dir`; forecasts are cached in `cache_dir` (default: out_dir/cache)."""
    cfg = cfg or PlanConfig()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    log(f"Reading the M5 files, store {cfg.store}")
    prep = prepare(m5_path, cfg)
    log(f"  {prep.panel.n_series} products, {prep.panel.n_weeks} weeks, {len(prep.fb.names)} model variables")
    log(f"Calibration {calibration_id(cfg, prep.files)}: {settings_code(cfg)}")
    log(f"Model: {cfg.n_folds} test folds and the final model")
    fc, guard_info = guard(prep, forecasts(prep, cfg, Path(cache_dir) if cache_dir else out_dir / "cache", log), cfg)
    log(f"Bound on weekly forecasts ({cfg.forecast_cap:g} x the product's highest week so far): "
        f"{guard_info['plan']['weeks']} weeks of the plan, {guard_info['test']['weeks']} of {guard_info['test']['of_weeks']:,} tested weeks")
    log(f"Weekly shape: the plan line is the mean of {', '.join(cfg.members)}")
    sh = shape(prep, fc, cfg)
    log("Order plan, segments, accuracy and money")
    results = assemble(prep, fc, sh, cfg, guard_info)
    results["meta"]["forecasts"] = f"plan_{_cache_key(prep, cfg)}.npz"  # the cached forecasts these results were made from
    results["meta"]["seconds"] = round(time.time() - t0, 1)
    path = out_dir / "plan.json"
    path.write_text(json.dumps(results, ensure_ascii=False, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    write_tables(results, out_dir)
    log(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB), plan_products.csv, plan_weeks.csv, plan_months.csv")
    return path
