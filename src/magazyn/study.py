"""Retraining study: how often do the forecasting models have to be re-estimated?

The design follows Zanotti (2026, arXiv:2506.05776). The rolling-origin
evaluation is repeated under several retraining scenarios r: the model is
re-estimated after every r new weeks and only fed the new observations in
between. r = 1 (re-estimate every week) is the baseline. Every scenario gets
four scores:

    RMSSE   point accuracy            (Makridakis et al., 2022)
    SMQL    probabilistic accuracy    scaled multi-quantile (pinball) loss
    sMAPC   point stability           (Van Belle, Crevits & Verbeke, 2023)
    SMQC    probabilistic stability   scaled multi-quantile change (Zanotti, 2026)

Stability is "vertical": how much the forecast for one target week changes
between two consecutive origins. Quantile forecasts come from split-conformal
offsets around the point forecast, as in the paper; the quantile levels are the
service levels of the replenishment policy, because those are the quantiles the
stock decision uses.

Everything happens inside the calibration year, so the test year stays
untouched: the first half of the year fits the conformal offsets, the second
half scores the scenarios.
"""

from __future__ import annotations

import json
import math
import os
import platform
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

import numpy as np

from . import __version__
from .config import Config
from .data import load_m5
from .forecast import GLOBAL_MODEL, build_frame, cache_file, run_job, sub_design
from .inventory import calibrate
from .metrics import pinball, rmsse
from .pipeline import _round, data_identity, prepare

FAMILIES = {GLOBAL_MODEL: "global", "ETS": "local"}  # job name -> kind of model


# ------------------------------------------------------------------ metrics


