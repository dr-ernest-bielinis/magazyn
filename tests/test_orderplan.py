"""Plan quantities, the spread of demand and the money accounting, with hand-computed cases."""

from __future__ import annotations

import numpy as np
import pytest

from magazyn import orderplan as op


def test_plan_quantity_rounds_and_keeps_small_differences():
    last_year = np.array([100.0, 100.0, 100.0, 10.0, 10.0, 0.0, 0.0])
    forecast = np.array([104.6, 105.6, 94.4, 11.4, 11.6, 0.4, 1.6])
    plan = op.plan_quantity(forecast, last_year)
    # 105 is 5% of 100 away: kept; 106 is more: changed; 94 is 6% away: changed; one unit either way: kept
    assert plan.tolist() == [100.0, 106.0, 94.0, 10.0, 12.0, 0.0, 2.0]
    assert op.direction(plan, last_year).tolist() == [0, 1, -1, 0, 1, 0, 1]


def test_realised_effect_by_hand():
    plan, last, demand = np.array([8.0, 12.0, 8.0]), np.array([10.0, 10.0, 10.0]), np.array([9.0, 11.0, 5.0])
    gained, avoided = op.realised_effect(plan, last, demand)
    # order less, demand 9: sold 8 instead of 9 (-1), left 0 instead of 1 (+1)
    # order more, demand 11: sold 11 instead of 10 (+1), left 1 instead of 0 (-1)
    # order less, demand 5: sold 5 either way, left 3 instead of 5 (+2)
    assert gained.tolist() == [-1.0, 1.0, 0.0] and avoided.tolist() == [1.0, -1.0, 2.0]
    profit, saving = op.money(gained, avoided, np.array([4.0, 4.0, 4.0]), 0.25)
    assert profit.tolist() == [-1.0, 1.0, 0.0] and saving.tolist() == [3.0, -3.0, 6.0]


def _tested(seed: int = 3, m: int = 6000):
    rng = np.random.default_rng(seed)
    forecast = rng.lognormal(4.0, 1.0, size=m)
    actual = rng.poisson(forecast * rng.lognormal(0.0, 0.3, size=m)).astype(float)
    return forecast, actual


def test_demand_spread_bands_and_quantiles():
    forecast, actual = _tested()
    spread = op.DemandSpread(forecast, actual)
    assert spread.n_bands == op.N_BANDS and spread.quantiles.shape == (op.N_BANDS, op.N_QUANTILES)
    assert spread.counts.sum() == forecast.size and spread.counts.min() >= forecast.size // op.N_BANDS - 1
    assert (np.diff(spread.quantiles, axis=1) >= 0).all()  # quantiles rise
    assert np.allclose(spread.bias, 1.0, atol=0.08)  # the synthetic forecasts are unbiased up to the lognormal mean
    assert (np.diff(spread.edges) > 0).all()
    assert spread.band(np.array([0.0, spread.edges[0], 1e9])).tolist() == [0, 1, op.N_BANDS - 1]
    # a known ratio comes back: demand always twice the forecast
    twice = op.DemandSpread(forecast, 2 * forecast)
    assert np.allclose(twice.quantiles, 2.0) and np.allclose(twice.bias, 2.0)
    f = np.array([10.0, 50.0])
    assert np.allclose(twice.expected_sold(np.array([15.0, 500.0]), f), [15.0, 100.0])  # min(order, 2 x forecast)
    lo, hi = twice.interval(f)
    assert np.allclose(lo, 2 * f) and np.allclose(hi, 2 * f)


def test_demand_spread_ignores_what_cannot_be_used():
    forecast, actual = _tested()
    broken = forecast.copy()
    broken[:5] = np.nan
    broken[5:9] = 0.0
    assert op.DemandSpread(broken, actual).counts.sum() == forecast.size - 9
    with pytest.raises(ValueError):
        op.DemandSpread(np.zeros(10), np.ones(10))


def test_small_bands_borrow_from_all_tested_products():
    rng = np.random.default_rng(1)
    forecast = rng.uniform(1, 100, size=60)  # 10 per band: fewer than MIN_GROUP
    actual = forecast * rng.uniform(0.5, 1.5, size=60)
    spread = op.DemandSpread(forecast, actual)
    assert spread.counts.max() < op.MIN_GROUP
    assert all(np.array_equal(spread.quantiles[0], row) for row in spread.quantiles)


def test_expected_effect_properties():
    forecast, actual = _tested()
    spread = op.DemandSpread(forecast, actual)
    rng = np.random.default_rng(5)
    F = rng.lognormal(4.0, 1.0, size=1500)
    B = np.rint(F * rng.lognormal(0.0, 0.4, size=F.shape))
    Q = op.plan_quantity(F, B)
    gained, avoided = op.expected_effect(Q, B, F, spread)
    d = op.direction(Q, B)
    assert (d < 0).sum() > 100 and (d > 0).sum() > 100 and (d == 0).sum() > 10
    # ordering less cannot sell more and cannot leave more stock; ordering more is the mirror image
    assert (gained[d < 0] <= 1e-9).all() and (avoided[d < 0] >= -1e-9).all()
    assert (gained[d > 0] >= -1e-9).all() and (avoided[d > 0] <= 1e-9).all()
    assert np.allclose(gained[d == 0], 0) and np.allclose(avoided[d == 0], 0)
    # units are conserved: what is not ordered is either not sold or not left over
    assert np.allclose(avoided, (B - Q) + gained)
    # expected sales never exceed the order and never fall when more is ordered
    sold = spread.expected_sold(Q, F)
    assert (sold <= Q + 1e-9).all() and (sold >= 0).all()
    assert (spread.expected_sold(Q + 5, F) >= sold - 1e-9).all()
    lo, hi = spread.interval(F)
    assert (lo <= hi).all() and (lo >= 0).all()
    inside = ((actual >= spread.interval(forecast)[0]) & (actual <= spread.interval(forecast)[1])).mean()
    assert 0.76 < inside < 0.84  # the 10%-90% range holds about 80% of the tested product-years


def test_expected_effect_matches_a_direct_simulation():
    # one band, known ratios 0.5, 1.0, 1.5 with equal weight -> expectations can be written down
    spread = op.DemandSpread.__new__(op.DemandSpread)
    spread.edges = np.array([])
    spread.n_bands = 1
    spread.quantiles = np.array([[0.5, 1.0, 1.5]])
    F, B, Q = np.array([10.0]), np.array([14.0]), np.array([10.0])
    gained, avoided = op.expected_effect(Q, B, F, spread)
    # demand is 5, 10 or 15. Order 14 sells 5, 10, 14 (mean 29/3); order 10 sells 5, 10, 10 (mean 25/3)
    assert gained[0] == pytest.approx(25 / 3 - 29 / 3)
    assert avoided[0] == pytest.approx((14 - 29 / 3) - (10 - 25 / 3))
