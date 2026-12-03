"""The plan model: one model for all products, 52 weekly forecasts per product.

A forecast is always made from an *origin*: the number of weeks known when the
plan is drawn up. From origin `o` the model predicts week `o + h` (1-based
week number) for every horizon h = 1..52. Each (product, origin, horizon)
triple is one row:

    target   units sold in the target week, divided by the product's level
    level    mean weekly units over the 52 weeks before the origin
    features what is known at the origin about the product (level, recent
             trend, growth against the year before, how often it sells, price)
             and about the target week (season, climate, events, SNAP days,
             closures), plus what the product, its department and the store
             sold in the same weeks one and two years earlier

Dividing by the level lets one model serve products that sell one unit a week
and products that sell a thousand; weighting each row by the level turns the
Poisson loss on the ratio back into the Poisson loss on units.

The same model gives three things:

    fitted values  one-week-ahead predictions for every past week (training fit)
    test forecasts 52-week forecasts from past origins by models that saw
                   nothing after their origin (rolling-origin folds)
    the plan       52-week forecast from the end of the data

Two choices are left to the person who calibrates the model (ModelConfig):

    learner   the algorithm that turns the rows into a forecast (LEARNERS):
              boosted trees with a Poisson loss (the default), the same trees
              with a squared error, or a Poisson regression with a ridge penalty
    groups    the groups of variables the learner may use (GROUPS); a group
              left out is never shown to it. The published plan uses the six
              groups of BASE_GROUPS, which need nothing but the sales files and
              the calendar. The seventh, macro, reads three series of U.S.
              statistical agencies as they were published before the day of
              each plan (macro.py); its columns exist only for a calibration
              that chooses it.
"""

from __future__ import annotations

import datetime as dt
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor

from . import climate, events
from . import macro as mc

HORIZON = 52
MIN_HISTORY = 13  # weeks since the first sale before a product is forecast
ANCHOR_HALF_WIDTHS = (0, 1, 2, 6)  # windows of 1, 3, 5 and 13 weeks around the same week a year earlier

# The variables of the model in groups. A key is a variable's name or, with a trailing underscore, the start of one.
GROUPS = {
    "level": ["log_level", "r4", "r13", "r26", "last1", "last2", "growth", "growth13", "r13_last_year",
              "zero_share", "cv", "age", "weeks_since_sale", "dept_growth", "store_growth"],
    "assortment": ["log_price", "price_vs_dept", "dept", "cat"],
    "season": ["same_week_", "two_years_5", "dept_same_week_", "dept_two_years_5", "store_same_week_5",
               "anchor_rel_", "day_of_year", "sin", "cos", "month", "horizon"],
    "climate": ["day_length", "radiation", "day_length_change"],
    "events": ["ev_", "n_sporting", "n_cultural", "n_national", "n_religious", "rel_", "closed_days"],
    "calendar": ["snap_days", "anchor_snap_days", "day_of_month"],
    "macro": ["macro_"],
}
# The groups every calibration can be given without any data beyond the sales files; the default of a calibration.
BASE_GROUPS = ("level", "assortment", "season", "climate", "events", "calendar")
# The algorithms a calibration can choose from. The first is the one the published plan was made with.
LEARNERS = ("boosting_poisson", "boosting_squared", "glm_poisson")
GLM_ALPHA = 1e-3  # ridge penalty of the Poisson regression: enough to settle collinear columns, not tuned
GLM_TAIL = 0.001  # share of the training rows at each end of a variable that is pulled in to the value at its edge


