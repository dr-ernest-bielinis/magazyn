"""Stress test of the plan model: the size of the training sample, and the bound on weekly forecasts.

    python checks/sample_size.py <M5 folder or zip> <results folder>

The final model learns from every week of the data, but not from every
possible training row: rows further than one week ahead are sampled
(ModelConfig.long_share). This script asks whether that matters. It takes the
last test fold (the plan for the final 52 weeks of the data, made by a model
that knows nothing of them) and fits it three times: with half, with the same
and with twice the share of long-horizon rows. The samples are nested: a
larger one contains the smaller ones.

Every run is measured twice: as the model returns it, and with the bound of
plausibility of the pipeline (no weekly forecast above `forecast_cap` times
the product's highest week so far). The run with the pipeline's own share must
reproduce the cached forecasts exactly.

Writes <results folder>/sample_size.json and prints a table. Three model fits:
about 15 minutes on two CPU cores; the largest one needs about 6 GB of memory,
so run nothing heavy beside it.
"""

from __future__ import annotations

import dataclasses
import gc
import json
import sys
import time
from pathlib import Path

import numpy as np

from magazyn import planrun as pr, yearmodel as ym, yearshape as ys

H = ym.HORIZON
SHARES = (0.5, 1.0, 2.0)  # multiples of the share the pipeline uses


def main(m5: Path, res_dir: Path) -> None:
    cfg = pr.PlanConfig()
    prep = pr.prepare(m5, cfg)
    fb, T = prep.fb, prep.panel.n_weeks
    y = fb.y
    origin = T - H
    ids = prep.panel.meta["item_id"].to_numpy()
    cached = next(iter(sorted((res_dir / "cache").glob("plan_*.npz"), key=lambda p: p.stat().st_mtime, reverse=True)), None)
    reference = None
    if cached is not None:
        with np.load(cached) as z:
            if int(z["origins"][-1]) == origin:
                reference = z["test"][-1]
    design = ys.calendar_design(prep.drivers)
    change, profile, _ = ys.department_changes(y, fb.dept, len(prep.dept_names), origin, design, cfg.ridge)
    record = y[:, :origin].max(axis=1)  # highest weekly sales of every product before the plan

    def measures(model_forecast: np.ndarray) -> dict:
        """The fold measured as the pipeline measures it: shaped, then compared with the sales of the tested year."""
        in_plan = np.isfinite(model_forecast[:, 0])
        comparable = in_plan & (fb.first <= origin - H)
        shaped, _ = ys.shape_year(model_forecast, y[:, origin - H : origin], in_plan, comparable, fb.dept, change, profile)
        actual, forecast = y[in_plan, origin:], shaped[in_plan]
        a_year, f_year = actual.sum(axis=1), pr.yearly(forecast)
        a_week, f_week = actual.sum(axis=0), forecast.sum(axis=0)
        worst = int(np.argmax(f_year - a_year))
        return {
            "r2_year": pr.r2(a_year, f_year), "wape_year": pr.wape(a_year, f_year),
            "mape_week_store": pr.mape(a_week, f_week), "r2_week_store": pr.r2(a_week, f_week),
            "year_error_store": abs(f_week.sum() / a_week.sum() - 1),
            "largest_overforecast": {"product": str(ids[np.flatnonzero(in_plan)[worst]]), "forecast": float(f_year[worst]), "sold": float(a_year[worst])},
        }

    out = {
        "origin": origin, "plan_start": str(prep.drivers.weeks["week_start"].iloc[origin]), "products": int(fb.eligible(origin).sum()),
        "long_share_of_the_pipeline": cfg.model.long_share, "forecast_cap": cfg.forecast_cap, "runs": [],
    }
    for multiple in SHARES:
        share = cfg.model.long_share * multiple
        t0 = time.time()
        model = ym.fit(fb, origin, dataclasses.replace(cfg.model, long_share=share))
        rows, pred = ym.predict(model, fb, origin)
        raw = np.full((fb.n, H), np.nan)
        raw[rows] = pred
        with np.errstate(invalid="ignore"):
            over = raw > cfg.forecast_cap * record[:, None]
        bounded = np.where(over, cfg.forecast_cap * record[:, None], raw)
        run = {
            "long_share": share, "multiple": multiple, "rows": int(model.n_rows_), "seconds": round(time.time() - t0),
            "as_returned": measures(raw), "bounded": measures(bounded),
            "weeks_bounded": int(over.sum()), "products_bounded": int(over.any(axis=1).sum()),
        }
        if multiple == 1.0 and reference is not None:
            run["reproduces_the_cache"] = bool(np.array_equal(raw, reference, equal_nan=True))
        out["runs"].append(run)
        m, b = run["as_returned"], run["bounded"]
        print(f"sample x{multiple:g}: {run['rows']:,} rows, {run['seconds']} s | as returned: R2 {m['r2_year']:.3f}, error {m['wape_year']:.3f}, "
              f"weekly store error {m['mape_week_store']:.3f}, weekly store R2 {m['r2_week_store']:.3f} | "
              f"bounded ({run['weeks_bounded']} weeks of {run['products_bounded']} products): "
              f"R2 {b['r2_year']:.3f}, error {b['wape_year']:.3f}, weekly store error {b['mape_week_store']:.3f}, "
              f"weekly store R2 {b['r2_week_store']:.3f}", flush=True)
        worst = m["largest_overforecast"]
        print(f"    largest over-forecast as returned: {worst['product']}, {worst['forecast']:,.0f} forecast, {worst['sold']:,.0f} sold", flush=True)
        (res_dir / "sample_size.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        del model, raw, bounded, over
        gc.collect()  # the next fit is larger: give its memory back first
    print(f"Wrote {res_dir / 'sample_size.json'}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
