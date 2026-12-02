"""Service-level allocation under a capital budget.

Every series gets exactly one service level. Raising a level ties up more
capital and serves more demand. The allocation that serves the most demand
within a budget is a multiple-choice knapsack problem (Sinha & Zoltners,
1979): a 0-1 programme with one "choose exactly one" row per series and one
budget row. It is solved to optimality by the HiGHS branch-and-cut solver
(Huangfu & Hall, 2018) through scipy.optimize.milp.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp


@dataclass
class Allocation:
    choice: np.ndarray  # (n,) index of the service level chosen for each series
    value: float  # served value of the allocation (inputs' units)
    cost: float  # capital of the allocation (inputs' units)
    optimal: bool
    gap: float  # relative MIP gap reported by the solver
    message: str


def _flush_c_stdio() -> None:
    """Flush the C library's output buffers (the solver prints through them, not through Python)."""
    try:
        import ctypes

        ctypes.CDLL(None).fflush(None)
    except (OSError, AttributeError):
        pass


@contextmanager
def _quiet():
    """Silence the solver's C-level console output."""
    import sys

    try:
        sys.stdout.flush()
        sys.stderr.flush()
        _flush_c_stdio()
        saved = [os.dup(1), os.dup(2)]
        null = os.open(os.devnull, os.O_WRONLY)
    except (OSError, ValueError):
        yield
        return
    try:
        os.dup2(null, 1)
        os.dup2(null, 2)
        yield
    finally:
        _flush_c_stdio()  # whatever the solver buffered goes to the null device, not to the console
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        for fd in (*saved, null):
            os.close(fd)


def _choose_one(n: int, k: int) -> sparse.csr_matrix:
    rows = np.repeat(np.arange(n), k)
    cols = np.arange(n * k)
    return sparse.csr_matrix((np.ones(n * k), (rows, cols)), shape=(n, n * k))


def _solve(c, extra: LinearConstraint, n: int, k: int, rel_gap: float, time_limit: float):
    with _quiet():
        res = milp(
            c=c,
            constraints=[LinearConstraint(_choose_one(n, k), 1.0, 1.0), extra],
            integrality=np.ones(n * k),
            bounds=Bounds(0.0, 1.0),
            options={"mip_rel_gap": rel_gap, "time_limit": time_limit, "disp": False},
        )
    if res.x is None:
        raise RuntimeError(f"solver returned no solution: {res.message}")
    return res


def _package(res, value: np.ndarray, cost: np.ndarray) -> Allocation:
    n, k = value.shape
    choice = res.x.reshape(n, k).argmax(axis=1)
    idx = np.arange(n)
    gap = float(getattr(res, "mip_gap", np.nan))
    return Allocation(
        choice=choice,
        value=float(value[idx, choice].sum()),
        cost=float(cost[idx, choice].sum()),
        optimal=bool(res.status == 0),
        gap=gap if np.isfinite(gap) else float("nan"),
        message=str(res.message),
    )


def max_value(
    value: np.ndarray, cost: np.ndarray, budget: float, rel_gap: float = 1e-6, time_limit: float = 120.0
) -> Allocation:
    """Choose one option per series to maximise total value with total cost <= budget."""
    n, k = value.shape
    floor = float(cost.min(axis=1).sum())
    if budget < floor - 1e-9:
        raise ValueError(f"budget {budget:.2f} is below the cheapest feasible allocation {floor:.2f}")
    v_scale = float(np.abs(value).sum()) / k or 1.0
    c_scale = float(np.abs(cost).sum()) / k or 1.0
    budget_row = sparse.csr_matrix(cost.ravel()[None, :] / c_scale)
    res = _solve(
        -value.ravel() / v_scale,
        LinearConstraint(budget_row, -np.inf, budget / c_scale),
        n,
        k,
        rel_gap,
        time_limit,
    )
    return _package(res, value, cost)


def min_cost(
    value: np.ndarray, cost: np.ndarray, target_value: float, rel_gap: float = 1e-6, time_limit: float = 120.0
) -> Allocation:
    """Choose one option per series to minimise total cost with total value >= target_value."""
    n, k = value.shape
    ceiling = float(value.max(axis=1).sum())
    if target_value > ceiling + 1e-9:
        raise ValueError(f"target value {target_value:.2f} exceeds the attainable maximum {ceiling:.2f}")
    v_scale = float(np.abs(value).sum()) / k or 1.0
    c_scale = float(np.abs(cost).sum()) / k or 1.0
    value_row = sparse.csr_matrix(value.ravel()[None, :] / v_scale)
    res = _solve(
        cost.ravel() / c_scale,
        LinearConstraint(value_row, target_value / v_scale, np.inf),
        n,
        k,
        rel_gap,
        time_limit,
    )
    return _package(res, value, cost)
