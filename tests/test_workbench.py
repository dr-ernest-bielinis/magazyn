"""The workbench: records of calibrations, the step that makes one the client app's input, and the page (in a real browser)."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
from pathlib import Path

import pytest

from magazyn import cli, planrun as pr, workbench as wb, yearmodel as ym, yearshape as ys
from magazyn.planapp import app_script, render_app

ROOT = Path(__file__).parent.parent
# eight tests, as in the published plan: the four oldest decide between approaches and the last shares no week with them
FAST = pr.PlanConfig(n_folds=8, model=ym.ModelConfig(max_iter=20, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5))
POLISH_LETTERS = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
REFERENCE = pr.settings_code(FAST)
FEWER_GROUPS = "groups=level,assortment,season,calendar"
OTHER_LINE = "line=model,season"
REGRESSION = "learner=glm_poisson"


def _check(name: str):
    """A script of checks/ as a module: the acceptance checks are run on the fixture too."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "checks" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def bench(m5_zip, tmp_path_factory):
    """Four calibrations of the synthetic store, each reproduced by the second implementation; the first feeds the client app."""
    root = tmp_path_factory.mktemp("bench")
    results, docs = root / "results", root / "docs"
    verify = _check("verify_plan")
    ids = {}
    for settings in (REFERENCE, FEWER_GROUPS, OTHER_LINE, REGRESSION):
        path = wb.calibrate(m5_zip, pr.parse_settings(settings, FAST), results, log=lambda *_: None)
        plan = json.loads(path.read_text(encoding="utf-8"))
        ids[settings] = plan["meta"]["calibration"]["id"]
        assert verify.main(m5_zip, results / wb.CANDIDATE, results / "cache", wb.candidate_record(results))
        if settings == REFERENCE:
            wb.promote(results, docs / "index.html", log=lambda *_: None)
        else:
            assert wb.keep(results, log=lambda *_: None) == wb.record_path(results, ids[settings])
        if settings == FEWER_GROUPS:
            shutil.copyfile(path, root / "fewer_groups.json")
    page = wb.render_workbench(results, docs / "pracownia.html", repository="someone/magazyn")
    return {"root": root, "results": results, "docs": docs, "ids": ids, "page": page, "m5": m5_zip,
            "records": {r["id"]: r for r in wb.read_records(results)}}


def test_four_calibrations_one_of_them_in_use(bench):
    records, ids = bench["records"], bench["ids"]
    assert len(set(ids.values())) == 4 and set(records) == set(ids.values())
    plan = json.loads((bench["results"] / "plan.json").read_text(encoding="utf-8"))
    assert plan["meta"]["calibration"]["id"] == ids[REFERENCE]
    assert {s: records[i]["blocked"] for s, i in ids.items()} == {REFERENCE: [], FEWER_GROUPS: [], OTHER_LINE: ["line"], REGRESSION: ["learner"]}
    assert all(r["checks"]["verify_plan"]["differences"] == 0 and r["checks"]["verify_plan"]["comparisons"] > 200 for r in records.values())
    # the forecasts of the reference were reused for the other line: three models were trained, not four
    assert len(list((bench["results"] / "cache").glob("plan_*.npz"))) == 3


def test_record_is_an_extract_of_the_results(bench):
    plan = json.loads((bench["results"] / "plan.json").read_text(encoding="utf-8"))
    record = bench["records"][bench["ids"][REFERENCE]]
    fresh = wb.calibration_record(plan)
    assert {k: v for k, v in record.items() if k != "checks"} == {k: v for k, v in fresh.items() if k != "checks"} and fresh["checks"] == {}
    year, week = plan["model"]["products"]["year"], plan["scopes"]["store"]["accuracy"]
    assert record["tests"]["choice_folds"] == 4 and len(record["tests"]["folds"]) == 8  # eight tests: the four oldest decide
    values = [f["r2"] for f in year["folds"]]
    assert record["accuracy"]["year"]["choice"] == {"chosen": pytest.approx(sum(values[:4]) / 4), "confirmed": pytest.approx(sum(values[4:]) / 4), "last": values[-1]}
    values = [f["r2"] for f in week["folds"]]
    assert record["accuracy"]["week"]["choice"]["confirmed"] == pytest.approx(sum(values[4:]) / 4)
    assert [f["origin"] for f in record["tests"]["folds"]] == pr.fold_origins(plan["data"]["n_weeks"], FAST)
    assert record["accuracy"]["year"]["test_r2"] == year["test"]["r2"] and record["accuracy"]["year"]["train_r2"] == year["train_all"]["r2"]
    assert record["accuracy"]["week"]["test_r2"] == week["test"]["r2"] and record["accuracy"]["month"]["test_r2"] == plan["model"]["products"]["month"]["test"]["r2"]
    assert (record["accuracy"]["week"]["test_year_error"], record["accuracy"]["week"]["train_year_error"]) == (week["test"]["year_error"], week["train_all"]["year_error"])
    assert record["plan"]["units"] == plan["totals"]["plan_units"] and record["model"]["rows"] == plan["model"]["training"]["rows"]
    assert record["code"] == REFERENCE and record["learner"] == "boosting_poisson" and record["line"] == list(ys.MEMBERS)
    assert json.dumps(record, allow_nan=False)


