"""The workbench: calibrations measured side by side, and the step that makes one the client app's input.

A calibration is one choice of algorithm, groups of variables and make-up of the weekly plan
line (planrun.settings_code). Three things happen to it, each a function below:

    calibrate   compute it into results/_candidate, with its record (results/_candidate/record.json)
    compare     the candidate next to the calibration in use, as a table for the proposal
    keep        file the candidate's record among the measured ones, results/calibrations/<id>.json
    promote     make the candidate the input of the client app: its plan.json and tables replace
                those in results/, its record is filed, and the client app is rendered again
    render      the page for the data scientist (docs/pracownia.html): the calibration in use,
                every measured one next to it, and a form that writes the settings of a new run

A record is an extract of the candidate's plan.json; nothing in it is computed anew except the
means of published per-test values. checks/verify_plan.py recomputes the candidate with a second
implementation and stamps the record; without the stamp a record is neither filed nor shown, and
a candidate is not promoted. The record of the calibration in use is always the one of the run
that wrote results/plan.json: measuring the same settings again does not replace it.

The page computes nothing. It cannot start a run either: a run is started on GitHub
(.github/workflows/recalibrate.yml), with the settings the page writes. The run proposes its
result as a branch; merging the proposal is the approval.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from importlib import resources
from pathlib import Path

from . import __version__, macro as mc, planrun as pr, yearmodel as ym, yearshape as ys
from .planapp import _fonts_css, render_app_file

RECORDS = "calibrations"  # folder of the records, under the results folder
CANDIDATE = "_candidate"  # folder of the calibration computed last, under the results folder
TABLES = ("plan.json", "plan_products.csv", "plan_weeks.csv", "plan_months.csv")  # what the client app's input consists of
REPOSITORY = "dr-ernest-bielinis/magazyn"  # where runs are started; a run on GitHub names its own repository
WORKFLOW = "recalibrate.yml"
SCRIPTS = ("app.i18n.js", "workbench.js")


def _mean(values: list) -> float | None:
    known = [v for v in values if v is not None]
    return sum(known) / len(known) if known else None


def calibration_record(results: dict) -> dict:
    """What the workbench shows about one calibration, taken from its results (the content of plan.json)."""
    meta, data, model, totals = results["meta"], results["data"], results["model"], results["totals"]
    year, month = model["products"]["year"], model["products"]["month"]
    store = results["scopes"]["store"]
    week, lines = store["accuracy"], model["shape"]["comparison"]
    folds = [{
        "origin": fold["origin"], "plan_start": fold["plan_start"], "test_end": fold["test_end"], "n": fold["n"],
        "year_r2": year["folds"][k]["r2"], "year_wape": year["folds"][k]["wape"],
        "week_r2": week["folds"][k]["r2"], "week_mape": week["folds"][k]["mape"],
    } for k, fold in enumerate(model["folds"])]
    half = len(folds) // 2  # the older half of the tests decides between approaches; the later half only reports

    def split(key: str) -> dict:
        values = [fold[key] for fold in folds]
        return {"chosen": _mean(values[:half]), "confirmed": _mean(values[half:]), "last": values[-1]}

    config = meta["config"]
    return {
        "id": meta["calibration"]["id"], "code": meta["calibration"]["code"], "blocked": meta["calibration"]["blocked"],
        "learner": config["model"]["learner"], "groups": config["model"]["groups"], "line": config["members"],
        "generated": meta["generated"], "version": meta["version"], "software": meta["software"],
        "data": {
            "store": meta["store"], "state": meta["state"], "products": data["n_products"], "weeks": data["n_weeks"],
            "first_week": data["first_week"], "last_week_end": data["last_week_end"],
            "plan_start": data["plan_start"], "plan_end": data["plan_end"], "horizon": data["horizon"],
            "files": [{"name": f["name"], "sha256": f["sha256"]} for f in data["files"]],
        },
        "model": {
            "spec": model["spec"], "features": model["features"], "feature_groups": model["feature_groups"],
            "groups_available": model["groups_available"], "importance": model["importance"],
            # the macro-economic series a calibration read, with the values on its plan days; None when it reads none
            "macro": model.get("macro"),
            "rows": model["training"]["rows"], "rows_possible": model["training"]["rows_possible"],
            "guard": {"factor": model["guard"]["factor"], "plan_weeks": model["guard"]["plan"]["weeks"],
                      "test_weeks": model["guard"]["test"]["weeks"], "test_of_weeks": model["guard"]["test"]["of_weeks"]},
            "members_used": model["shape"]["members_used"],
        },
        "tests": {"folds": folds, "choice_folds": half},
        "accuracy": {
            "year": {
                "test_r2": year["test"]["r2"], "test_r2_range": year["test"]["r2_range"], "test_wape": year["test"]["wape"],
                "test_n": year["test"]["n"], "train_r2": year["train_all"]["r2"], "train_wape": year["train_all"]["wape"],
                "last_year_r2": year["comparable"]["last_year_r2"], "comparable_r2": year["comparable"]["model_r2"],
                "against_last_year": year["comparable"]["r2_against_last_year"], "choice": split("year_r2"),
            },
            "month": {
                "test_r2": month["test"]["r2"], "test_wape": month["test"]["wape"], "test_n": month["test"]["n"],
                "train_r2": month["train_all"]["r2"], "last_year_r2": month["comparable"]["last_year_r2"],
                "comparable_r2": month["comparable"]["model_r2"], "against_last_year": month["comparable"]["r2_against_last_year"],
            },
            "week": {
                "test_r2": week["test"]["r2"], "test_r2_range": week["test"]["r2_range"], "test_mape": week["test"]["mape"],
                "train_r2": week["train_all"]["r2"], "train_mape": week["train_all"]["mape"],
                # how far the store's yearly total is off: an error of level, which the R2 within a year punishes
                "test_year_error": week["test"]["year_error"], "train_year_error": week["train_all"]["year_error"],
                "fit_r2": store["fit"]["r2"], "hindsight_r2": lines["hindsight"]["r2"], "choice": split("week_r2"),
            },
        },
        "plan": {
            "units": totals["plan_units"], "value": totals["plan_value"], "last_year_units": totals["last_year_units"],
            "products": totals["n"], "less": totals["less"]["n"], "more": totals["more"]["n"], "same": totals["same"]["n"],
            "new": totals["new"]["n"],
        },
        "checks": {},
    }


def record_path(results_dir: str | Path, calibration: str) -> Path:
    """Where the record of a measured calibration is filed."""
    return Path(results_dir) / RECORDS / f"{calibration}.json"


def candidate_record(results_dir: str | Path) -> Path:
    """Where the record of the candidate waits until it is filed."""
    return Path(results_dir) / CANDIDATE / "record.json"


def write_record(results: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(calibration_record(results), ensure_ascii=False, allow_nan=False, indent=1) + "\n", encoding="utf-8")
    return path


def _verified_candidate(results_dir: Path) -> tuple[dict, dict]:
    """The candidate's results and its record; an error unless the second implementation has stamped this very run."""
    candidate = results_dir / CANDIDATE
    results = json.loads((candidate / "plan.json").read_text(encoding="utf-8"))
    record = json.loads(candidate_record(results_dir).read_text(encoding="utf-8"))
    stamp = record["checks"].get("verify_plan")
    if not stamp or stamp["differences"] != 0 or record["generated"] != results["meta"]["generated"] or record["id"] != results["meta"]["calibration"]["id"]:
        raise ValueError(f"calibration {results['meta']['calibration']['id']} has not passed checks/verify_plan.py: "
                         f"run it on {candidate} with --record {candidate_record(results_dir)} first")
    return results, record


