"""Command line and rendering of the technical report, end to end on the synthetic fixture."""

from __future__ import annotations

import json
import re
import shutil

import pytest

from magazyn import cli
from magazyn.report import render


@pytest.fixture(scope="module")
def project(tmp_path_factory, m5_zip):
    """A project folder with the fixture archive in data/ and one finished run."""
    root = tmp_path_factory.mktemp("project")
    (root / "data").mkdir()
    shutil.copy(m5_zip, root / "data" / "m5.zip")
    return root


def test_find_m5_in_data_folder_and_nested(project, tmp_path):
    assert cli.find_m5(project) == (project / "data" / "m5.zip").resolve()
    empty = tmp_path / "outer" / "inner"
    empty.mkdir(parents=True)
    assert cli.find_m5(empty) is None  # nothing below it, nothing next to it
    nested = tmp_path / "downloads" / "m5"
    nested.mkdir(parents=True)
    shutil.copy(project / "data" / "m5.zip", nested / "archive.zip")
    assert cli.find_m5(tmp_path) == (nested / "archive.zip").resolve()


def test_find_m5_looks_next_to_the_project(project, tmp_path):
    # the archive sits in the parent folder, the project in a sub-folder of it
    shutil.copy(project / "data" / "m5.zip", tmp_path / "m5.zip")
    inner = tmp_path / "magazyn"
    inner.mkdir()
    assert cli.find_m5(inner) == (tmp_path / "m5.zip").resolve()


def test_find_m5_accepts_extracted_csv_folder(project, tmp_path):
    import zipfile

    folder = tmp_path / "data"
    folder.mkdir()
    with zipfile.ZipFile(project / "data" / "m5.zip") as archive:
        archive.extractall(folder)
    assert cli.find_m5(tmp_path) == folder.resolve()


def test_run_refuses_unverified_file(project, monkeypatch):
    monkeypatch.chdir(project)
    with pytest.raises(SystemExit) as stop:
        cli.main(["run", "--jobs", "1"])
    assert "not the archive published on Zenodo" in str(stop.value)
    assert not (project / "results").exists()


def test_check_reports_mismatch(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    assert cli.main(["check"]) == 1
    assert "does NOT match" in capsys.readouterr().out


def test_run_writes_results_and_report(project, monkeypatch, capsys):
    monkeypatch.chdir(project)
    assert cli.main(["run", "--allow-unverified", "--jobs", "1"]) == 0
    out = capsys.readouterr().out
    assert "same budget" in out and "report" in out

    results = json.loads((project / "results" / "results.json").read_text(encoding="utf-8"))
    assert results["data"]["md5_matches_zenodo"] is False
    assert (project / "results" / "sku_parameters.csv").is_file()

    html = (project / "docs" / "analiza.html").read_text(encoding="utf-8")
    assert "__DATA__" not in html and "/*__FONTS__*/" not in html
    # self-contained: nothing is loaded from the network
    assert not re.search(r"""(?:src|href)=["']https?://""", html.split("<script>")[0])
    assert "@font-face" in html
    embedded = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(embedded.replace("<\\/", "</"))["data"]["n_eligible"] == results["data"]["n_eligible"]


def test_report_rebuilds_from_results(project, monkeypatch):
    monkeypatch.chdir(project)
    if not (project / "results" / "results.json").exists():
        cli.main(["run", "--allow-unverified", "--jobs", "1"])
    assert cli.main(["report", "--report", "docs/again.html"]) == 0
    assert (project / "docs" / "again.html").read_text(encoding="utf-8") == (project / "docs" / "analiza.html").read_text(
        encoding="utf-8"
    )


def test_notice_marks_a_preview(project, monkeypatch, tmp_path):
    monkeypatch.chdir(project)
    if not (project / "results" / "results.json").exists():
        cli.main(["run", "--allow-unverified", "--jobs", "1"])
    results = json.loads((project / "results" / "results.json").read_text(encoding="utf-8"))
    page = render(results, tmp_path / "preview.html", notice="Preview on synthetic data")
    assert '"notice":"Preview on synthetic data"' in page.read_text(encoding="utf-8")
    assert "notice" not in results["meta"]  # the caller's dict is left untouched


def test_every_reference_is_cited_and_every_citation_resolves():
    """The literature list and the "i" texts must stay in step."""
    from importlib import resources

    template = (resources.files("magazyn") / "templates" / "dashboard.html").read_text(encoding="utf-8")
    refs_block = template.split("const REFS = [", 1)[1].split("];", 1)[0]
    keys = re.findall(r'^\s*\["([a-z0-9]+)",', refs_block, re.M)
    assert len(keys) == len(set(keys)) >= 25
    cited = set()
    for call in re.findall(r"\bc\(([^)]*)\)", template.split("const REF_NO", 1)[1]):
        cited.update(re.findall(r'"([a-z0-9]+)"', call))
    assert cited - set(keys) == set(), f"citations without a reference: {cited - set(keys)}"
    assert set(keys) - cited == set(), f"references never cited: {set(keys) - cited}"


def test_extra_result_files_become_sections(project, monkeypatch, tmp_path):
    """retraining.json and stockouts.json next to results.json are merged into the page data."""
    from magazyn.report import load_results

    monkeypatch.chdir(project)
    if not (project / "results" / "results.json").exists():
        cli.main(["run", "--allow-unverified", "--jobs", "1"])
    results_dir = tmp_path / "results"
    shutil.copytree(project / "results", results_dir)
    assert "retraining" not in load_results(results_dir / "results.json")
    (results_dir / "retraining.json").write_text(json.dumps({"design": {"scenarios": [1]}, "families": {}}))
    (results_dir / "stockouts.json").write_text(json.dumps({"data": {"n_series": 1}}))
    merged = load_results(results_dir / "results.json")
    assert merged["retraining"]["design"]["scenarios"] == [1] and merged["stockouts"]["data"]["n_series"] == 1


def test_stockouts_command(tmp_path, monkeypatch, capsys):
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(2)
    rows = []
    for s in range(40):
        for d, day in enumerate(pd.date_range("2024-04-01", periods=20).strftime("%Y-%m-%d")):
            sale = np.zeros(24)
            sale[6:22] = rng.poisson(3, 16)
            status = np.zeros(24, dtype=np.int64)
            if (s + d) % 3 == 0:
                status[18:] = 1
                sale[18:] = 0
            rows.append((s % 5, s, s % 2, day, sale.tolist(), status.tolist()))
    data = tmp_path / "data"
    data.mkdir()
    pd.DataFrame(rows, columns=["store_id", "product_id", "first_category_id", "dt", "hours_sale", "hours_stock_status"]).to_parquet(
        data / "train.parquet", index=False
    )
    monkeypatch.chdir(tmp_path)
    assert cli.find_frn(tmp_path) == (data / "train.parquet").resolve()
    assert cli.main(["stockouts"]) == 0
    out = capsys.readouterr().out
    assert "recovered demand" in out and (tmp_path / "results" / "stockouts.json").is_file()