def test_a_group_left_out_is_left_out_of_everything_that_is_published(bench):
    plan = json.loads((bench["root"] / "fewer_groups.json").read_text(encoding="utf-8"))
    model, full = plan["model"], json.loads((bench["results"] / "plan.json").read_text(encoding="utf-8"))["model"]
    assert list(model["feature_groups"]) == ["level", "assortment", "season", "calendar"] == list(model["importance"])
    assert model["features"] == sum(model["feature_groups"].values()) == len(model["feature_names"]) < full["features"]
    assert model["groups_available"] == full["groups_available"] == full["feature_groups"]
    assert not [name for name in model["feature_names"] if name.startswith("ev_") or name in ("day_length", "radiation")]
    assert model["spec"]["categorical"] == ["dept", "cat"] and model["training"]["rows"] == full["training"]["rows"]  # the same training rows
    assert plan["totals"]["plan_units"] != json.loads((bench["results"] / "plan.json").read_text(encoding="utf-8"))["totals"]["plan_units"]


def test_another_line_uses_the_same_forecasts(bench):
    records, ids = bench["records"], bench["ids"]
    ref, other = records[ids[REFERENCE]], records[ids[OTHER_LINE]]
    assert other["line"] == ["model", "season"] and other["model"]["features"] == ref["model"]["features"]
    assert other["model"]["importance"] == ref["model"]["importance"] and other["model"]["guard"] == ref["model"]["guard"]
    assert other["accuracy"]["week"]["test_r2"] != ref["accuracy"]["week"]["test_r2"]
    assert other["accuracy"]["week"]["hindsight_r2"] == ref["accuracy"]["week"]["hindsight_r2"]  # the limit does not depend on the choice


def test_regression_is_described_as_what_it_is(bench):
    spec = bench["records"][bench["ids"][REGRESSION]]["model"]["spec"]
    assert spec["estimator"] == "PoissonRegressor" and spec["loss"] == "poisson" and spec["link"] == "log" and spec["learner"] == "glm_poisson"
    assert (spec["alpha"], spec["tail"], spec["solver"]) == (ym.GLM_ALPHA, ym.GLM_TAIL, "newton-cholesky") and "trees" not in spec


def test_promote_refuses_what_the_client_app_cannot_describe_and_what_was_not_verified(bench, tmp_path):
    results = tmp_path / "results"
    shutil.copytree(bench["results"], results)
    before = (results / "plan.json").read_bytes()
    # the candidate left in the folder is the regression: measured, not publishable
    with pytest.raises(ValueError, match="cannot feed the client app"):
        wb.promote(results, tmp_path / "index.html", log=lambda *_: None)
    # a publishable candidate whose record has no stamp is neither promoted nor filed
    path = wb.calibrate(bench["m5"], pr.parse_settings(FEWER_GROUPS, FAST), results, log=lambda *_: None)
    filed = wb.record_path(results, bench["ids"][FEWER_GROUPS]).read_bytes()
    for step in (lambda: wb.promote(results, tmp_path / "index.html", log=lambda *_: None), lambda: wb.keep(results, log=lambda *_: None)):
        with pytest.raises(ValueError, match="has not passed"):
            step()
    assert (results / "plan.json").read_bytes() == before and not (tmp_path / "index.html").exists()
    assert wb.record_path(results, bench["ids"][FEWER_GROUPS]).read_bytes() == filed
    # stamped by the second implementation, it becomes the input of the client app
    rid = json.loads(path.read_text(encoding="utf-8"))["meta"]["calibration"]["id"]
    assert _check("verify_plan").main(bench["m5"], results / wb.CANDIDATE, results / "cache", wb.candidate_record(results))
    page = wb.promote(results, tmp_path / "index.html", log=lambda *_: None)
    assert wb.record_path(results, rid).read_bytes() == wb.candidate_record(results).read_bytes()
    assert json.loads((results / "plan.json").read_text(encoding="utf-8"))["meta"]["calibration"]["id"] == rid == bench["ids"][FEWER_GROUPS]
    for name in wb.TABLES:
        assert (results / name).read_bytes() == (results / wb.CANDIDATE / name).read_bytes()
    assert '"calibration":{"id":"%s"' % rid in page.read_text(encoding="utf-8")
    data = wb.workbench_data(results)
    assert data["selected"] == rid and len(data["records"]) == 4


