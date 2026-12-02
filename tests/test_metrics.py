import numpy as np

from magazyn.metrics import bias, insample_scale, rmsse, wape, weighted_mean


def test_wape_and_bias():
    y = np.array([10.0, 0.0, 5.0])
    f = np.array([8.0, 1.0, 9.0])
    assert wape(y, f) == (2 + 1 + 4) / 15
    assert bias(y, f) == (-2 + 1 + 4) / 15


def test_scale_uses_only_weeks_after_the_first_sale():
    units = np.array([[0, 0, 2, 4, 4, 99], [1, 1, 1, 1, 1, 1]], dtype=float)
    scale = insample_scale(units, first=np.array([2, 0]), end=5)
    assert scale[0] == (4 + 0) / 2  # changes 2->4 and 4->4; the 99 lies beyond `end`
    assert np.isnan(scale[1])  # a flat series has no scale


def test_rmsse_and_weighted_mean():
    y = np.array([[[2.0, 4.0]], [[1.0, 1.0]]])
    f = np.array([[[0.0, 4.0]], [[1.0, 3.0]]])
    out = rmsse(y, f, scale=np.array([2.0, np.nan]))
    assert out[0] == np.sqrt(2.0 / 2.0)
    assert np.isnan(out[1])
    assert weighted_mean(out, np.array([3.0, 1.0])) == 1.0
