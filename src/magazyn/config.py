"""Run configuration. Every modelling assumption lives here, nowhere else."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Config:
    # --- scope -------------------------------------------------------------
    stores: tuple[str, ...] = ("CA_1",)

    # --- replenishment policy (assumptions: M5 holds no lead-time data) ----
    lead_time_weeks: int = 1  # L: order placed at the start of week t arrives at the start of week t+L
    review_weeks: int = 1  # R: an order is placed every R weeks
    case_pack: int = 1  # order multiple; M5 holds no pack sizes, so 1 = single units

    # --- evaluation design -------------------------------------------------
    n_cal: int = 52  # decision weeks used to choose models, quantiles and service levels
    n_test: int = 52  # decision weeks used only to report results
    min_history_weeks: int = 52  # sales history required before the first forecast origin
    class_window_weeks: int = 104  # window for the ABC and demand-pattern classes
    # Retraining intervals. The defaults are the outcome of the retraining study on
    # store CA_1 (`magazyn study`, results/retraining.json): the least frequent
    # re-estimation that keeps both accuracy scores within `study_tolerance` of weekly re-estimation.
    refit_local: int = 8  # ETS: form and parameters re-estimated every 8 weekly origins
    refit_global: int = 52  # gradient boosting: re-trained every 52 weekly origins
    study_scenarios: tuple[int, ...] = (1, 4, 8, 13, 26, 52)  # retraining study: re-estimate every r weeks
    study_tolerance: float = 0.01  # accuracy loss against weekly retraining that is still accepted

    # --- demand classes ----------------------------------------------------
    abc_cuts: tuple[float, float] = (0.80, 0.95)  # cumulative revenue share
    adi_cut: float = 1.32  # Syntetos, Boylan & Croston (2005)
    cv2_cut: float = 0.49  # Syntetos, Boylan & Croston (2005)
    min_group_size: int = 30  # smaller ABC x pattern groups borrow the pattern-level quantile

    # --- service levels ----------------------------------------------------
    service_levels: tuple[float, ...] = (0.80, 0.85, 0.90, 0.95, 0.975, 0.99)
    benchmark_level: float = 0.95

    # --- forecasting -------------------------------------------------------
    ma_window: int = 13  # moving-average benchmark: mean of the last 13 weeks
    tsb_alpha_d: float = 0.1
    tsb_alpha_p: float = 0.1
    gbm_lags: tuple[int, ...] = (1, 2, 3, 4, 8, 13, 26, 52)
    gbm_max_iter: int = 300
    gbm_learning_rate: float = 0.06
    gbm_max_leaf_nodes: int = 63
    gbm_min_samples_leaf: int = 40

    # --- optimisation and uncertainty --------------------------------------
    objective: str = "units"  # headline objective: "units" (availability) or "value" (revenue served)
    n_budgets: int = 41
    mip_rel_gap: float = 1e-6
    n_boot: int = 2000
    seed: int = 20261201
    n_jobs: int = -1

    @property
    def protection_weeks(self) -> int:
        """Weeks an order has to cover: lead time plus review period."""
        return self.lead_time_weeks + self.review_weeks

    def to_dict(self) -> dict:
        d = asdict(self)
        d["protection_weeks"] = self.protection_weeks
        return d
