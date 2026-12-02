"""Rolling-origin forecasts for every eligible series.

Five local models (statsforecast) and one global gradient-boosting model
(scikit-learn, driven by mlforecast) are run through the same rolling-origin
design: at each weekly origin a model sees the data up to that week only and
forecasts the next P weeks, where P is the protection interval of the
replenishment policy (lead time + review period).

    SNaive       seasonal naive, same week last year (benchmark)
    MA           moving average of the last `ma_window` weeks (benchmark)
    ETS          automatic exponential smoothing (Hyndman & Khandakar, 2008)
    CrostonSBA   Croston's method with the Syntetos-Boylan correction
    TSB          Teunter-Syntetos-Babai, updates the demand probability every period
    GBM          histogram gradient boosting, Poisson loss, one model for all series

The cheap models are re-estimated at every origin. ETS and GBM are re-estimated
every `refit_local` / `refit_global` origins and only updated with the new
observations in between; `study.py` measures what that choice costs
(Spiliotis & Petropoulos, 2024; Zanotti, 2025, 2026).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import Config
from .data import Panel

CHEAP_MODELS = ("SNaive", "MA", "CrostonSBA", "TSB")  # re-estimated at every origin
BENCHMARKS = ("SNaive", "MA")  # simple reference forecasts
LOCAL_MODELS = (*CHEAP_MODELS, "ETS")
GLOBAL_MODEL = "GBM"
MODELS = ("SNaive", "MA", "ETS", "CrostonSBA", "TSB", GLOBAL_MODEL)


@dataclass
class Design:
    """Rolling-origin layout. Weeks are 1-based (t); array columns are t - 1."""

    T: int  # last full week in the data
    P: int  # forecast horizon = protection interval
    n_cal: int
    n_test: int
    origins: np.ndarray  # last observed week of each window, length n_cal + n_test

    @property
    def n_windows(self) -> int:
        return self.n_cal + self.n_test

    @property
    def decision_weeks(self) -> np.ndarray:
        """Week in which the replenishment decision of each window is taken."""
        return self.origins + 1

    @property
    def cal(self) -> slice:
        return slice(0, self.n_cal)

    @property
    def test(self) -> slice:
        return slice(self.n_cal, self.n_windows)

    @property
    def n_cal_scores(self) -> int:
        """Calibration windows whose P target weeks all lie before the first test decision week."""
        return self.n_cal - self.P + 1

    @property
    def first_test_week(self) -> int:
        return int(self.decision_weeks[self.n_cal])

    def target_cols(self) -> np.ndarray:
        """(n_windows, P) array of 0-based columns forecast in each window."""
        return self.origins[:, None] + np.arange(self.P)[None, :]


def make_design(n_weeks: int, cfg: Config) -> Design:
    P = cfg.protection_weeks
    n = cfg.n_cal + cfg.n_test
    last_origin = n_weeks - P
    origins = np.arange(last_origin - n + 1, last_origin + 1)
    if origins[0] - cfg.min_history_weeks < 1:
        raise ValueError(
            f"Not enough weeks: {n_weeks} available, "
            f"{n + P + cfg.min_history_weeks} needed for this design."
        )
    return Design(T=n_weeks, P=P, n_cal=cfg.n_cal, n_test=cfg.n_test, origins=origins)


def first_sale_col(units: np.ndarray) -> np.ndarray:
    """0-based column of the first non-zero sale; -1 when the series never sells."""
    has = units > 0
    first = has.argmax(axis=1)
    first[~has.any(axis=1)] = -1
    return first


def fill_price(price: np.ndarray) -> tuple[np.ndarray, int]:
    """Carry the last known price forward over gaps; returns the count of filled cells.

    Leading NaN (item not listed yet) stay NaN.
    """
    df = pd.DataFrame(price)
    filled = df.ffill(axis=1).to_numpy()
    n_filled = int(np.isnan(price).sum() - np.isnan(filled).sum())
    return filled, n_filled


def _long_frame(panel: Panel, rows: np.ndarray, first: np.ndarray, price: np.ndarray) -> pd.DataFrame:
    """Long table for the forecasting libraries: one row per series x week from its first sale."""
    T = panel.n_weeks
    weeks = panel.weeks
    meta = panel.meta.iloc[rows].reset_index(drop=True)
    dept_code = pd.Categorical(meta["dept_id"]).codes
    cat_code = pd.Categorical(meta["cat_id"]).codes
    store_code = pd.Categorical(meta["store_id"]).codes
    snap = {s: weeks[f"snap_{s}"].to_numpy(dtype=float) for s in meta["state_id"].unique() if f"snap_{s}" in weeks}
    event_days = weeks["event_days"].to_numpy(dtype=float)
    weekofyear = weeks["weekofyear"].to_numpy(dtype=float)
    month = weeks["month"].to_numpy(dtype=float)

    parts = []
    for k, i in enumerate(rows):
        f = int(first[i])
        p = price[i, f:]
        # relative price: this week's price against the mean of the previous 13 weeks
        prev = pd.Series(price[i]).shift(1).rolling(13, min_periods=4).mean().to_numpy()[f:]
        state = meta["state_id"].iloc[k]
        parts.append(
            pd.DataFrame(
                {
                    "unique_id": meta["uid"].iloc[k],
                    "ds": np.arange(f + 1, T + 1),
                    "y": panel.units[i, f:],
                    "price": p,
                    "price_rel": p / prev,
                    "snap_days": snap.get(state, np.zeros(T))[f:],
                    "event_days": event_days[f:],
                    "weekofyear": weekofyear[f:],
                    "month": month[f:],
                    "dept_code": float(dept_code[k]),
                    "cat_code": float(cat_code[k]),
                    "store_code": float(store_code[k]),
                }
            )
        )
    return pd.concat(parts, ignore_index=True)


def _to_cube(cv: pd.DataFrame, uids: pd.Series, design: Design, col: str) -> np.ndarray:
    """Cross-validation output -> (n_series, n_windows, P) array in the order of `uids`."""
    cv = cv.sort_values(["unique_id", "cutoff", "ds"])
    expected = len(uids) * design.n_windows * design.P
    if len(cv) != expected:
        raise ValueError(f"{col}: {len(cv)} forecast rows, expected {expected}")
    order = pd.Categorical(cv["unique_id"], categories=sorted(uids)).codes
    if (order < 0).any():
        raise ValueError("unknown series in forecast output")
    cube_sorted = cv[col].to_numpy(dtype=float).reshape(len(uids), design.n_windows, design.P)
    pos = pd.Series(np.arange(len(uids)), index=sorted(uids)).loc[uids.to_numpy()].to_numpy()
    cube = cube_sorted[pos]
    cut = cv["cutoff"].to_numpy().reshape(len(uids), design.n_windows, design.P)[0, :, 0]
    if not np.array_equal(cut, design.origins):
        raise ValueError("forecast origins do not match the design")
    return cube


def build_frame(panel: Panel, rows: np.ndarray) -> tuple[pd.DataFrame, pd.Series]:
    """Long table for the forecasting libraries and the series ids in the order of `rows`."""
    first = first_sale_col(panel.units)
    price, _ = fill_price(panel.price)
    df = _long_frame(panel, rows, first, price)
    uids = panel.meta["uid"].iloc[rows].reset_index(drop=True)
    return df, uids


def sub_design(design: Design, n_windows: int) -> Design:
    """The first `n_windows` origins of `design` as a design of their own (used by the retraining study)."""
    origins = design.origins[:n_windows]
    return Design(T=int(origins[-1]) + design.P, P=design.P, n_cal=n_windows, n_test=0, origins=origins)


def _finish(cubes: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    for m, cube in cubes.items():
        if np.isnan(cube).any():
            raise ValueError(f"{m} produced {int(np.isnan(cube).sum())} missing forecasts")
        cubes[m] = np.clip(cube, 0.0, None)
    return cubes


def _window(df: pd.DataFrame, design: Design) -> tuple[pd.DataFrame, dict]:
    """Rows up to the last target week of `design` and the cross-validation arguments."""
    return df[df["ds"] <= design.T], dict(h=design.P, n_windows=design.n_windows, step_size=1)


def forecast_cheap(df: pd.DataFrame, uids: pd.Series, design: Design, cfg: Config) -> dict[str, np.ndarray]:
    """Seasonal naive, moving average, Croston SBA and TSB, re-estimated at every origin."""
    from statsforecast import StatsForecast
    from statsforecast.models import TSB, CrostonSBA, SeasonalNaive, WindowAverage

    data, kw = _window(df, design)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sf = StatsForecast(
            models=[
                SeasonalNaive(season_length=52, alias="SNaive"),
                WindowAverage(window_size=cfg.ma_window, alias="MA"),
                CrostonSBA(alias="CrostonSBA"),
                TSB(alpha_d=cfg.tsb_alpha_d, alpha_p=cfg.tsb_alpha_p, alias="TSB"),
            ],
            freq=1,
            n_jobs=cfg.n_jobs,
        )
        cv = sf.cross_validation(df=data[["unique_id", "ds", "y"]], refit=True, **kw)
    return _finish({m: _to_cube(cv, uids, design, m) for m in CHEAP_MODELS})


def forecast_ets(df: pd.DataFrame, uids: pd.Series, design: Design, cfg: Config, refit: int) -> dict[str, np.ndarray]:
    """Automatic ETS; form and parameters re-estimated every `refit` origins."""
    from statsforecast import StatsForecast
    from statsforecast.models import AutoETS

    data, kw = _window(df, design)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sf = StatsForecast(models=[AutoETS(season_length=1, alias="ETS")], freq=1, n_jobs=cfg.n_jobs)
        cv = sf.cross_validation(df=data[["unique_id", "ds", "y"]], refit=refit, **kw)
    return _finish({"ETS": _to_cube(cv, uids, design, "ETS")})


def forecast_gbm(df: pd.DataFrame, uids: pd.Series, design: Design, cfg: Config, refit: int) -> dict[str, np.ndarray]:
    """One gradient-boosting model for all series; re-trained every `refit` origins."""
    from mlforecast import MLForecast
    from mlforecast.lag_transforms import RollingMean, RollingStd
    from sklearn.ensemble import HistGradientBoostingRegressor

    data, kw = _window(df, design)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        gbm = HistGradientBoostingRegressor(
            loss="poisson",
            learning_rate=cfg.gbm_learning_rate,
            max_iter=cfg.gbm_max_iter,
            max_leaf_nodes=cfg.gbm_max_leaf_nodes,
            min_samples_leaf=cfg.gbm_min_samples_leaf,
            early_stopping=False,
            random_state=cfg.seed,
        )
        mlf = MLForecast(
            models={GLOBAL_MODEL: gbm},
            freq=1,
            lags=list(cfg.gbm_lags),
            lag_transforms={1: [RollingMean(4), RollingMean(13), RollingMean(26), RollingStd(13)]},
        )
        cv = mlf.cross_validation(
            df=data,
            static_features=["dept_code", "cat_code", "store_code"],
            refit=refit,
            dropna=False,
            **kw,
        )
    return _finish({GLOBAL_MODEL: _to_cube(cv, uids, design, GLOBAL_MODEL)})


JOBS = {
    # job name -> (function, models it returns, config fields that change its output)
    "cheap": (forecast_cheap, CHEAP_MODELS, ("ma_window", "tsb_alpha_d", "tsb_alpha_p")),
    "ETS": (forecast_ets, ("ETS",), ()),
    "GBM": (
        forecast_gbm,
        (GLOBAL_MODEL,),
        ("gbm_lags", "gbm_max_iter", "gbm_learning_rate", "gbm_max_leaf_nodes", "gbm_min_samples_leaf", "seed"),
    ),
}


def cache_file(cache_dir, job: str, design: Design, cfg: Config, data_id: str, refit: int | None = None):
    """Cache path of one forecasting job; the name changes with anything that changes the forecasts."""
    import hashlib
    import json
    from pathlib import Path

    payload = {
        "job": job,
        "refit": refit,
        "P": design.P,
        "origins": [int(design.origins[0]), int(design.origins[-1])],
        "params": {k: getattr(cfg, k) for k in JOBS[job][2]},
        "data": data_id,
    }
    key = hashlib.sha1(json.dumps(payload, sort_keys=True, default=list).encode()).hexdigest()[:16]
    tag = job if refit is None else f"{job}_r{refit}"
    return Path(cache_dir) / f"fc_{tag}_{key}.npz"


def run_job(
    job: str,
    df: pd.DataFrame,
    uids: pd.Series,
    design: Design,
    cfg: Config,
    refit: int | None = None,
    cache_dir=None,
    data_id: str = "",
    log=print,
) -> tuple[dict[str, np.ndarray], float | None]:
    """Run one forecasting job or load it from the cache.

    Returns the cubes and the seconds the computation took (None when loaded from the cache).
    """
    import time

    fn, models, _ = JOBS[job]
    path = cache_file(cache_dir, job, design, cfg, data_id, refit) if cache_dir is not None else None
    if path is not None and path.exists():
        with np.load(path) as z:
            cubes = {m: z[m] for m in models}
            seconds = float(z["seconds"]) if "seconds" in z else None
        log(f"    {path.name}: loaded from cache")
        return cubes, seconds
    t0 = time.perf_counter()
    cubes = fn(df, uids, design, cfg) if refit is None else fn(df, uids, design, cfg, refit)
    seconds = time.perf_counter() - t0
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, seconds=np.float64(seconds), **cubes)
    return cubes, seconds


def run_forecasts(
    panel: Panel, rows: np.ndarray, design: Design, cfg: Config, log=print, cache_dir=None, data_id: str = ""
) -> dict[str, np.ndarray]:
    """Forecast cubes (n_series, n_windows, P) for every model, clipped at zero."""
    df, uids = build_frame(panel, rows)
    out: dict[str, np.ndarray] = {}
    log("  local models re-estimated every week: seasonal naive, moving average, Croston SBA, TSB")
    out.update(run_job("cheap", df, uids, design, cfg, None, cache_dir, data_id, log)[0])
    log(f"  local model: ETS (re-estimated every {cfg.refit_local} weeks)")
    out.update(run_job("ETS", df, uids, design, cfg, cfg.refit_local, cache_dir, data_id, log)[0])
    log(f"  global model: gradient boosting (re-trained every {cfg.refit_global} weeks)")
    out.update(run_job("GBM", df, uids, design, cfg, cfg.refit_global, cache_dir, data_id, log)[0])
    return {m: out[m] for m in MODELS}