def group_columns(names: list[str]) -> dict[str, list[int]]:
    """The columns of every group of variables; every variable belongs to exactly one group."""
    cols: dict[str, list[int]] = {g: [] for g in GROUPS}
    for j, name in enumerate(names):
        hits = [g for g, keys in GROUPS.items()
                if any(name == k or (k.endswith("_") and name.startswith(k)) or (k in ("sin", "cos") and name[:3] == k)
                       for k in keys)]
        # the anchor_* names are more specific than rel_ / snap_days and win
        if name.startswith("anchor_rel_"):
            hits = ["season"]
        elif name == "anchor_snap_days":
            hits = ["calendar"]
        if len(hits) != 1:
            raise ValueError(f"feature {name!r} belongs to {hits}")
        cols[hits[0]].append(j)
    return cols


@dataclass
class Drivers:
    """Calendar, climate and event features for every week, past and future."""

    weeks: pd.DataFrame  # events.week_table
    X: np.ndarray  # (n_weeks_total, n_features) float32
    names: list[str]


def build_drivers(first_start: dt.date, n_weeks_total: int, cal: pd.DataFrame, state: str = "CA") -> Drivers:
    weeks = events.week_table(first_start, n_weeks_total, cal, state)
    parts = [climate.season_features(weeks), climate.climate_features(weeks), events.event_features(weeks)]
    table = pd.concat(parts, axis=1)
    return Drivers(weeks=weeks, X=table.to_numpy(dtype=np.float32), names=list(table.columns))


def _fill_price(price: np.ndarray) -> np.ndarray:
    """Last known price carried forward; the first known price carried back over the weeks before listing."""
    frame = pd.DataFrame(price)
    return frame.ffill(axis=1).bfill(axis=1).to_numpy()


