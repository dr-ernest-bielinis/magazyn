import pytest
import numpy as np

from magazyn.bootstrap import policy_difference


def test_identical_policies_show_no_difference():
    rng = np.random.default_rng(0)
    served, cost, demand = rng.uniform(5, 9, 50), rng.uniform(1, 3, 50), np.full(50, 10.0)
    out = policy_difference(served, cost, served, cost, demand, n_boot=200, seed=1)
    assert out["fill_diff"] == {"point": 0.0, "lo": 0.0, "hi": 0.0}
    assert out["cost_ratio"]["point"] == 0.0


def test_interval_brackets_the_point_and_is_reproducible():
    rng = np.random.default_rng(0)
    demand = rng.uniform(50, 150, 400)
    served_b = demand * rng.uniform(0.90, 0.99, 400)
    served_a = np.minimum(demand, served_b + rng.uniform(0, 2, 400))
    cost_b = rng.uniform(10, 30, 400)
    cost_a = cost_b * rng.uniform(0.85, 1.0, 400)
    one = policy_difference(served_a, cost_a, served_b, cost_b, demand, n_boot=500, seed=7)
    two = policy_difference(served_a, cost_a, served_b, cost_b, demand, n_boot=500, seed=7)
    assert one == two
    for key in ("fill_diff", "cost_ratio"):
        assert one[key]["lo"] <= one[key]["point"] <= one[key]["hi"]
    assert one["fill_diff"]["lo"] > 0 and one["cost_ratio"]["hi"] < 0


def test_capital_at_fill_interpolates_and_reports_out_of_reach():
    from magazyn.bootstrap import capital_at_fill

    fill, capital = np.array([0.90, 0.95, 0.99]), np.array([100.0, 150.0, 250.0])
    assert capital_at_fill(fill, capital, 0.925) == pytest.approx(125.0)
    assert capital_at_fill(fill, capital, 0.99) == pytest.approx(250.0)
    assert np.isnan(capital_at_fill(fill, capital, 0.995))
    assert np.isnan(capital_at_fill(fill, capital, 0.80))


def test_equal_fill_capital_by_hand():
    from magazyn.bootstrap import equal_fill_capital

    n = 50
    demand = np.full(n, 100.0)
    # policy A serves 96% with capital 10 per series; ladder B reaches 96% halfway between 20 and 30
    served_b = np.stack([np.full(n, 94.0), np.full(n, 98.0)])
    cost_b = np.stack([np.full(n, 20.0), np.full(n, 30.0)])
    out = equal_fill_capital(np.full(n, 96.0), np.full(n, 10.0), served_b, cost_b, demand, n_boot=50, seed=3)
    assert out["point"] == pytest.approx(10 / 25 - 1)
    assert out["lo"] == pytest.approx(out["point"]) and out["hi"] == pytest.approx(out["point"])
    assert out["share_reachable"] == 1.0
    # a target above the ladder is reported as out of reach, not extrapolated
    out = equal_fill_capital(np.full(n, 99.0), np.full(n, 10.0), served_b, cost_b, demand, n_boot=20, seed=3)
    assert out["point"] is None and out["share_reachable"] == 0.0
