"""From a yearly forecast per product to an order plan and its value in money.

For every product three yearly quantities meet:

    last year   units sold in the 52 weeks before the plan year; ordering this
                much again is the reference the plan is compared with
    forecast    the model's expected units for the plan year
    plan        the order quantity: the forecast rounded to whole units, or last
                year's quantity when the two differ by less than the tolerance

What ordering less or more is worth depends on how far demand can end up from
the forecast. That spread is not assumed; it is read off the test folds: the
ratio actual / forecast of every product-year the model was tested on, grouped
by the size of the forecast (small numbers scatter more). Demand of a planned
product is then `forecast x ratio`, with the ratio running over the quantiles
of its group, and for any order quantity Q

    expected units sold   = mean of min(Q, demand)
    expected units left   = Q - expected units sold

Two differences between the plan and last year's quantity carry the money:

    units_gained  expected units sold with the plan minus with last year's order
    stock_avoided expected units left with last year's order minus with the plan

In money, with the shelf price p and the gross margin m of the client:

    saving = stock_avoided x p x (1 - m)   purchase cost not tied up in unsold stock
    profit = units_gained x p x m          gross margin on the additional sales

The same accounting is run on the test folds with the demand that actually
occurred, so the expected values can be checked against realised ones.

A buyer orders by the calendar, so the yearly plan is also laid out by month
(`month_table`, `allocate`): the weeks of the plan year are split over calendar
months by their days, and each product's yearly quantity is divided in whole
units that add up to it. The units sold in the same weeks a year earlier are
laid out the same way, so the two can be read side by side.
"""

from __future__ import annotations

import datetime as dt

import numpy as np

N_BANDS = 6
N_QUANTILES = 99
MIN_GROUP = 30  # tested product-years a band needs for its own quantiles
TOLERANCE = 0.05  # plan and last year closer than 5% (or one unit): the order stays as it was


def plan_quantity(forecast: np.ndarray, last_year: np.ndarray, tolerance: float = TOLERANCE) -> np.ndarray:
    """Order quantity per product: the rounded forecast, or last year's quantity inside the tolerance."""
    rounded = np.rint(forecast)
    keep = np.abs(rounded - last_year) <= np.maximum(1.0, tolerance * last_year)
    return np.where(keep, last_year, rounded)


def direction(plan: np.ndarray, last_year: np.ndarray) -> np.ndarray:
    """-1 order less, 0 unchanged, +1 order more."""
    return np.sign(plan - last_year).astype(int)


class DemandSpread:
    """Quantiles of actual / forecast of tested product-years, by the size of the forecast."""

    def __init__(self, forecast: np.ndarray, actual: np.ndarray, n_bands: int = N_BANDS, n_q: int = N_QUANTILES):
        """`forecast` and `actual` are yearly totals of tested products; non-finite pairs are ignored."""
        forecast, actual = np.asarray(forecast, dtype=float).ravel(), np.asarray(actual, dtype=float).ravel()
        ok = np.isfinite(forecast) & np.isfinite(actual) & (forecast > 0)
        f, a = forecast[ok], actual[ok]
        if len(f) == 0:
            raise ValueError("no tested forecast is positive: the spread of demand cannot be estimated")
        probs = (np.arange(n_q) + 0.5) / n_q
        self.edges = np.unique(np.quantile(f, np.arange(1, n_bands) / n_bands))
        self.n_bands = len(self.edges) + 1
        self.quantiles = np.zeros((self.n_bands, n_q))
        self.counts = np.zeros(self.n_bands, dtype=int)
        self.bias = np.zeros(self.n_bands)
        band = np.searchsorted(self.edges, f, side="right")
        for b in range(self.n_bands):
            in_band = band == b
            self.counts[b] = int(in_band.sum())
            # a band with too few tested cases borrows the ratios of all tested product-years
            fg, ag = (f[in_band], a[in_band]) if self.counts[b] >= MIN_GROUP else (f, a)
            self.quantiles[b] = np.quantile(ag / fg, probs)
            self.bias[b] = ag.sum() / fg.sum()

    def band(self, forecast: np.ndarray) -> np.ndarray:
        return np.searchsorted(self.edges, forecast, side="right")

    def expected_sold(self, order: np.ndarray, forecast: np.ndarray) -> np.ndarray:
        """Expected units sold when `order` units are available and demand is forecast x ratio."""
        q = self.quantiles[self.band(forecast)]  # (n, n_q)
        demand = forecast[:, None] * q
        return np.minimum(order[:, None], demand).mean(axis=1)

    def interval(self, forecast: np.ndarray, lo: float = 0.1, hi: float = 0.9):
        """Range that held `hi - lo` of the tested demand around forecasts of this size."""
        q = self.quantiles[self.band(forecast)]
        n_q = q.shape[1]
        i_lo, i_hi = int(round(lo * n_q - 0.5)), int(round(hi * n_q - 0.5))
        return forecast * q[:, i_lo], forecast * q[:, i_hi]


