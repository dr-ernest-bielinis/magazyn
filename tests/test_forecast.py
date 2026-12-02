import numpy as np
import pytest

from magazyn.config import Config
from magazyn.data import Panel, load_m5
from magazyn.forecast import MODELS, fill_price, first_sale_col, make_design, run_forecasts


def test_design_layout():
    cfg = Config(n_cal=52, n_test=52)
    d = make_design(277, cfg)  # the M5 file has 277 full weeks
    assert d.P == 2 and d.n_windows == 104
    assert d.origins[-1] == 275 and d.origins[0] == 172
    assert d.decision_weeks[-1] == 276 and d.first_test_week == 225
    assert d.n_cal_scores == 51
    assert d.target_cols()[-1].tolist() == [275, 276]  # 0-based columns of weeks 276 and 277
    with pytest.raises(ValueError):
        make_design(150, cfg)


def test_first_sale_and_price_fill():
    units = np.array([[0, 0, 3, 0], [0, 0, 0, 0], [1, 0, 0, 0]], dtype=float)
    assert first_sale_col(units).tolist() == [2, -1, 0]
    price = np.array([[np.nan, 2.0, np.nan, 3.0]])
    filled, n = fill_price(price)
    assert n == 1 and np.isnan(filled[0, 0]) and filled[0, 2] == 2.0


@pytest.fixture(scope="module")
def small(m5_zip):
    cfg = Config(n_cal=8, n_test=8, n_jobs=1, gbm_max_iter=25, refit_local=5, refit_global=5)
    panel = load_m5(m5_zip, stores=("CA_1",))
    design = make_design(panel.n_weeks, cfg)
    first = first_sale_col(panel.units)
    rows = np.flatnonzero((first >= 0) & (first + 1 <= design.origins[0] - cfg.min_history_weeks + 1))[:24]
    return cfg, panel, design, rows


def test_forecast_cubes(small):
    cfg, panel, design, rows = small
    cubes = run_forecasts(panel, rows, design, cfg, log=lambda *a: None)
    assert set(cubes) == set(MODELS)
    for cube in cubes.values():
        assert cube.shape == (len(rows), design.n_windows, design.P)
        assert np.isfinite(cube).all() and (cube >= 0).all()
    # seasonal naive is the value observed 52 weeks before the target week
    cols = design.target_cols()
    assert np.array_equal(cubes["SNaive"], panel.units[rows][:, cols - 52])
    # the moving average is the mean of the 13 weeks before the origin, the same for every step
    for w, origin in enumerate(design.origins):
        expected = panel.units[rows][:, origin - cfg.ma_window : origin].mean(axis=1)
        assert np.allclose(cubes["MA"][:, w, :], expected[:, None])


def test_forecasts_never_see_the_future(small):
    """Changing sales after an origin must leave every forecast made at or before it untouched."""
    cfg, panel, design, rows = small
    base = run_forecasts(panel, rows, design, cfg, log=lambda *a: None)
    k = 6  # window whose origin is the cut
    cut = int(design.origins[k])  # last observed week (1-based) of window k
    changed = Panel(meta=panel.meta, weeks=panel.weeks, units=panel.units.copy(), price=panel.price, source=panel.source)
    changed.units[:, cut:] = changed.units[:, cut:] * 3 + 5  # weeks after the origin
    alt = run_forecasts(changed, rows, design, cfg, log=lambda *a: None)
    for m in MODELS:
        assert np.allclose(base[m][:, : k + 1], alt[m][:, : k + 1]), f"{m} used data from the future"
        if m != "SNaive":  # seasonal naive looks 52 weeks back, so it cannot react within this span
            assert not np.allclose(base[m][:, k + 2 :], alt[m][:, k + 2 :]), f"{m} ignores new observations"
