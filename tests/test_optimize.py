from itertools import product

import numpy as np
import pytest

from magazyn.optimize import max_value, min_cost


def brute_force(value, cost, budget=None, target=None):
    n, k = value.shape
    best, best_choice = None, None
    for choice in product(range(k), repeat=n):
        c = sum(cost[i, j] for i, j in enumerate(choice))
        v = sum(value[i, j] for i, j in enumerate(choice))
        if budget is not None and c <= budget + 1e-12 and (best is None or v > best):
            best, best_choice = v, choice
        if target is not None and v >= target - 1e-12 and (best is None or c < best):
            best, best_choice = c, choice
    return best, best_choice


@pytest.mark.parametrize("seed", range(6))
def test_max_value_matches_enumeration(seed):
    rng = np.random.default_rng(seed)
    cost = np.sort(rng.uniform(1, 10, size=(7, 3)), axis=1)
    value = np.sort(rng.uniform(1, 10, size=(7, 3)), axis=1)
    budget = cost.min(axis=1).sum() + 0.45 * (cost.max(axis=1).sum() - cost.min(axis=1).sum())
    best, _ = brute_force(value, cost, budget=budget)
    alloc = max_value(value, cost, budget)
    assert alloc.optimal
    assert alloc.cost <= budget + 1e-9
    assert alloc.value == pytest.approx(best, rel=1e-9)


@pytest.mark.parametrize("seed", range(6))
def test_min_cost_matches_enumeration(seed):
    rng = np.random.default_rng(100 + seed)
    cost = np.sort(rng.uniform(1, 10, size=(7, 3)), axis=1)
    value = np.sort(rng.uniform(1, 10, size=(7, 3)), axis=1)
    target = value.min(axis=1).sum() + 0.6 * (value.max(axis=1).sum() - value.min(axis=1).sum())
    best, _ = brute_force(value, cost, target=target)
    alloc = min_cost(value, cost, target)
    assert alloc.optimal
    assert alloc.value >= target - 1e-9
    assert alloc.cost == pytest.approx(best, rel=1e-9)


def test_negative_values_are_handled():
    value = -np.array([[5.0, 2.0, 1.0], [9.0, 4.0, 0.5]])  # e.g. minus the expected shortage
    cost = np.array([[1.0, 2.0, 3.0], [1.0, 3.0, 6.0]])
    alloc = max_value(value, cost, budget=5.0)
    assert alloc.choice.tolist() == [1, 1]  # cost 5, shortage 6; [2, 0] costs 4 but leaves shortage 10


def test_impossible_requests_raise():
    value = np.array([[1.0, 2.0]])
    cost = np.array([[3.0, 4.0]])
    with pytest.raises(ValueError):
        max_value(value, cost, budget=2.0)
    with pytest.raises(ValueError):
        min_cost(value, cost, target_value=5.0)