def consecutive_pairs(cube: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Forecasts of the same target weeks made at two consecutive origins.

    `cube` is (..., windows, P) with one window per weekly origin. Step j of
    window w and step j + 1 of window w - 1 aim at the same week. Returns
    (new, old), each (..., windows - 1, P - 1).
    """
    if cube.shape[-1] < 2:
        raise ValueError("stability needs a horizon of at least two steps")
    return cube[..., 1:, :-1], cube[..., :-1, 1:]


def smapc(cube: np.ndarray) -> np.ndarray:
    """Symmetric mean absolute percentage change per series, in percent (0 = perfectly stable, 200 = maximum)."""
    new, old = consecutive_pairs(cube)
    denom = np.abs(new) + np.abs(old)
    change = np.divide(np.abs(new - old), denom, out=np.zeros_like(denom, dtype=float), where=denom > 0)
    return 200.0 * change.mean(axis=(-2, -1))


def step_quantiles(
    cube: np.ndarray, y: np.ndarray, fit: slice, score: slice, groups: np.ndarray, pattern: np.ndarray, levels
) -> np.ndarray:
    """Split-conformal quantile forecasts for the scoring windows, shape (K, n, windows, P).

    For every horizon step the errors of the `fit` windows are scaled by the
    series' own error size and pooled by group; the conformal quantile of the
    pooled scores, times the scale, is added to the point forecast.
    """
    n, _, P = cube.shape
    scored = cube[:, score, :]
    out = np.empty((len(levels), n, scored.shape[1], P))
    for j in range(P):
        cal = calibrate((y - cube)[:, fit, j], groups, pattern, levels)
        offset = cal.q_series * cal.scale[:, None]  # (n, K)
        out[:, :, :, j] = scored[None, :, :, j] + offset.T[:, :, None]
    return np.clip(out, 0.0, None)


def smql(quantiles: np.ndarray, y: np.ndarray, levels, mae_scale: np.ndarray) -> np.ndarray:
    """Scaled multi-quantile loss per series: mean pinball loss over the levels, divided by the in-sample scale."""
    loss = np.mean([pinball(y, quantiles[k], tau).mean(axis=(-2, -1)) for k, tau in enumerate(levels)], axis=0)
    return loss / mae_scale


def smqc(quantiles: np.ndarray, levels, mae_scale: np.ndarray) -> np.ndarray:
    """Scaled multi-quantile change per series.

    The pinball loss with the previous origin's quantile in the place of the
    observation: it is zero when the quantile forecast for a week does not move
    between two consecutive origins.
    """
    new, old = consecutive_pairs(quantiles)  # (K, n, windows - 1, P - 1)
    change = np.mean([pinball(old[k], new[k], tau).mean(axis=(-2, -1)) for k, tau in enumerate(levels)], axis=0)
    return change / mae_scale


def relative_change(a: np.ndarray, b: np.ndarray, n_boot: int, seed: int, ci: float = 0.95) -> dict[str, float]:
    """mean(a) / mean(b) - 1 with a paired bootstrap interval over series."""
    ok = np.isfinite(a) & np.isfinite(b)
    a, b = a[ok], b[ok]
    point = float(a.mean() / b.mean() - 1.0)
    rng = np.random.default_rng(seed)
    draws = np.empty(n_boot)
    for start in range(0, n_boot, 200):
        idx = rng.integers(0, len(a), size=(min(200, n_boot - start), len(a)))
        draws[start : start + len(idx)] = a[idx].mean(axis=1) / b[idx].mean(axis=1) - 1.0
    lo, hi = np.quantile(draws, [(1 - ci) / 2, 1 - (1 - ci) / 2])
    return {"point": point, "lo": float(lo), "hi": float(hi)}


def choose_scenario(scenarios: list[dict], tolerance: float) -> int:
    """The least frequent retraining whose accuracy loss against the baseline stays within the tolerance.

    Both accuracy scores count: point (RMSSE) and probabilistic (SMQL).
    """
    ok = [s["r"] for s in scenarios if s["rel"]["rmsse"]["point"] <= tolerance and s["rel"]["smql"]["point"] <= tolerance]
    return max(ok) if ok else min(s["r"] for s in scenarios)


# ---------------------------------------------------------------------- run


def run_study(
    m5_path: str | Path,
    cfg: Config = Config(),
    out_dir: str | Path = "results",
    families: tuple[str, ...] = tuple(FAMILIES),
    log=print,
) -> dict:
    """Score every retraining scenario of `cfg.study_scenarios` and write `retraining.json`."""
    t_start = time.time()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    scenarios = tuple(sorted(cfg.study_scenarios))
    if scenarios[0] != 1:
        raise ValueError("the scenarios must include r = 1, the baseline of weekly re-estimation")
    for fam in families:
        if fam not in FAMILIES:
            raise ValueError(f"unknown model family {fam!r}; choose from {tuple(FAMILIES)}")

    log("1/3 reading M5 files")
    panel = load_m5(m5_path, cfg.stores)
    prep = prepare(panel, cfg)
    design = sub_design(prep.design, cfg.n_cal)  # the calibration year only
    if design.P < 2:
        raise ValueError("the study needs a protection interval of at least two weeks")
    n_fit = cfg.n_cal // 2
    fit, score = slice(0, n_fit), slice(n_fit, cfg.n_cal)
    levels = cfg.service_levels
    y = prep.units[:, design.target_cols()]  # (n, n_cal, P)
    data_id = data_identity(panel, prep.rows)
    df, uids = build_frame(panel, prep.rows)
    cache_dir = out_dir / "cache"
    log(f"    {len(prep.rows)} series, {cfg.n_cal} weekly origins, scenarios r = {list(scenarios)}")

    out_families: dict = {}
    consistency: dict = {}
    for step, fam in enumerate(families, start=2):
        log(f"{step}/{len(families) + 1} {fam}: one rolling-origin run per scenario")
        per_series: dict[int, dict[str, np.ndarray]] = {}
        seconds: dict[int, float | None] = {}
        for r in scenarios:
            log(f"  r = {r}: {math.ceil(cfg.n_cal / r)} estimation(s)")
            cubes, seconds[r] = run_job(fam, df, uids, design, cfg, r, cache_dir, data_id, log)
            cube = cubes[fam]
            q = step_quantiles(cube, y, fit, score, prep.groups, prep.pattern, levels)
            per_series[r] = {
                "rmsse": rmsse(y[:, score], cube[:, score], prep.scale),
                "smapc": smapc(cube[:, score]),
                "smql": smql(q, y[:, score], levels, prep.mae_scale),
                "smqc": smqc(q, levels, prep.mae_scale),
            }
            # the scenario the main run uses must reproduce the main run's forecasts for these weeks
            refit_main = cfg.refit_global if fam == GLOBAL_MODEL else cfg.refit_local
            main_file = cache_file(cache_dir, fam, prep.design, cfg, data_id, refit_main)
            if r == refit_main and main_file.exists():
                with np.load(main_file) as z:
                    consistency[fam] = bool(np.allclose(z[fam][:, : cfg.n_cal], cube, rtol=1e-6, atol=1e-8))

        valid = np.isfinite(prep.scale) & (prep.mae_scale > 0)
        rows = []
        for r in scenarios:
            m = per_series[r]
            rows.append(
                {
                    "r": r,
                    "fits": math.ceil(cfg.n_cal / r),
                    "seconds": seconds[r],
                    **{k: float(np.mean(v[valid])) for k, v in m.items()},
                    "rel": {
                        k: relative_change(v[valid], per_series[1][k][valid], cfg.n_boot, cfg.seed) for k, v in m.items()
                    },
                }
            )
        out_families[fam] = {
            "kind": FAMILIES[fam],
            "scenarios": rows,
            "chosen_r": choose_scenario(rows, cfg.study_tolerance),
            "main_run_r": cfg.refit_global if fam == GLOBAL_MODEL else cfg.refit_local,
            "n_series_scored": int(valid.sum()),
        }

    dec = design.decision_weeks
    wk = lambda t: str(panel.weeks["week_start"].iloc[int(t) - 1].date())  # noqa: E731
    wk_end = lambda t: str(panel.weeks["week_end"].iloc[int(t) - 1].date())  # noqa: E731
    result = {
        "meta": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
            "runtime_seconds": round(time.time() - t_start, 1),
            "package_version": __version__,
            "python": platform.python_version(),
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
            "libraries": {p: version(p) for p in ("scikit-learn", "statsforecast", "mlforecast")},
        },
        "design": {
            "stores": list(panel.source["stores_used"]),
            "n_series": int(len(prep.rows)),
            "scenarios": list(scenarios),
            "horizon_weeks": design.P,
            "levels": list(levels),
            "tolerance": cfg.study_tolerance,
            "n_fit": n_fit,
            "n_score": cfg.n_cal - n_fit,
            "fit_weeks": [wk(dec[0]), wk_end(dec[n_fit - 1])],
            "score_weeks": [wk(dec[n_fit]), wk_end(dec[-1])],
            "n_boot": cfg.n_boot,
        },
        "families": out_families,
        "matches_main_run": consistency,
    }
    (out_dir / "retraining.json").write_text(json.dumps(_round(result), ensure_ascii=False, allow_nan=False))
    log(f"done in {result['meta']['runtime_seconds']} s -> {out_dir / 'retraining.json'}")
    return result