class FeatureBuilder:
    """Turns the weekly panel into model rows for any origin and set of horizons."""

    def __init__(self, units: np.ndarray, price: np.ndarray, dept: np.ndarray, cat: np.ndarray, drivers: Drivers,
                 macro: np.ndarray | None = None):
        """`macro`: row o holds the macro-economic variables of a plan drawn when o weeks are known (macro.origin_table).

        Left out, the table of variables is the one of the published plan; given, its columns come last.
        """
        self.y = np.asarray(units, dtype=np.float64)
        self.n, self.T = self.y.shape
        self.dept = np.asarray(dept, dtype=np.int64)
        self.cat = np.asarray(cat, dtype=np.int64)
        self.drivers = drivers
        if drivers.X.shape[0] < self.T + HORIZON:
            raise ValueError("drivers must cover the history and the 52 weeks after it")
        sold = self.y > 0
        self.first = np.where(sold.any(axis=1), sold.argmax(axis=1), self.T)
        zero = np.zeros((self.n, 1))
        self.cs = np.concatenate([zero, np.cumsum(self.y, axis=1)], axis=1)
        self.cs2 = np.concatenate([zero, np.cumsum(self.y**2, axis=1)], axis=1)
        self.cz = np.concatenate([zero, np.cumsum(~sold, axis=1)], axis=1)
        idx = np.where(sold, np.arange(self.T)[None, :], -1)
        self.last_sale = np.maximum.accumulate(idx, axis=1)  # index of the latest sale up to each week, -1 before the first
        self.price = _fill_price(price)
        self.n_dept = int(self.dept.max()) + 1
        d_tot = np.zeros((self.n_dept, self.T))
        np.add.at(d_tot, self.dept, self.y)
        self.dcs = np.concatenate([np.zeros((self.n_dept, 1)), np.cumsum(d_tot, axis=1)], axis=1)
        self.scs = np.concatenate([[0.0], np.cumsum(self.y.sum(axis=0))])
        self.macro = None if macro is None else np.asarray(macro, dtype=np.float64)
        if self.macro is not None and (self.macro.shape != (self.macro.shape[0], len(mc.NAMES)) or self.macro.shape[0] < self.T + 1
                                       or not np.isfinite(self.macro).all()):
            raise ValueError(f"macro must hold {len(mc.NAMES)} finite values for every origin from 0 to {self.T}")
        self.names = self._names() + (list(mc.NAMES) if self.macro is not None else [])
        self.categorical = [self.names.index("dept"), self.names.index("cat")]

    # ------------------------------------------------------------------ names
    def _names(self) -> list[str]:
        origin = [
            "log_level", "r4", "r13", "r26", "last1", "last2", "growth", "growth13", "r13_last_year",
            "zero_share", "cv", "age", "weeks_since_sale", "log_price", "price_vs_dept", "dept", "cat",
            "dept_growth", "store_growth",
        ]
        anchors = [f"same_week_{2 * w + 1}" for w in ANCHOR_HALF_WIDTHS] + ["two_years_5"]
        anchors += ["dept_same_week_1", "dept_same_week_5", "dept_two_years_5", "store_same_week_5"]
        anchor_cal = ["anchor_snap_days"] + [f"anchor_rel_{m}" for m in events.MAJOR]
        return origin + anchors + anchor_cal + ["horizon"] + self.drivers.names

    # ---------------------------------------------------------------- helpers
    def eligible(self, origin: int) -> np.ndarray:
        """Products forecast from this origin: on sale for at least MIN_HISTORY weeks, sold in the last 52."""
        lo = np.maximum(self.first, origin - 52)
        launched = self.first <= origin - MIN_HISTORY
        recent = np.zeros(self.n)
        ok = launched
        recent[ok] = self.cs[ok, origin] - self.cs[ok, lo[ok]]
        return launched & (recent > 0)

    def level(self, origin: int, rows: np.ndarray) -> np.ndarray:
        lo = np.maximum(self.first[rows], origin - 52)
        return (self.cs[rows, origin] - self.cs[rows, lo]) / (origin - lo)

    @staticmethod
    def _mean(cum: np.ndarray, rows: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
        """Mean over the inclusive index range [lo, hi] per element; NaN where the range is empty."""
        count = hi - lo + 1
        ok = count > 0
        lo_c, hi_c = np.where(ok, lo, 0), np.where(ok, hi, 0)
        if cum.ndim == 1:
            total = cum[hi_c + 1] - cum[lo_c]
        else:
            total = cum[rows, hi_c + 1] - cum[rows, lo_c]
        return np.where(ok, total / np.maximum(count, 1), np.nan)

    # ------------------------------------------------------------------ block
    def block(self, origin: int, horizons: np.ndarray, rows: np.ndarray | None = None):
        """Model rows for one origin.

        Returns X (len(rows) * len(horizons), n_features), the level per row,
        the target ratio (NaN where the target week is not in the data) and the
        product index and horizon of each row.
        """
        o = int(origin)
        horizons = np.asarray(horizons, dtype=np.int64)
        if rows is None:
            rows = np.flatnonzero(self.eligible(o))
        n_e, n_h = len(rows), len(horizons)
        first = self.first[rows]
        lo52 = np.maximum(first, o - 52)
        n52 = o - lo52
        level = (self.cs[rows, o] - self.cs[rows, lo52]) / n52

        def tail_mean(k: int) -> np.ndarray:
            lo = np.maximum(first, o - k)
            return (self.cs[rows, o] - self.cs[rows, lo]) / (o - lo)

        with np.errstate(divide="ignore", invalid="ignore"):
            # the year before the last 52 weeks
            lo_p, hi_p = np.maximum(first, o - 104), np.full(n_e, o - 53)
            n_p = hi_p - lo_p + 1
            prev = np.where(n_p >= MIN_HISTORY, self._mean(self.cs, rows, lo_p, hi_p), np.nan)
            prev = np.where(prev > 0, prev, np.nan)
            q_now = tail_mean(13)
            has_q = first <= o - 65
            q_ly = np.where(has_q, (self.cs[rows, max(o - 52, 0)] - self.cs[rows, max(o - 65, 0)]) / 13, np.nan)
            sq = (self.cs2[rows, o] - self.cs2[rows, lo52]) / n52
            cv = np.sqrt(np.maximum(sq - level**2, 0)) / level
            price = self.price[rows, o - 1]
            log_price = np.log(price)
            med = np.zeros(self.n_dept)
            for d in range(self.n_dept):
                in_d = self.dept[rows] == d
                med[d] = np.median(log_price[in_d]) if in_d.any() else 0.0
            origin_feats = np.column_stack(
                [
                    np.log1p(level),
                    tail_mean(4) / level,
                    q_now / level,
                    tail_mean(26) / level,
                    self.y[rows, o - 1] / level,
                    self.y[rows, o - 2] / level,
                    np.clip(np.log(level / prev), -3, 3),
                    np.clip(np.log((q_now + 0.1) / (q_ly + 0.1)), -3, 3),
                    q_ly / prev,
                    (self.cz[rows, o] - self.cz[rows, lo52]) / n52,
                    cv,
                    np.minimum(o - first, 260),
                    o - 1 - self.last_sale[rows, o - 1],
                    log_price,
                    log_price - med[self.dept[rows]],
                    self.dept[rows],
                    self.cat[rows],
                ]
            )

            # the same weeks one year (and two years) before the target week
            t = o + horizons - 1  # 0-based index of the target week
            t52 = t - 52  # always inside the last 52 known weeks
            hi_known = o - 1
            first_col = first[:, None]
            rows_col = rows[:, None]
            anchors = []
            for w in ANCHOR_HALF_WIDTHS:
                lo = np.maximum(t52[None, :] - w, first_col)
                hi = np.minimum(t52[None, :] + w, hi_known) + np.zeros_like(lo)
                anchors.append(self._mean(self.cs, rows_col, lo, hi) / level[:, None])
            lo = np.maximum(t52[None, :] - 52 - 2, first_col)
            hi = np.minimum(t52[None, :] - 52 + 2, hi_known) + np.zeros_like(lo)
            anchors.append(self._mean(self.cs, rows_col, lo, hi) / prev[:, None])

            dept_level = (self.dcs[:, o] - self.dcs[:, o - 52]) / 52 if o >= 52 else self.dcs[:, o] / o
            dept_prev = (self.dcs[:, o - 52] - self.dcs[:, o - 104]) / 52 if o >= 104 else np.full(self.n_dept, np.nan)
            store_level = (self.scs[o] - self.scs[max(o - 52, 0)]) / min(o, 52)
            store_prev = (self.scs[o - 52] - self.scs[o - 104]) / 52 if o >= 104 else np.nan
            d_idx = self.dept[rows]
            origin_feats = np.column_stack(
                [
                    origin_feats,
                    np.log(dept_level / dept_prev)[d_idx],
                    np.full(n_e, np.log(store_level / store_prev)),
                ]
            )
            zero_h = np.zeros(n_h, dtype=np.int64)
            dept_rows = np.arange(self.n_dept)[:, None]

            def dept_mean(center: np.ndarray, w: int) -> np.ndarray:
                lo = np.maximum(center - w, 0)[None, :] + np.zeros((self.n_dept, 1), dtype=np.int64)
                hi = np.minimum(center + w, hi_known)[None, :] + np.zeros((self.n_dept, 1), dtype=np.int64)
                out = self._mean(self.dcs, dept_rows, lo, hi)
                return np.where((center - w >= 0)[None, :], out, np.nan)

            d1 = dept_mean(t52, 0) / dept_level[:, None]
            d5 = dept_mean(t52, 2) / dept_level[:, None]
            d2y = dept_mean(t52 - 52, 2) / dept_prev[:, None]
            lo_s, hi_s = np.maximum(t52 - 2, 0), np.minimum(t52 + 2, hi_known)
            s5 = np.where(t52 - 2 >= 0, self._mean(self.scs, zero_h, lo_s, hi_s) / store_level, np.nan)
            anchors += [d1[d_idx], d5[d_idx], d2y[d_idx], np.broadcast_to(s5[None, :], (n_e, n_h))]

        cal = self.drivers.X
        names = self.drivers.names
        t52_c = np.clip(t52, 0, None)
        anchor_cal = [cal[t52_c, names.index("snap_days")]]
        anchor_cal += [cal[t52_c, names.index(f"rel_{m}")] for m in events.MAJOR]
        anchor_cal = np.column_stack(anchor_cal).astype(np.float32)
        anchor_cal[t52 < 0] = np.nan

        n_origin, n_anchor = origin_feats.shape[1], len(anchors)
        n_macro = 0 if self.macro is None else self.macro.shape[1]
        X = np.empty((n_e * n_h, n_origin + n_anchor + anchor_cal.shape[1] + 1 + cal.shape[1] + n_macro), dtype=np.float32)
        X[:, :n_origin] = np.repeat(origin_feats, n_h, axis=0)
        for k, a in enumerate(anchors):
            X[:, n_origin + k] = np.asarray(a, dtype=np.float32).reshape(-1)
        c0 = n_origin + n_anchor
        X[:, c0 : c0 + anchor_cal.shape[1]] = np.tile(anchor_cal, (n_e, 1))
        X[:, c0 + anchor_cal.shape[1]] = np.tile(horizons.astype(np.float32), n_e)
        c1 = c0 + anchor_cal.shape[1] + 1
        X[:, c1 : c1 + cal.shape[1]] = np.tile(cal[t], (n_e, 1))
        if n_macro:
            X[:, c1 + cal.shape[1] :] = self.macro[o]  # known on the day of the plan: the same for every product and week ahead

        target = np.full((n_e, n_h), np.nan)
        in_data = t < self.T
        target[:, in_data] = self.y[np.ix_(rows, t[in_data])] / level[:, None]
        return X, np.repeat(level, n_h), target.reshape(-1), np.repeat(rows, n_h), np.tile(horizons, n_e)


@dataclass(frozen=True)
class ModelConfig:
    max_iter: int = 300
    learning_rate: float = 0.06
    max_leaf_nodes: int = 63
    min_samples_leaf: int = 200
    l2_regularization: float = 1.0
    origin_step: int = 4  # every 4th origin contributes all 52 horizons
    dense_horizons: int = 1  # every origin contributes its first week, so one-week-ahead fits are in the training set
    long_share: float = 0.25  # share of the long-horizon rows kept (random, fixed seed)
    first_origin: int = 26
    seed: int = 20261201
    learner: str = "boosting_poisson"  # one of LEARNERS
    groups: tuple[str, ...] = BASE_GROUPS  # the groups of variables the learner may use

    def __post_init__(self):
        if self.learner not in LEARNERS:
            raise ValueError(f"unknown learner {self.learner!r}; choose from {', '.join(LEARNERS)}")
        chosen = tuple(self.groups)
        unknown = [g for g in chosen if g not in GROUPS]
        if unknown or not chosen or len(set(chosen)) != len(chosen):
            raise ValueError(f"groups must be a non-empty selection of {', '.join(GROUPS)} without repeats; got {list(chosen)}")
        object.__setattr__(self, "groups", tuple(g for g in GROUPS if g in chosen))  # one order for one selection


def cache_identity(cfg: ModelConfig) -> dict:
    """What a cache of forecasts must know about the model.

    A choice left at its default is not written, so forecasts cached before the choice existed stay valid.
    """
    out = {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.__dict__.items()}
    if out["learner"] == LEARNERS[0]:
        del out["learner"]
    if tuple(out["groups"]) == BASE_GROUPS:
        del out["groups"]
    return out


def used_columns(names: list[str], cfg: ModelConfig) -> list[int] | None:
    """Columns of the table of variables the learner is shown; None when it is shown all of them."""
    cols = group_columns(names)
    absent = [g for g in cfg.groups if not cols[g]]
    if absent:
        raise ValueError(f"the calibration uses {', '.join(absent)}, but the table of variables holds no such column")
    if all(g in cfg.groups for g in GROUPS if cols[g]):
        return None
    return sorted(j for g in cfg.groups for j in cols[g])


class PoissonGLM:
    """Poisson regression with a log link and a ridge penalty: linear in the variables on the log scale.

    The trees take the table of variables as it is. A regression cannot, so every step below is learned
    from the training rows and then applied unchanged to the rows that are forecast:

        a missing value becomes the column's median, and a 0/1 column says it was missing;
        a value beyond the column's GLM_TAIL or 1 - GLM_TAIL quantile is pulled in to that quantile
        (one extreme ratio must not decide a forecast through the exponential);
        numeric columns are brought to mean 0 and standard deviation 1, so one penalty fits them all;
        a categorical column becomes one 0/1 column per level seen in training.
    """

    def __init__(self, categorical: list[int], alpha: float = GLM_ALPHA, tail: float = GLM_TAIL):
        self.categorical, self.alpha, self.tail = list(categorical), alpha, tail

    def get_params(self) -> dict:
        return {"alpha": self.alpha, "tail": self.tail, "solver": "newton-cholesky", "max_iter": 200}

    def _design(self, X: np.ndarray, learn: bool) -> np.ndarray:
        """The table the regression sees, written into one array column by column (the tables are large)."""
        if learn:
            self.numeric_ = [j for j in range(X.shape[1]) if j not in self.categorical]
            self.levels_ = [np.unique(X[:, j][np.isfinite(X[:, j])]) for j in self.categorical]
            self.flagged_ = [k for k, j in enumerate(self.numeric_) if np.isnan(X[:, j]).any()]
            self.median_, self.low_, self.high_, self.mean_, self.spread_ = (np.zeros(len(self.numeric_)) for _ in range(5))
        n_numeric, n_flags = len(self.numeric_), len(self.flagged_)
        design = np.empty((X.shape[0], n_numeric + n_flags + sum(len(v) for v in self.levels_)), dtype=np.float32)
        flag_column = {k: n_numeric + f for f, k in enumerate(self.flagged_)}
        for k, j in enumerate(self.numeric_):
            column = design[:, k]
            column[:] = X[:, j]
            missing = np.isnan(column)
            if learn and not missing.all():
                self.low_[k], self.median_[k], self.high_[k] = np.quantile(column[~missing], [self.tail, 0.5, 1 - self.tail])
            if k in flag_column:
                design[:, flag_column[k]] = missing
            column[missing] = self.median_[k]
            np.clip(column, self.low_[k], self.high_[k], out=column)
            if learn:
                self.mean_[k] = column.mean(dtype=np.float64)
                spread = column.std(dtype=np.float64)
                self.spread_[k] = spread if spread > 0 else 1.0
            column -= self.mean_[k]
            column /= self.spread_[k]
        at = n_numeric + n_flags
        for j, values in zip(self.categorical, self.levels_):
            for value in values:
                design[:, at] = X[:, j] == value
                at += 1
        return design

    def fit(self, X: np.ndarray, y: np.ndarray, sample_weight: np.ndarray | None = None) -> "PoissonGLM":
        design = self._design(X, learn=True)
        self.model_ = PoissonRegressor(alpha=self.alpha, solver="newton-cholesky", max_iter=200)
        with warnings.catch_warnings():
            warnings.simplefilter("error")  # a fit that did not converge, or fell back to another solver, is not a result
            self.model_.fit(design, y, sample_weight=sample_weight)
        self.n_columns_ = int(design.shape[1])
        self.n_iter_ = int(self.model_.n_iter_)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        return self.model_.predict(self._design(X, learn=False))


def training_set(fb: FeatureBuilder, cutoff: int, cfg: ModelConfig):
    """Rows whose origin and target week both lie before `cutoff` (the number of known weeks)."""
    rng = np.random.default_rng(cfg.seed + cutoff)
    Xs, ws, ys = [], [], []
    for o in range(cfg.first_origin, cutoff):
        max_h = min(HORIZON, cutoff - o)
        full = (cutoff - o) % cfg.origin_step == 0
        horizons = np.arange(1, (max_h if full else min(max_h, cfg.dense_horizons)) + 1)
        X, level, target, _, h = fb.block(o, horizons)
        keep = np.ones(len(target), dtype=bool)
        if full:
            keep = (h <= cfg.dense_horizons) | (rng.random(len(target)) < cfg.long_share)
        keep &= np.isfinite(target)
        Xs.append(X[keep])
        ws.append(level[keep])
        ys.append(target[keep])
    X = np.concatenate(Xs)
    del Xs
    w, y = np.concatenate(ws), np.concatenate(ys)
    return X, y, w / w.mean()


def estimator(cfg: ModelConfig, categorical: list[int]):
    """The model before it is fitted.

    boosting_poisson   boosted trees on binned variables, Poisson loss (log link), a fixed number of trees
    boosting_squared   the same trees with a squared error on sales / level
    glm_poisson        Poisson regression with a log link and a ridge penalty (PoissonGLM)
    """
    if cfg.learner == "glm_poisson":
        return PoissonGLM(categorical)
    return HistGradientBoostingRegressor(
        loss="poisson" if cfg.learner == "boosting_poisson" else "squared_error",
        max_iter=cfg.max_iter,
        learning_rate=cfg.learning_rate,
        max_leaf_nodes=cfg.max_leaf_nodes,
        min_samples_leaf=cfg.min_samples_leaf,
        l2_regularization=cfg.l2_regularization,
        categorical_features=categorical,
        early_stopping=False,
        random_state=cfg.seed,
    )


def fit(fb: FeatureBuilder, cutoff: int, cfg: ModelConfig):
    X, y, w = training_set(fb, cutoff, cfg)
    use = used_columns(fb.names, cfg)
    names, categorical = fb.names, fb.categorical
    if use is not None:  # the learner never sees the variables of a group that was left out
        X = X[:, use]
        names = [fb.names[j] for j in use]
        categorical = [use.index(j) for j in fb.categorical if j in use]
    # A short history leaves some variables without a single value (nothing two years back yet).
    # The trees cannot use such a column, and scikit-learn cannot bin it, so it becomes a constant.
    empty = np.isnan(X).all(axis=0)
    X[:, empty] = 0.0
    model = estimator(cfg, categorical)
    model.fit(X, y, sample_weight=w)
    model.n_rows_ = int(len(y))
    model.empty_columns_ = [names[j] for j in np.flatnonzero(empty)]
    model.columns_ = use
    return model


def raw_predict(model, X: np.ndarray) -> np.ndarray:
    """The model's multiplier of the level for rows of the full table of variables; never below zero."""
    use = getattr(model, "columns_", None)
    return np.maximum(model.predict(X if use is None else X[:, use]), 0.0)


def predict(model, fb: FeatureBuilder, origin: int, horizons: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Forecast in units from one origin. Returns (product rows, forecast of shape (len(rows), len(horizons)))."""
    horizons = np.arange(1, HORIZON + 1) if horizons is None else np.asarray(horizons)
    X, level, _, rows, _ = fb.block(origin, horizons)
    pred = raw_predict(model, X) * level
    return rows.reshape(-1, len(horizons))[:, 0], pred.reshape(-1, len(horizons))


def fitted_one_week(model, fb: FeatureBuilder, first_origin: int, last_origin: int) -> np.ndarray:
    """One-week-ahead predictions for weeks first_origin+1 .. last_origin+1 (1-based); NaN where not forecast."""
    out = np.full((fb.n, fb.T), np.nan)
    one = np.array([1])
    for o in range(first_origin, last_origin + 1):
        if o >= fb.T:
            break
        rows, pred = predict(model, fb, o, one)
        out[rows, o] = pred[:, 0]
    return out