def test_measuring_the_calibration_in_use_again_leaves_its_record_alone(bench, tmp_path):
    """The record of the calibration in use belongs to the run that wrote plan.json: only promote replaces it."""
    results = tmp_path / "results"
    shutil.copytree(bench["results"], results)
    path = wb.record_path(results, bench["ids"][REFERENCE])
    before = path.read_bytes()
    wb.calibrate(bench["m5"], pr.parse_settings(REFERENCE, FAST), results, log=lambda *_: None)
    assert _check("verify_plan").main(bench["m5"], results / wb.CANDIDATE, results / "cache", wb.candidate_record(results))
    log: list[str] = []
    assert wb.keep(results, log=log.append) is None and "is the one in use" in log[0]
    assert path.read_bytes() == before and wb.workbench_data(results)["selected"] == bench["ids"][REFERENCE]
    text = wb.comparison(results)  # a recalibration is set against what is published, and reproduces it
    assert "Largest difference between this run and the published numbers in the measures above: 0." in text


def test_a_record_of_another_run_or_without_a_stamp_is_not_shown(bench, tmp_path):
    results = tmp_path / "results"
    shutil.copytree(bench["results"], results)
    path = wb.record_path(results, bench["ids"][REFERENCE])
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(record | {"generated": "2001-01-01 00:00"}), encoding="utf-8")
    with pytest.raises(ValueError, match="another run"):
        wb.workbench_data(results)
    path.unlink()
    with pytest.raises(ValueError, match="no record"):
        wb.workbench_data(results)
    path.write_text(json.dumps(record), encoding="utf-8")
    other = wb.record_path(results, bench["ids"][REGRESSION])
    unstamped = json.loads(other.read_text(encoding="utf-8")) | {"checks": {}}
    other.write_text(json.dumps(unstamped), encoding="utf-8")
    with pytest.raises(ValueError, match="has not passed"):
        wb.render_workbench(results, tmp_path / "pracownia.html")
    other.write_text(json.dumps(unstamped | {"checks": {"verify_plan": {"comparisons": 257, "differences": 1}}}), encoding="utf-8")
    with pytest.raises(ValueError, match="has not passed"):
        wb.read_records(results)
    assert not (tmp_path / "pracownia.html").exists()


def test_comparison_sets_the_candidate_against_what_is_published(bench):
    text = wb.comparison(bench["results"])  # the candidate left in the folder is the regression
    ids, records = bench["ids"], bench["records"]
    new, old = records[ids[REGRESSION]], records[ids[REFERENCE]]
    assert f"## Calibration `{ids[REGRESSION]}`" in text and f"in use now (`{ids[REFERENCE]}`)" in text and f"`{new['code']}`" in text
    row = next(line for line in text.splitlines() if line.startswith("| R² of the product-year, tests of the choice (4)"))
    assert row.split("|")[2:4] == [f" {new['accuracy']['year']['choice']['chosen']:.1%} ", f" {old['accuracy']['year']['choice']['chosen']:.1%} "]
    assert f"{new['checks']['verify_plan']['comparisons']} comparisons, 0 differences" in text
    assert "measured only. Its learner is not the one the client app describes" in text and "Largest difference" not in text


def test_workbench_page_is_one_file_with_the_look_of_the_client_app(bench):
    html = bench["page"].read_text(encoding="utf-8")
    for marker in ("__DATA__", "/*__STYLE__*/", "/*__APP__*/", "/*__FONTS__*/"):
        assert marker not in html
    assert html.count("@font-face") == 2 and "Instrument Sans" in html and html.count("<script") == 2
    assert not re.search(r"""<(?:script|link|img|iframe)[^>]+(?:src|href)=["']https?://""", html)
    assert "url(http" not in html and "@import" not in html
    client = (bench["docs"] / "index.html").read_text(encoding="utf-8")
    style = client.split("<style>", 1)[1].split("</style>", 1)[0]
    assert style.strip() in html  # the same design system, taken from the client app at build time
    embedded = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    assert embedded["selected"] == bench["ids"][REFERENCE] and embedded["repository"] == "someone/magazyn" and embedded["workflow"] == "recalibrate.yml"
    assert {r["id"]: r for r in embedded["records"]} == bench["records"]
    assert embedded["options"] == {
        "settings": ["learner", "groups", "line"], "learners": list(ym.LEARNERS), "members": list(ys.MEMBERS),
        "groups": bench["records"][bench["ids"][REFERENCE]]["model"]["groups_available"],
        "client": {"learner": "boosting_poisson", "line": list(ys.MEMBERS)}}
    assert (ROOT / ".github" / "workflows" / embedded["workflow"]).is_file()