def expected_effect(plan: np.ndarray, last_year: np.ndarray, forecast: np.ndarray, spread: DemandSpread):
    """Expected units gained and stock avoided per product, plan against last year's order."""
    gained = spread.expected_sold(plan, forecast) - spread.expected_sold(last_year, forecast)
    avoided = (last_year - plan) + gained
    return gained, avoided


def realised_effect(plan: np.ndarray, last_year: np.ndarray, demand: np.ndarray):
    """The same two quantities with the demand that actually occurred."""
    gained = np.minimum(plan, demand) - np.minimum(last_year, demand)
    avoided = (last_year - plan) + gained
    return gained, avoided


def money(gained: np.ndarray, avoided: np.ndarray, price: np.ndarray, margin: float):
    """(profit on additional sales, purchase cost of stock avoided), per product."""
    return gained * price * margin, avoided * price * (1 - margin)


def month_table(plan_start: dt.date, horizon: int) -> tuple[list[dict], np.ndarray]:
    """The calendar months of the plan year, and the days of every plan week that fall in each.

    Returns the months in order (`key` 'YYYY-MM', first and last day inside the plan year, number
    of days) and the integer matrix days[month, week]; every week's column adds up to 7.
    """
    months: list[dict] = []
    rows: list[list[int]] = []
    index: dict[str, int] = {}
    for w in range(horizon):
        for k in range(7):
            day = plan_start + dt.timedelta(days=7 * w + k)
            key = f"{day.year:04d}-{day.month:02d}"
            if key not in index:
                index[key] = len(months)
                months.append({"key": key, "start": str(day), "end": str(day), "days": 0})
                rows.append([0] * horizon)
            m = index[key]
            months[m]["end"] = str(day)
            months[m]["days"] += 1
            rows[m][w] += 1
    return months, np.array(rows, dtype=np.int64)


def allocate(total: np.ndarray, weekly: np.ndarray, days: np.ndarray) -> np.ndarray:
    """Divide whole yearly quantities over the months, in whole units that add up to them.

    `weekly` (products x weeks, non-negative whole numbers) is the weekly shape of each product and
    `days` (months x weeks) comes from `month_table`. A week counts towards a month with the share
    of its days that lie in it, so the exact share of a month is

        total x sum_w(days[m, w] x weekly[w]) / (7 x sum_w weekly[w])

    Every month gets the whole part of its share; the units still missing go, one each, to the
    months with the largest remainders (the earlier month on a tie). The arithmetic is done in
    whole numbers, so anyone can reproduce the result exactly. A product without a weekly shape
    (all zeros) is spread by the number of days in each month.
    """
    total = np.asarray(total, dtype=np.int64)
    weekly = np.asarray(weekly, dtype=np.int64)
    days = np.asarray(days, dtype=np.int64)
    if (total < 0).any() or (weekly < 0).any():
        raise ValueError("quantities and weekly shapes must not be negative")
    share = weekly @ days.T  # products x months, in sevenths of the weekly unit
    whole = 7 * weekly.sum(axis=1)
    flat = whole == 0
    share[flat] = days.sum(axis=1)
    whole[flat] = days.sum()
    exact = total[:, None] * share
    base = exact // whole[:, None]
    remainder = exact - base * whole[:, None]
    missing = total - base.sum(axis=1)
    order = np.argsort(-remainder, axis=1, kind="stable")  # largest remainder first, earlier month on a tie
    rank = np.empty_like(order)
    np.put_along_axis(rank, order, np.broadcast_to(np.arange(days.shape[0]), order.shape), axis=1)
    return base + (rank < missing[:, None])
