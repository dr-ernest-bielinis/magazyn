import zipfile

import numpy as np
import pandas as pd
import pytest

from magazyn.data import load_m5


def test_weekly_totals_match_daily_file(m5_zip):
    panel = load_m5(m5_zip, stores=("CA_1",))
    raw = pd.read_csv(zipfile.ZipFile(m5_zip).open("sales_train_evaluation.csv"))
    raw = raw[raw.store_id == "CA_1"]
    days = raw[[c for c in raw.columns if c.startswith("d_")]].to_numpy()
    assert panel.n_weeks == 230
    assert np.array_equal(panel.units, days[:, : 230 * 7].reshape(len(raw), 230, 7).sum(axis=2))
    assert panel.units.sum() == days[:, : 230 * 7].sum()


def test_partial_week_is_dropped_and_reported(m5_zip):
    panel = load_m5(m5_zip, stores=("CA_1",))
    assert panel.source["days_dropped"] == 2
    assert len(panel.source["partial_weeks_dropped"]) == 1
    assert (panel.weeks["week_end"] - panel.weeks["week_start"]).dt.days.eq(6).all()
    assert list(panel.weeks["t"]) == list(range(1, 231))


def test_prices_align_and_stay_missing_before_listing(m5_zip):
    panel = load_m5(m5_zip, stores=("CA_1",))
    raw = pd.read_csv(zipfile.ZipFile(m5_zip).open("sell_prices.csv"))
    raw = raw[raw.store_id == "CA_1"]
    row = 3
    item = panel.meta.item_id[row]
    for col in (0, 100, 229):
        week = panel.weeks.wm_yr_wk[col]
        hit = raw[(raw.item_id == item) & (raw.wm_yr_wk == week)]
        if len(hit):
            assert panel.price[row, col] == pytest.approx(hit.sell_price.iloc[0])
        else:
            assert np.isnan(panel.price[row, col])
    assert np.isnan(panel.price).any(), "the fixture launches some items late"
    listed = ~np.isnan(panel.price)
    assert (panel.units[~listed] == 0).all(), "no sales while an item is not listed"


def test_store_filter(m5_zip):
    both = load_m5(m5_zip)
    one = load_m5(m5_zip, stores=("TX_1",))
    assert both.n_series == 2 * one.n_series
    assert set(one.meta.store_id) == {"TX_1"}
    with pytest.raises(ValueError):
        load_m5(m5_zip, stores=("XX_9",))


def test_fingerprints_are_the_same_for_archive_and_folder(m5_zip, tmp_path):
    import hashlib
    import zipfile

    from magazyn.data import file_fingerprints

    with zipfile.ZipFile(m5_zip) as archive:
        archive.extractall(tmp_path)
    from_zip, from_folder = file_fingerprints(m5_zip), file_fingerprints(tmp_path)
    assert from_zip == from_folder
    assert [f["name"] for f in from_zip] == ["calendar.csv", "sales_train_evaluation.csv", "sell_prices.csv"]
    raw = (tmp_path / "calendar.csv").read_bytes()
    assert from_zip[0] == {"name": "calendar.csv", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