def test_workbench_data_cannot_break_out_of_its_script_element(bench, tmp_path, monkeypatch):
    data = wb.workbench_data(bench["results"])
    data["repository"] = "</script><script>window.hacked = 1</script>"
    monkeypatch.setattr(wb, "workbench_data", lambda *a, **k: data)
    html = wb.render_workbench(bench["results"], tmp_path / "x.html").read_text(encoding="utf-8")
    assert html.count("</script>") == 2 and "<\\/script>" in html


def test_workbench_sources_are_the_checked_ones():
    """A source shared with the client app is written the same way; every source of the workbench is cited or listed."""
    block = lambda js: js.split("const REFS = {", 1)[1].split("\n};", 1)[0]  # noqa: E731
    line = re.compile(r'^\s*([a-z0-9]+): (\[".*", (?:null|"https://[^"]+")\]),?$', re.M)
    client, bench_refs = dict(line.findall(block(app_script()))), dict(line.findall(block(wb.workbench_script())))
    assert len(bench_refs) >= 8 and len(bench_refs) == len([row for row in block(wb.workbench_script()).splitlines() if row.strip()])
    shared = set(client) & set(bench_refs)
    assert len(shared) >= 7 and all(client[key] == bench_refs[key] for key in shared)
    assert set(bench_refs) - set(client) == {"glm"}  # checked against the publisher's record before it was added
    cited = set(re.findall(r'refs: \[([^\]]*)\]', wb.workbench_script()))
    assert {key for group in cited for key in re.findall(r'"([a-z0-9]+)"', group)} <= set(bench_refs)


def test_workbench_names_every_choice_in_both_languages():
    js = wb.workbench_script()
    for key in (*ym.LEARNERS, *ys.MEMBERS):
        assert re.search(rf"\b{key}: \{{\s*name: \[\"[^\"]+\", \"[^\"]+\"\]", js), key
    for key in ym.GROUPS:
        assert re.search(rf'{key}: \["[^"]+", "[^"]+"\]', js.split("const GROUP_SHORT = {", 1)[1].split("};", 1)[0]), key
        assert re.search(rf'{key}: \["[^"]+", "[^"]+"\]', js.split("  group: {", 1)[1].split("},", 1)[0]), key
    english = re.findall(r'L\((?:`[^`]*`|"[^"]*"),\s*(`[^`]*`|"[^"]*")\)', js)
    assert len(english) > 80 and not [text for text in english if POLISH_LETTERS & set(text)]


