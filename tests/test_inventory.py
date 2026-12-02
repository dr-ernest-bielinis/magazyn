import numpy as np
import pytest

from magazyn.inventory import calibrate, conformal_rank, coverage, expected_shortage, order_up_to, simulate


def test_conformal_rank():
    assert conformal_rank(99, 0.95) == 95
    assert conformal_rank(10, 0.99) == 10  # capped at the largest observation
    assert conformal_rank(1000, 0.90) == 901


def test_calibration_quantiles_and_expected_shortage():
    rng = np.random.default_rng(1)
    err = rng.normal(0, 3, size=(40, 50))
    groups = np.array(["A|smooth"] * 40, dtype=object)
    pattern = np.array(["smooth"] * 40, dtype=object)
    cal = calibrate(err, groups, pattern, (0.5, 0.9))
    assert np.allclose(cal.scale, np.sqrt((err**2).mean(axis=1)))
    scores = np.sort((err / cal.scale[:, None]).ravel())
    assert cal.q_group["A|smooth"][1] == scores[conformal_rank(2000, 0.9) - 1]
    # the quantile covers at least the nominal share of the calibration scores
    assert (scores <= cal.q_group["A|smooth"][1]).mean() >= 0.9
    loss = np.clip(scores - cal.q_group["A|smooth"][1], 0, None).mean()
    assert np.allclose(expected_shortage(cal)[:, 1], cal.scale * loss)
    assert (expected_shortage(cal)[:, 0] > expected_shortage(cal)[:, 1]).all()


def test_order_up_to_and_coverage():
    err = np.array([[1.0, -1.0, 2.0, -2.0]])
    cal = calibrate(err, np.array(["g"], dtype=object), np.array(["p"], dtype=object), (0.5, 0.99))
    forecast = np.array([[10.0, 12.0]])
    S = order_up_to(forecast, cal)
    assert S.shape == (2, 1, 2)
    assert np.allclose(S[1], forecast + cal.q_series[0, 1] * cal.scale[0])
    assert coverage(np.array([[10.0, 30.0]]), S).tolist() == [0.5, 0.5]


def test_simulation_hand_example():
    # lead time 1: an order placed in week w arrives at the start of week w + 1
    S = np.full((1, 4), 10.0)
    demand = np.array([[3.0, 4.0, 12.0, 1.0]])
    out = simulate(S, demand, np.ones((1, 4)), lead_time=1, return_paths=True)
    assert out["paths"]["start"].tolist() == [[10.0, 7.0, 6.0, 4.0]]
    assert out["paths"]["order"].tolist() == [[0.0, 3.0, 4.0, 6.0]]
    assert out["served_units"].tolist() == [14.0]
    assert out["demand_units"].tolist() == [20.0]
    assert out["stockout_weeks"].tolist() == [1.0]
    assert out["inv_units"].tolist() == [(8.5 + 5.0 + 3.0 + 3.5) / 4]
    assert out["ordered_units"].tolist() == [13.0]


def test_simulation_with_two_week_lead_time():
    S = np.full((1, 5), 10.0)
    demand = np.array([[4.0, 4.0, 4.0, 4.0, 4.0]])
    out = simulate(S, demand, np.ones((1, 5)), lead_time=2, return_paths=True)
    # week 0: 10 on hand, sell 4. week 1: order 4 (due week 3), sell 4 -> 2 left.
    # week 2: position 2 + 4 = 6, order 4 (due week 4), sell 2 of 4. week 3: +4, sell 4. week 4: +4 ...
    assert out["paths"]["start"].tolist() == [[10.0, 6.0, 2.0, 4.0, 4.0]]
    assert out["served_units"].tolist() == [4 + 4 + 2 + 4 + 4]


def test_simulation_with_two_week_review():
    # orders only in weeks 0, 2, 4; lead time 1
    S = np.full((1, 5), 10.0)
    demand = np.array([[3.0, 4.0, 2.0, 5.0, 1.0]])
    out = simulate(S, demand, np.ones((1, 5)), lead_time=1, return_paths=True, review=2)
    assert out["paths"]["order"].tolist() == [[0.0, 0.0, 7.0, 0.0, 7.0]]
    assert out["paths"]["start"].tolist() == [[10.0, 7.0, 3.0, 8.0, 3.0]]
    assert out["served_units"].tolist() == [15.0]
    with pytest.raises(ValueError):
        simulate(S, demand, np.ones((1, 5)), lead_time=1, review=0)


def test_simulation_invariants():
    rng = np.random.default_rng(3)
    demand = rng.poisson(6, size=(30, 40)).astype(float)
    price = rng.uniform(1, 9, size=(30, 40))
    base = rng.uniform(8, 16, size=(30, 40))
    S = np.stack([base, base + 5, base + 500])
    out = simulate(S, demand, price, lead_time=1)
    assert (out["served_units"] <= out["demand_units"] + 1e-9).all()
    assert (np.diff(out["served_units"], axis=0) >= -1e-9).all(), "more stock never serves less"
    assert (np.diff(out["inv_value"], axis=0) > 0).all(), "more stock always costs more"
    assert np.allclose(out["served_units"][2], out["demand_units"][2]), "ample stock serves everything"
    assert (out["stockout_weeks"][2] == 0).all()


def test_case_pack_rounds_orders_up():
    S = np.full((1, 3), 10.0)
    demand = np.array([[3.0, 3.0, 3.0]])
    out = simulate(S, demand, np.ones((1, 3)), lead_time=1, case_pack=6, return_paths=True)
    assert out["paths"]["start"][0, 0] == 12.0  # opening stock rounded up to a full pack
    assert set(out["paths"]["order"].ravel()) <= {0.0, 6.0}


def test_lead_time_must_be_positive():
    with pytest.raises(ValueError):
        simulate(np.ones((1, 2)), np.ones((1, 2)), np.ones((1, 2)), lead_time=0)
