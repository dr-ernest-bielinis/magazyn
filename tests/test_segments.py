import numpy as np

from magazyn.segments import abc_classes, adi_cv2, demand_pattern, pooling_groups


def test_abc_by_cumulative_revenue():
    revenue = np.array([5.0, 50.0, 10.0, 30.0, 5.0, 0.0])
    # sorted: 50, 30, 10, 5, 5, 0 -> share before each: 0, .50, .80, .90, .95
    assert list(abc_classes(revenue)) == ["B", "A", "B", "A", "C", "C"]


def test_adi_and_cv2():
    units = np.array([[1, 0, 1, 0], [2, 2, 2, 2], [0, 0, 0, 0], [10, 0, 1, 0]], dtype=float)
    adi, cv2 = adi_cv2(units)
    assert np.allclose(adi[[0, 1, 3]], [2.0, 1.0, 2.0])
    assert np.isnan(adi[2])
    assert np.allclose(cv2[[0, 1]], [0.0, 0.0])
    assert np.isclose(cv2[3], 20.25 / 5.5**2)


def test_four_demand_patterns():
    units = np.array(
        [
            [5, 6, 5, 6, 5, 6],  # every period, stable size      -> smooth
            [1, 10, 1, 10, 1, 10],  # every period, variable size -> erratic
            [4, 0, 4, 0, 0, 4],  # gaps, stable size              -> intermittent
            [10, 0, 1, 0, 0, 0],  # gaps, variable size           -> lumpy
            [0, 0, 0, 0, 0, 0],
        ],
        dtype=float,
    )
    assert list(demand_pattern(units)) == ["smooth", "erratic", "intermittent", "lumpy", "none"]


def test_small_groups_fall_back_to_the_pattern():
    abc = np.array(["A"] * 3 + ["B"] * 40, dtype=object)
    pattern = np.array(["smooth"] * 43, dtype=object)
    groups = pooling_groups(abc, pattern, min_size=30)
    assert set(groups[:3]) == {"*|smooth"}
    assert set(groups[3:]) == {"B|smooth"}
