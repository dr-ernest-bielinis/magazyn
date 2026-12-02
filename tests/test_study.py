"""Retraining study: metric definitions by hand, then an end-to-end run on the fixture."""

import json

import numpy as np
import pytest

from magazyn.config import Config
from magazyn.metrics import insample_mae, pinball
from magazyn.study import choose_scenario, consecutive_pairs, relative_change, run_study, smapc, smqc, smql, step_quantiles


def test_pinball_loss():
    assert pinball(np.array([10.0]), np.array([8.0]), 0.9).tolist() == pytest.approx([1.8])  # under-forecast: tau * 2
    assert pinball(np.array([10.0]), np.array([13.0]), 0.9).tolist() == pytest.approx([0.3])  # over-forecast: (1 - tau) * 3


def test_insample_mae_starts_at_the_first_sale():
    units = np.array([[0.0, 0.0, 4.0, 6.0, 3.0, 9.0]])
    # changes after the first sale (column 2) and before column 5: |6-4|, |3-6|
    assert insample_mae(units, np.array([2]), end=5).tolist() == [2.5]


def test_pairs_line_up_the_same_target_week():
    # value = target week, so both forecasts of a pair must carry the same number
    origins = np.arange(10, 15)
    cube = (origins[:, None] + 1 + np.arange(3)[None, :]).astype(float)[None]  # (1, 5 windows, P = 3)
    new, old = consecutive_pairs(cube)
    assert new.shape == old.shape == (1, 4, 2)
    assert np.array_equal(new, old)


def test_smapc_by_hand():
    # one series, three origins, horizon 2: forecasts for (t+1, t+2)
    cube = np.array([[[10.0, 12.0], [8.0, 11.0], [8.0, 0.0]]])
    # pair 1: new 8 vs old 12 -> 4 / 20; pair 2: new 8 vs old 11 -> 3 / 19
    assert smapc(cube).tolist() == pytest.approx([200 * (4 / 20 + 3 / 19) / 2])
    assert smapc(np.zeros((1, 3, 2))).tolist() == [0.0]  # two zero forecasts count as no change
    assert smapc(np.full((2, 4, 2), 5.0)).tolist() == [0.0, 0.0]


def test_smql_and_smqc_by_hand():
    levels = (0.5, 0.9)
    y = np.array([[[10.0, 10.0], [10.0, 10.0]]])  # (1, 2 windows, 2 steps)
    q = np.stack([np.full((1, 2, 2), 8.0), np.full((1, 2, 2), 14.0)])  # (K, 1, 2, 2)
    scale = np.array([2.0])
    # tau .5: 0.5 * 2 = 1; tau .9: 0.1 * 4 = 0.4 -> mean 0.7, scaled 0.35
    assert smql(q, y, levels, scale).tolist() == pytest.approx([0.35])
    assert smqc(q, levels, scale).tolist() == [0.0]  # identical quantiles at both origins
    q2 = q.copy()
    q2[:, 0, 1, 0] += 3.0  # the newer origin raises its first step by 3 against the older origin's second step
    # pinball(y = old, q = new = old + 3): (1 - tau) * 3 -> 1.5 and 0.3, mean 0.9, scaled 0.45
    assert smqc(q2, levels, scale).tolist() == pytest.approx([0.45])


def test_step_quantiles_cover_the_fit_window():
    rng = np.random.default_rng(5)
    n, W, P = 40, 30, 2
    y = rng.poisson(20, size=(n, W, P)).astype(float)
    cube = np.full((n, W, P), 20.0)
    groups = np.array(["g"] * n, dtype=object)
    q = step_quantiles(cube, y, slice(0, 20), slice(0, 20), groups, groups, (0.5, 0.9))
    assert q.shape == (2, n, 20, P)
    assert (q[1] >= q[0]).all()
    for k, tau in enumerate((0.5, 0.9)):
        assert (y[:, :20] <= q[k]).mean() >= tau  # conformal rank: at least the nominal share in the fit window


def test_relative_change_and_choice():
    a, b = np.array([1.1, 2.2, 3.3]), np.array([1.0, 2.0, 3.0])
    out = relative_change(a, b, n_boot=200, seed=1)
    assert out["point"] == pytest.approx(0.1) and out["lo"] == pytest.approx(0.1) and out["hi"] == pytest.approx(0.1)
    rel = lambda x, z: {"rmsse": {"point": x}, "smql": {"point": z}}  # noqa: E731
    rows = [{"r": 1, "rel": rel(0, 0)}, {"r": 4, "rel": rel(0.004, 0.009)}, {"r": 13, "rel": rel(0.008, 0.02)}, {"r": 52, "rel": rel(-0.01, 0.0)}]
    assert choose_scenario(rows, 0.01) == 52  # the least frequent retraining inside the tolerance on both scores
    assert choose_scenario(rows[:3], 0.01) == 4
    assert choose_scenario([{"r": 1, "rel": rel(0, 0)}, {"r": 4, "rel": rel(0.5, 0.5)}], 0.01) == 1


@pytest.fixture(scope="module")
def study(m5_zip, tmp_path_factory):
    out = tmp_path_factory.mktemp("study")
    cfg = Config(n_jobs=1, gbm_max_iter=30, n_boot=100, min_group_size=5, study_scenarios=(1, 13, 52), refit_local=13, refit_global=13)
    return run_study(m5_zip, cfg, out_dir=out, log=lambda *a: None), out, cfg


def test_study_end_to_end(study):
    res, out, cfg = study
    loaded = json.loads((out / "retraining.json").read_text())
    assert loaded["design"]["scenarios"] == [1, 13, 52]
    assert loaded["design"]["n_fit"] == 26 and loaded["design"]["n_score"] == 26
    for fam, kind in (("GBM", "global"), ("ETS", "local")):
        block = res["families"][fam]
        assert block["kind"] == kind
        assert [s["fits"] for s in block["scenarios"]] == [52, 4, 1]
        base = block["scenarios"][0]
        assert all(abs(base["rel"][k]["point"]) < 1e-12 for k in ("rmsse", "smapc", "smql", "smqc"))
        for s in block["scenarios"]:
            assert s["seconds"] > 0 and s["rmsse"] > 0 and 0 <= s["smapc"] <= 200 and s["smql"] > 0 and s["smqc"] >= 0
        assert block["chosen_r"] in (1, 13, 52)


def test_study_reproduces_the_main_run(study, m5_zip):
    """The scenario with the main run's retraining interval must give the main run's forecasts."""
    from magazyn.pipeline import run

    _, out, cfg = study
    run(m5_zip, cfg, out_dir=out, log=lambda *a: None)  # shares the cache folder with the study
    again = run_study(m5_zip, cfg, out_dir=out, log=lambda *a: None)
    assert again["matches_main_run"] == {"GBM": True, "ETS": True}