def test_workflow_runs_the_same_steps_as_the_commands(bench):
    text = (ROOT / ".github" / "workflows" / "recalibrate.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch" in text and "contents: write" in text and "pull-requests: write" in text
    for step in ('magazyn check --m5 "$M5_FILE"', 'magazyn calibrate --m5 "$M5_FILE" --set "$SETTINGS" $FOR_CLIENT', "checks/verify_plan.py",
                 "--record results/_candidate/record.json", "magazyn compare --out proposal.md", "magazyn keep", "magazyn promote",
                 "checks/verify_app.py docs/index.html results/plan.json", "magazyn workbench", "checks/verify_workbench.py docs/pracownia.html results", "gh pr create"):
        assert step in text, step
    order = [text.index(step) for step in ("magazyn check", "magazyn calibrate", "checks/verify_plan.py", "magazyn compare", "magazyn keep", "magazyn promote", "magazyn workbench", "git push")]
    assert order == sorted(order)  # checked before compared, compared before promoted, nothing pushed before every check
    assert "${{ inputs.settings }}" not in "".join(line for line in text.splitlines() if line.lstrip().startswith(("run:", "uv ", "git ", "echo ")))
    from magazyn.pipeline import M5_ZENODO_MD5

    assert "zenodo.org/records/12636070/files/m5-forecasting-accuracy.zip" in text and len(M5_ZENODO_MD5) == 32
    default = re.search(r'default: "(learner=[^"]+)"', text).group(1)
    assert default == pr.settings_code(pr.PlanConfig())  # a run with nothing changed is a recalibration of what is published


def test_commands_of_the_workbench(bench, tmp_path, capsys):
    results = tmp_path / "results"
    assert cli.main(["calibrate", "--m5", str(bench["m5"]), "--results", str(results), "--set", "learner=glm_poisson;line=model"]) == 0
    out = capsys.readouterr().out
    assert "settings learner=glm_poisson;groups=level,assortment,season,climate,events,calendar;line=model" in out
    assert "cannot describe this learner and line" in out and f"--record {wb.candidate_record(results)}" in out
    plan = json.loads((results / wb.CANDIDATE / "plan.json").read_text(encoding="utf-8"))
    assert plan["meta"]["config"]["n_folds"] == 8 and wb.candidate_record(results).is_file() and not (results / "calibrations").exists()
    for argv, message in ((["calibrate", "--results", str(results), "--set", "learner=prophet"], "unknown learner"),
                          (["calibrate", "--results", str(results), "--set", "learner=glm_poisson", "--for-client"], "cannot describe this learner"),
                          (["promote", "--results", str(results), "--app", str(tmp_path / "index.html")], "cannot feed the client app"),
                          (["keep", "--results", str(results)], "has not passed"),
                          (["workbench", "--results", str(results), "--out", str(tmp_path / "p.html")], "plan.json")):
        with pytest.raises(SystemExit) as stop:
            cli.main(argv)
        assert message in str(stop.value), argv
    assert not (tmp_path / "index.html").exists() and not (tmp_path / "p.html").exists()
    assert cli.main(["workbench", "--results", str(bench["results"]), "--out", str(tmp_path / "pracownia.html")]) == 0
    assert cli.main(["compare", "--results", str(bench["results"]), "--out", str(tmp_path / "proposal.md")]) == 0
    assert (tmp_path / "proposal.md").read_text(encoding="utf-8").startswith("## Calibration `")


# ----------------------------------------------------------------------------- in a real browser
def _launch(p):
    for kwargs in ({"channel": "chrome"}, {"executable_path": "/usr/bin/google-chrome", "args": ["--no-sandbox"]}, {}):
        try:
            return p.chromium.launch(**kwargs)
        except Exception:  # noqa: BLE001 - try the next way of finding a browser
            continue
    pytest.skip("no Chrome or Chromium found")


@pytest.mark.browser
def test_workbench_passes_its_acceptance_in_a_browser(bench):
    pytest.importorskip("playwright.sync_api", reason="playwright is not installed")
    assert _check("verify_workbench").main(bench["page"], bench["results"])


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_client_app_describes_a_model_with_fewer_groups_of_variables(bench, tmp_path, lang):
    """The calibration without climate and events as the client app's input: nothing on the page speaks of what the model was not given."""
    sync_api = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")
    results = json.loads((bench["root"] / "fewer_groups.json").read_text(encoding="utf-8"))
    page_path = render_app(results, tmp_path / "index.html")
    n, groups = results["model"]["features"], len(results["model"]["feature_groups"])
    absent = {"pl": ("długość dnia", "promieniowanie", "klimat", "FAO"), "en": ("day length", "radiation", "climate", "FAO")}[lang]
    with sync_api.sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{page_path.as_uri()}?lang={lang}#/method")
        page.wait_for_selector("#equations")
        whole = page.inner_text("#view")
        assert not [w for w in ("undefined", "NaN", "[object", *absent) if w in whole]
        where = page.inner_text("#equations")
        assert {"pl": f"{n} zmiennych: co po tygodniu o wiadomo o produkcie (poziom, trend, cena, te same tygodnie rok i dwa lata wcześniej) i o tygodniu, którego dotyczy prognoza (sezon, dni SNAP)",
                "en": f"{n} variables: what is known after week o about the product (level, trend, price, the same weeks one and two years earlier) and about the week being forecast (season, SNAP days)"}[lang] in where.replace("\u00a0", " ")
        opened = 0
        for group in ("INFO", "METHOD"):
            for name in page.evaluate(f"Object.keys(MAGAZYN.{group})"):
                page.evaluate(f"MAGAZYN.{group}.{name}()")
                page.wait_for_selector("#drawer.on")
                text = page.inner_text("#drawer")
                assert len(text) > 150 and not [w for w in ("undefined", "NaN", "[object", *absent) if w in text], (group, name)
                if group == "METHOD" and name == "model":
                    assert {"pl": f"{n} zmiennych w {groups} grupach", "en": f"{n} variables in {groups} groups"}[lang] in text.replace("\u00a0", " ")
                    assert page.locator("#drBody table").last.locator("tbody tr").count() == groups
                opened += 1
                page.keyboard.press("Escape")
                page.wait_for_selector("#drawer:not(.on)", state="attached")
        assert opened >= 20 and errors == []
        assert page.locator("#workbench").count() == 0  # opened from disk: the link to the second page is not offered
        browser.close()