def _in_use(results_dir: Path) -> str | None:
    plan = results_dir / "plan.json"
    return json.loads(plan.read_text(encoding="utf-8"))["meta"].get("calibration", {}).get("id") if plan.is_file() else None


def read_records(results_dir: str | Path) -> list[dict]:
    """Every record of the results folder, oldest first by name; each must carry the stamp of the second implementation."""
    records = []
    for path in sorted((Path(results_dir) / RECORDS).glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if record["id"] != path.stem:
            raise ValueError(f"{path} holds the record of calibration {record['id']}")
        stamp = record["checks"].get("verify_plan")
        if not stamp or stamp["differences"] != 0:
            raise ValueError(f"{path} has not passed checks/verify_plan.py; run it with --record before showing the calibration")
        records.append(record)
    return records


def calibrate(m5_path: str | Path, cfg: pr.PlanConfig, results_dir: str | Path, log=print) -> Path:
    """Compute one calibration into results/_candidate and write its record. Returns the candidate's plan.json."""
    results_dir = Path(results_dir)
    candidate = results_dir / CANDIDATE
    if candidate.exists():
        shutil.rmtree(candidate)
    path = pr.run_plan(m5_path, candidate, cfg, log=log, cache_dir=results_dir / "cache")
    record = write_record(json.loads(path.read_text(encoding="utf-8")), candidate_record(results_dir))
    log(f"Wrote {record}")
    return path


def keep(results_dir: str | Path, log=print) -> Path | None:
    """File the verified candidate's record among the measured calibrations. Returns the file, or None when nothing was filed.

    The calibration in use keeps the record of the run that wrote results/plan.json; only `promote` replaces it.
    """
    results_dir = Path(results_dir)
    results, _ = _verified_candidate(results_dir)
    calibration = results["meta"]["calibration"]["id"]
    if calibration == _in_use(results_dir):
        log(f"Calibration {calibration} is the one in use: its record stays the one of the run that wrote {results_dir / 'plan.json'}")
        return None
    path = record_path(results_dir, calibration)
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(candidate_record(results_dir), path)
    log(f"Filed {path}")
    return path


def promote(results_dir: str | Path, app_path: str | Path, log=print) -> Path:
    """Make the candidate the input of the client app. Refused unless the client app can describe it and it has been verified."""
    results_dir = Path(results_dir)
    candidate = results_dir / CANDIDATE
    calibration = json.loads((candidate / "plan.json").read_text(encoding="utf-8"))["meta"]["calibration"]
    if calibration["blocked"]:
        raise ValueError(f"calibration {calibration['id']} cannot feed the client app: its {' and '.join(calibration['blocked'])} "
                         "is not the one the client app describes")
    _verified_candidate(results_dir)
    for name in TABLES:
        shutil.copyfile(candidate / name, results_dir / name)
    record_path(results_dir, calibration["id"]).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(candidate_record(results_dir), record_path(results_dir, calibration["id"]))
    page = render_app_file(results_dir / "plan.json", app_path)
    log(f"Calibration {calibration['id']} is now the input of the client app: {results_dir / 'plan.json'}, {page}")
    return page


def comparison(results_dir: str | Path) -> str:
    """The candidate next to the calibration that feeds the client app now: the text of a proposal, in Markdown.

    Read before `promote`, while results/plan.json is still the calibration in use. Its side of the table is
    taken from that file itself, so a recalibration with the same settings is set against what is published,
    not against its own record.
    """
    results_dir = Path(results_dir)
    new = json.loads(candidate_record(results_dir).read_text(encoding="utf-8"))
    old = calibration_record(json.loads((results_dir / "plan.json").read_text(encoding="utf-8")))
    half, n = new["tests"]["choice_folds"], len(new["tests"]["folds"])
    rows = [
        (f"R² product-year, validation folds ({half})", lambda r: r["accuracy"]["year"]["choice"]["chosen"], "{:.1%}"),
        (f"R² product-year, hold-out folds ({n - half})", lambda r: r["accuracy"]["year"]["choice"]["confirmed"], "{:.1%}"),
        (f"R² store-week, validation folds ({half})", lambda r: r["accuracy"]["week"]["choice"]["chosen"], "{:.1%}"),
        (f"R² store-week, hold-out folds ({n - half})", lambda r: r["accuracy"]["week"]["choice"]["confirmed"], "{:.1%}"),
        ("R² product-month, all folds", lambda r: r["accuracy"]["month"]["test_r2"], "{:.1%}"),
        ("R² product-year, in-sample", lambda r: r["accuracy"]["year"]["train_r2"], "{:.1%}"),
        ("Predictors", lambda r: r["model"]["features"], "{:,.0f}"),
        ("Plan, units", lambda r: r["plan"]["units"], "{:,.0f}"),
    ]

    def show(value, form: str) -> str:
        return "–" if value is None else form.format(value)

    lines = [f"## Calibration `{new['id']}`", "", f"`{new['code']}`", "",
             f"| Measure | this run | production (`{old['id']}`) |", "|---|---:|---:|"]
    lines += [f"| {name} | {show(get(new), form)} | {show(get(old), form)} |" for name, get, form in rows]
    stamp = new["checks"].get("verify_plan")
    lines += ["", "Verification by the independent reimplementation: "
              + (f"{stamp['comparisons']} values compared, {stamp['differences']} mismatches." if stamp else "not run yet.")]
    lines += ["", "Selection is made on the validation folds (the older half); the hold-out folds report the generalisation error "
                  "and are not a criterion."]
    if old["id"] == new["id"]:  # the same settings on the same data: a recalibration, which must reproduce what is published
        pairs = [(get(new), get(old)) for _, get, _ in rows]
        gap = max(abs(a - b) for a, b in pairs if a is not None and b is not None)
        lines += ["", f"Same configuration and data as the production calibration. Largest difference between this run and "
                      f"the published values of the measures above: {gap:.3g}."]
    lines += ["", ("Deployment gate: passed. This calibration can replace the client app's input." if not new["blocked"] else
                   f"Deployment gate: experiment only. The client app does not document its {' and '.join(new['blocked'])}.")]
    return "\n".join(lines) + "\n"


def workbench_data(results_dir: str | Path, repository: str | None = None) -> dict:
    """Everything the workbench page shows: the records, which one feeds the client app, and what a new run can choose."""
    results_dir = Path(results_dir)
    plan = json.loads((results_dir / "plan.json").read_text(encoding="utf-8"))
    selected = plan["meta"].get("calibration", {}).get("id")
    records = read_records(results_dir)
    current = next((r for r in records if r["id"] == selected), None)
    if current is None:
        raise ValueError(f"{results_dir / 'plan.json'} is calibration {selected}, which has no record in {results_dir / RECORDS}")
    if current["generated"] != plan["meta"]["generated"]:
        raise ValueError(f"the record of calibration {selected} was written for another run than {results_dir / 'plan.json'}")
    return {
        "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "version": __version__,
        "repository": repository or os.environ.get("GITHUB_REPOSITORY") or REPOSITORY, "workflow": WORKFLOW,
        "selected": selected, "records": records,
        "options": {
            "settings": list(pr.SETTINGS), "learners": list(ym.LEARNERS), "groups": current["model"]["groups_available"],
            "base": list(ym.BASE_GROUPS), "members": list(ys.MEMBERS),
            # what the client app can describe; a run with anything else is measured, not published
            "client": {"learner": ym.LEARNERS[0], "line": list(ys.MEMBERS), "groups": list(pr.CLIENT_GROUPS)},
        },
        # the macro-economic series a calibration can read: sources with checksums, the publication rule, the predictors
        "macro": {**mc.sources(), "names": list(mc.NAMES)},
    }


def workbench_script() -> str:
    templates = resources.files("magazyn") / "templates"
    return "\n".join((templates / name).read_text(encoding="utf-8") for name in SCRIPTS)


def render_workbench(results_dir: str | Path, out_path: str | Path, repository: str | None = None) -> Path:
    """Write the workbench page: one self-contained file with the look of the client app."""
    templates = resources.files("magazyn") / "templates"
    page = (templates / "workbench.html").read_text(encoding="utf-8")
    style = (templates / "app.html").read_text(encoding="utf-8").split("<style>", 1)[1].split("</style>", 1)[0]
    if style.count("/*__FONTS__*/") != 1:
        raise ValueError("the styles of the client app must hold the font marker exactly once")
    payload = json.dumps(workbench_data(results_dir, repository), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")  # keep the JSON inert inside a <script> element
    for marker in ("/*__STYLE__*/", "/*__APP__*/", "__DATA__"):
        if page.count(marker) != 1:
            raise ValueError(f"template marker {marker} must appear exactly once")
    # the data goes in last, so nothing inside it can be mistaken for a marker
    page = (page.replace("/*__STYLE__*/", style.replace("/*__FONTS__*/", _fonts_css()))
            .replace("/*__APP__*/", workbench_script()).replace("__DATA__", payload))
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    return out_path
