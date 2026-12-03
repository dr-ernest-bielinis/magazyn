"""Command line of Magazyn.

The product:

    magazyn plan                     find the M5 files below the current folder, compute the 52-week plan, write the app
    magazyn plan --m5 path/to/m5     the same with an explicit zip archive or folder with the CSV files
    magazyn app                      rebuild the app from results/plan.json without recomputing

The workbench of the model (docs/pracownia.html), for the person who calibrates it:

    magazyn calibrate --set "..."    compute one calibration (algorithm, groups of variables, make-up of the weekly
                                     line) into results/_candidate, with its record
    magazyn compare                  the candidate next to the calibration in use (the text of a proposal)
    magazyn keep                     file the verified candidate's record among the measured calibrations
    magazyn promote                  make the verified candidate the input of the client app
    magazyn workbench                rebuild the workbench from the records and results/plan.json

The analyses behind it (technical report, docs/analiza.html):

    magazyn run                      rolling-origin model comparison, safety stocks, service-level optimisation
    magazyn study                    retraining study: accuracy and stability under several retraining intervals (slow)
    magazyn stockouts                demand hidden behind stock-outs, on the FreshRetailNet-50K file
    magazyn report                   rebuild the technical report from the files in results/
    magazyn check                    verify the M5 archive against the checksum published on Zenodo
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
import zipfile
from dataclasses import replace
from pathlib import Path

from . import __version__
from .config import Config
from .data import CALENDAR_FILE, PRICES_FILE, SALES_FILE

M5_FILES = (CALENDAR_FILE, SALES_FILE, PRICES_FILE)
M5_URL = "https://zenodo.org/records/12636070"
HOW_TO_GET = (
    f"Download m5-forecasting-accuracy.zip (48 MB, CC BY 4.0) from {M5_URL}\n"
    "and put it into the data/ folder, or pass its location with --m5."
)


def _holds_m5(path: Path) -> bool:
    """True when `path` is a folder or a zip archive that holds the three M5 files."""
    if path.is_dir():
        return all((path / name).is_file() for name in M5_FILES)
    if path.is_file() and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            names = {n.rsplit("/", 1)[-1] for n in archive.namelist()}
        return all(name in names for name in M5_FILES)
    return False


SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "results", "docs", "src", "tests"}


def find_m5(start: Path, max_depth: int = 3) -> Path | None:
    """Look for the M5 data below `start`, then next to it (the parent folder, one level down).

    The verified archive wins, then any archive, then a folder with the CSV files.
    Code and output folders are skipped.
    """
    from .pipeline import M5_ZENODO_MD5, file_md5

    def search(root: Path, depth_limit: int, skip: Path | None = None) -> Path | None:
        zips: list[Path] = []
        folders: list[Path] = []

        def walk(folder: Path, depth: int) -> None:
            try:
                entries = sorted(folder.iterdir())
            except OSError:
                return
            if _holds_m5(folder):
                folders.append(folder)
            for entry in entries:
                if entry.is_file() and entry.suffix.lower() == ".zip" and _holds_m5(entry):
                    zips.append(entry)
                elif (
                    entry.is_dir()
                    and depth < depth_limit
                    and entry != skip
                    and entry.name not in SKIP_DIRS
                    and not entry.name.startswith(".")
                ):
                    walk(entry, depth + 1)

        walk(root, 0)
        for candidate in zips:
            if file_md5(candidate) == M5_ZENODO_MD5:
                return candidate
        if zips:
            return zips[0]
        return folders[0] if folders else None

    start = start.resolve()
    return search(start, max_depth) or search(start.parent, 1, skip=start)


def _resolve_m5(arg: str | None) -> Path:
    if arg:
        path = Path(arg).expanduser()
        if not path.exists():
            sys.exit(f"M5 data not found: {path}\n{HOW_TO_GET}")
        if not _holds_m5(path):
            sys.exit(f"{path} does not hold {', '.join(M5_FILES)}.\n{HOW_TO_GET}")
        return path
    path = find_m5(Path.cwd())
    if path is None:
        sys.exit(f"No M5 data found below or next to {Path.cwd()}.\n{HOW_TO_GET}")
    return path


def _checksum_line(path: Path) -> tuple[str, bool | None]:
    from .pipeline import M5_ZENODO_MD5, file_md5

    md5 = file_md5(path)
    if md5 is None:
        return "folder with CSV files: the archive checksum cannot be verified", None
    if md5 == M5_ZENODO_MD5:
        return f"md5 {md5} matches the Zenodo record", True
    return f"md5 {md5} does NOT match the Zenodo record ({M5_ZENODO_MD5})", False


def _signed(x: float, digits: int, suffix: str = "") -> str:
    """Signed number without a negative zero: -0.004 -> '0.00', 0.2 -> '+0.20'."""
    r = round(x, digits)
    return f"{0.0 if r == 0 else r:{'' if r == 0 else '+'}.{digits}f}{suffix}"


def _summary(results: dict) -> str:
    primary = results["primary_objective"]
    kb = results["benchmark_index"]
    level = results["calibration"]["levels"][kb]
    uniform = results["uniform"][kb]["test"]
    block = results["optimisation"][primary]
    same_budget, same_service = block["same_budget"], block["same_service"]
    fill = f"fill_{primary}"
    d_fill = same_budget["vs_uniform"][primary]["fill_diff"]
    d_cost = same_service["vs_uniform"][primary]["cost_ratio"]
    sel = results["accuracy"]["selected"]["test"]["all"]["wrmsse"]
    naive = results["accuracy"]["SNaive"]["test"]["all"]["wrmsse"]
    data = results["data"]
    fv = results["forecast_value"]
    eq = fv["models"][fv["benchmark_model"]]["selected_vs_model"]
    if eq["point"] is None:
        capital_line = f"  forecast value  benchmark {fv['benchmark_model']} does not reach the fill rate of the selected forecasts"
    else:
        capital_line = (
            f"  forecast value  capital at equal fill rate {_signed(eq['point'] * 100, 1, '%')} vs {fv['benchmark_model']} "
            f"(95% CI {_signed(eq['lo'] * 100, 1, '%')} to {_signed(eq['hi'] * 100, 1, '%')})"
        )
    return "\n".join(
        [
            "",
            f"  data            {data['n_eligible']} SKUs, store(s) {', '.join(data['stores_used'])}, "
            f"test year {results['design']['test'][0]} to {results['design']['test'][1]}",
            f"  forecast error  wRMSSE {sel:.3f} vs {naive:.3f} seasonal naive ({_signed((sel / naive - 1) * 100, 1, '%')})",
            capital_line,
            f"  uniform {level:.0%}     fill rate ({primary}) {uniform[fill]:.2%}, capital {uniform['capital']:,.0f} USD",
            f"  same budget     fill rate {same_budget['test'][fill]:.2%} "
            f"({_signed(d_fill['point'] * 100, 2)} pp, 95% CI {_signed(d_fill['lo'] * 100, 2)} to {_signed(d_fill['hi'] * 100, 2)})",
            f"  same service    capital {same_service['test']['capital']:,.0f} USD "
            f"({_signed(d_cost['point'] * 100, 1, '%')}, 95% CI {_signed(d_cost['lo'] * 100, 1, '%')} to {_signed(d_cost['hi'] * 100, 1, '%')})",
            "",
        ]
    )


def cmd_check(args: argparse.Namespace) -> int:
    path = _resolve_m5(args.m5)
    line, ok = _checksum_line(path)
    print(f"{path}\n  {line}")
    return 0 if ok is not False else 1


def _config(args: argparse.Namespace) -> Config:
    """Config with the command-line overrides applied."""
    cfg = Config()
    changes: dict = {}
    if getattr(args, "all_stores", False):
        changes["stores"] = ()
    elif getattr(args, "stores", None):
        changes["stores"] = tuple(args.stores)
    for name in (
        "lead_time_weeks", "review_weeks", "case_pack", "benchmark_level", "objective", "n_jobs", "refit_local", "refit_global",
    ):
        value = getattr(args, name, None)
        if value is not None:
            changes[name] = value
    if changes:
        cfg = replace(cfg, **changes)
    if cfg.benchmark_level not in cfg.service_levels:
        sys.exit(f"--benchmark-level must be one of {cfg.service_levels}")
    return cfg


def _checked_m5(args: argparse.Namespace) -> Path:
    path = _resolve_m5(args.m5)
    line, ok = _checksum_line(path)
    print(f"M5 data: {path}\n  {line}")
    if ok is False and not args.allow_unverified:
        sys.exit(
            "The file is not the archive published on Zenodo, so results would not be reproducible.\n"
            f"{HOW_TO_GET}\nPass --allow-unverified to run anyway; the report will carry a warning."
        )
    return path


def cmd_study(args: argparse.Namespace) -> int:
    from .study import run_study

    path = _checked_m5(args)
    cfg = _config(args)
    out_dir = Path(args.out)
    result = run_study(path, cfg, out_dir, families=tuple(args.families))
    for fam, block in result["families"].items():
        base = block["scenarios"][0]
        pick = next(s for s in block["scenarios"] if s["r"] == block["chosen_r"])
        print(
            f"  {fam:4s} least frequent retraining within tolerance: every {block['chosen_r']} weeks "
            f"({pick['fits']} instead of {base['fits']} estimations a year; "
            f"RMSSE {_signed(pick['rel']['rmsse']['point'] * 100, 2, '%')}, sMAPC {_signed(pick['rel']['smapc']['point'] * 100, 1, '%')})"
        )
    print(f"study      {out_dir / 'retraining.json'}")
    if (out_dir / "results.json").is_file():
        return cmd_report(argparse.Namespace(results=str(out_dir / "results.json"), report=args.report, open=args.open))
    print("Run `magazyn run` to build the technical report.")
    return 0


FRN_URL = "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K"


def find_frn(start: Path) -> Path | None:
    """Look for the FreshRetailNet training file (train.parquet) below `start`, then next to it."""
    import pyarrow.parquet as pq

    def is_frn(path: Path) -> bool:
        try:
            names = set(pq.ParquetFile(path).schema_arrow.names)
        except Exception:  # not a readable parquet file
            return False
        return {"hours_sale", "hours_stock_status", "store_id", "product_id", "dt"} <= names

    start = start.resolve()
    for root, pattern in ((start, "train.parquet"), (start, "*/train.parquet"), (start, "*/*/train.parquet"), (start.parent, "train.parquet"), (start.parent, "*/train.parquet")):
        for candidate in sorted(root.glob(pattern)):
            if is_frn(candidate):
                return candidate
    return None


def cmd_stockouts(args: argparse.Namespace) -> int:
    from .stockouts import run_stockouts

    path = Path(args.data).expanduser() if args.data else find_frn(Path.cwd())
    if path is None or not path.is_file():
        sys.exit(f"FreshRetailNet file not found. Download data/train.parquet (about 106 MB, CC BY 4.0) from\n{FRN_URL}\nand pass it with --data.")
    print(f"FreshRetailNet data: {path}")
    out_dir = Path(args.out)
    result = run_stockouts(path, out_dir)
    ev, up = result["validation"]["eval"], result["real"]["uplift"]
    print(
        f"  hidden in-stock hours: error of the daily total {_signed(ev['naive']['bias']['point'] * 100, 1, '%')} without recovery, "
        f"{_signed(ev['recovered']['bias']['point'] * 100, 1, '%')} with it"
    )
    print(f"  real stock-outs: recovered demand {_signed(up['point'] * 100, 1, '%')} above recorded sales")
    print(f"stock-outs {out_dir / 'stockouts.json'}")
    if (out_dir / "results.json").is_file():
        return cmd_report(argparse.Namespace(results=str(out_dir / "results.json"), report=args.report, open=args.open))
    print("Run `magazyn run` to build the technical report.")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    from .pipeline import run
    from .report import load_results, render

    path = _checked_m5(args)
    cfg = _config(args)

    out_dir = Path(args.out)
    run(path, cfg, out_dir)
    # the report and the summary read the file that was written, so they can never drift from it
    results = load_results(out_dir / "results.json")
    page = render(results, args.report)
    print(_summary(results))
    print(f"results    {out_dir / 'results.json'}")
    print(f"per SKU    {out_dir / 'sku_parameters.csv'}")
    print(f"report     {page}")
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from .report import render_file

    results = Path(args.results)
    if not results.is_file():
        sys.exit(f"{results} not found. Run `magazyn run` first.")
    page = render_file(results, args.report)
    print(f"report     {page}")
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def _plan_summary(results: dict) -> str:
    """The plan in five lines. Training is the final model on every year of the past, as in the app."""
    store = results["scopes"]["store"]["accuracy"]
    year, month = results["model"]["products"]["year"], results["model"]["products"]["month"]
    t, d = results["totals"], results["data"]

    def pct(value) -> str:
        return "-" if value is None else f"{value:.1%}"

    return "\n".join([
        f"Plan for {d['plan_start']} to {d['plan_end']}: {d['n_plan']} of {d['n_products']} products",
        f"  yearly units per product    R2 training {pct(year['train_all']['r2'])}, test {pct(year['test']['r2'])}"
        f"  (ordering as last year: {pct(year['comparable']['last_year_r2'])})",
        f"  monthly units per product   R2 training {pct(month['train_all']['r2'])}, test {pct(month['test']['r2'])}"
        f"  (the same months a year earlier: {pct(month['comparable']['last_year_r2'])})",
        f"  weekly store sales          R2 training {pct(store['train_all']['r2'])}, test {pct(store['test']['r2'])};"
        f" MAPE training {pct(store['train_all']['mape'])}, test {pct(store['test']['mape'])}",
        f"  order less: {t['less']['n']} products, {t['less']['saving']:,.0f} USD of stock avoided;"
        f" order more: {t['more']['n']} products, {t['more']['profit']:,.0f} USD of margin"
        f" (margin {results['meta']['config']['margin']:.0%})",
    ])


def cmd_plan(args: argparse.Namespace) -> int:
    from .planapp import render_app_file
    from .planrun import PlanConfig, run_plan
    from .workbench import record_path, write_record

    path = _resolve_m5(args.m5)
    print(f"M5 data: {path}")
    cfg = PlanConfig()
    changes = {k: v for k, v in (("store", args.store), ("n_folds", args.folds), ("margin", args.margin)) if v is not None}
    if changes:
        cfg = replace(cfg, **changes)
    if not 5 <= cfg.n_folds <= 8:
        sys.exit("--folds must be between 5 and 8")
    plan_json = run_plan(path, Path(args.out), cfg)
    page = render_app_file(plan_json, args.app)
    results = json.loads(plan_json.read_text(encoding="utf-8"))
    record = write_record(results, record_path(args.out, results["meta"]["calibration"]["id"]))  # not stamped yet: checks/verify_plan.py --record does that
    print(_plan_summary(results))
    print(f"results  {plan_json}")
    print(f"record   {record}")
    print(f"app      {page}")
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    from .planrun import PlanConfig, parse_settings, publishable, settings_code
    from .workbench import CANDIDATE, calibrate, candidate_record

    try:
        cfg = parse_settings(args.set, PlanConfig())
    except ValueError as error:
        sys.exit(f"--set: {error}")
    blocked = publishable(cfg)
    if args.for_client and blocked:  # said before the model is computed, not after
        sys.exit(f"--for-client: the client app cannot describe this {' and '.join(blocked)}; "
                 "run it without --for-client to measure it")
    path = _resolve_m5(args.m5)
    print(f"M5 data: {path}")
    print(f"settings {settings_code(cfg)}")
    plan_json = calibrate(path, cfg, Path(args.results))
    results = json.loads(plan_json.read_text(encoding="utf-8"))
    print(_plan_summary(results))
    print(f"candidate {plan_json}")
    print("client app: " + ("can take this calibration as its input (magazyn promote)" if not blocked
                            else f"cannot describe this {' and '.join(blocked)}; the calibration is measured, not published (magazyn keep)"))
    print(f"next     python checks/verify_plan.py {path} {Path(args.results) / CANDIDATE} --cache {Path(args.results) / 'cache'} "
          f"--record {candidate_record(args.results)}")
    return 0


def cmd_keep(args: argparse.Namespace) -> int:
    from .workbench import keep

    try:
        keep(Path(args.results))
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    from .workbench import comparison

    try:
        text = comparison(Path(args.results))
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


def cmd_promote(args: argparse.Namespace) -> int:
    from .workbench import promote

    try:
        promote(Path(args.results), args.app)
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))
    return 0


def cmd_workbench(args: argparse.Namespace) -> int:
    from .workbench import render_workbench

    try:
        page = render_workbench(Path(args.results), args.out)
    except (ValueError, FileNotFoundError) as error:
        sys.exit(str(error))
    print(f"workbench {page}")
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def cmd_app(args: argparse.Namespace) -> int:
    from .planapp import render_app_file

    plan_json = Path(args.results)
    if not plan_json.is_file():
        sys.exit(f"{plan_json} not found. Run `magazyn plan` first.")
    page = render_app_file(plan_json, args.app)
    print(f"app      {page}")
    if args.open:
        webbrowser.open(page.resolve().as_uri())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="magazyn", description="Order plan for the next 52 weeks on the M5 (Walmart) data.")
    parser.add_argument("--version", action="version", version=f"magazyn {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    plan_p = sub.add_parser("plan", help="compute the 52-week order plan and write the app")
    plan_p.add_argument("--m5", help="M5 zip archive or folder with the CSV files (default: search below the current folder)")
    plan_p.add_argument("--store", help="store id (default CA_1)")
    plan_p.add_argument("--folds", type=int, help="number of rolling-origin test folds, 5 to 8 (default 8)")
    plan_p.add_argument("--margin", type=float, help="default gross margin shown in the app (default 0.25)")
    plan_p.add_argument("--out", default="results", help="folder for plan.json and the CSV tables")
    plan_p.add_argument("--app", default="docs/index.html", help="where to write the app")
    plan_p.add_argument("--open", action="store_true", help="open the app in the browser when done")
    plan_p.set_defaults(func=cmd_plan)

    app_p = sub.add_parser("app", help="rebuild the app from results/plan.json")
    app_p.add_argument("--results", default="results/plan.json")
    app_p.add_argument("--app", default="docs/index.html")
    app_p.add_argument("--open", action="store_true")
    app_p.set_defaults(func=cmd_app)

    cal_p = sub.add_parser("calibrate", help="compute one calibration into results/_candidate, with its record")
    cal_p.add_argument("--set", default="", metavar="SETTINGS",
                       help='what to change, as the workbench writes it: "learner=...;groups=...;line=..." (a part left out keeps its default)')
    cal_p.add_argument("--m5", help="M5 zip archive or folder with the CSV files (default: search below the current folder)")
    cal_p.add_argument("--results", default="results", help="results folder: the candidate, the records and the cache live below it")
    cal_p.add_argument("--for-client", action="store_true", help="stop at once when the client app cannot take these settings as its input")
    cal_p.set_defaults(func=cmd_calibrate)

    cmp_p = sub.add_parser("compare", help="the candidate next to the calibration in use, in Markdown")
    cmp_p.add_argument("--results", default="results")
    cmp_p.add_argument("--out", help="also write the text to this file")
    cmp_p.set_defaults(func=cmd_compare)

    keep_p = sub.add_parser("keep", help="file the verified candidate's record among the measured calibrations")
    keep_p.add_argument("--results", default="results")
    keep_p.set_defaults(func=cmd_keep)

    pro_p = sub.add_parser("promote", help="make the verified candidate the input of the client app")
    pro_p.add_argument("--results", default="results")
    pro_p.add_argument("--app", default="docs/index.html")
    pro_p.set_defaults(func=cmd_promote)

    wb_p = sub.add_parser("workbench", help="rebuild the workbench of the model from the records")
    wb_p.add_argument("--results", default="results")
    wb_p.add_argument("--out", default="docs/pracownia.html")
    wb_p.add_argument("--open", action="store_true")
    wb_p.set_defaults(func=cmd_workbench)

    run_p = sub.add_parser("run", help="technical analysis: model comparison, safety stocks, service-level optimisation")
    run_p.add_argument("--m5", help="M5 zip archive or folder with the CSV files (default: search below the current folder)")
    scope = run_p.add_mutually_exclusive_group()
    scope.add_argument("--stores", nargs="+", metavar="STORE", help="store ids, e.g. CA_1 TX_2 (default: CA_1)")
    scope.add_argument("--all-stores", action="store_true", help="use all ten stores (slow)")
    run_p.add_argument("--lead-time", dest="lead_time_weeks", type=int, help="lead time in weeks (default 1)")
    run_p.add_argument("--review", dest="review_weeks", type=int, help="review period in weeks (default 1)")
    run_p.add_argument("--case-pack", dest="case_pack", type=int, help="order multiple in units (default 1)")
    run_p.add_argument("--benchmark-level", dest="benchmark_level", type=float, help="uniform service level to beat (default 0.95)")
    run_p.add_argument("--objective", choices=("units", "value"), help="headline availability measure (default units)")
    run_p.add_argument("--refit-local", dest="refit_local", type=int, help="re-estimate ETS every N weeks (default 8)")
    run_p.add_argument("--refit-global", dest="refit_global", type=int, help="re-train gradient boosting every N weeks (default 52)")
    run_p.add_argument("--jobs", dest="n_jobs", type=int, help="CPU cores for the local models (default: all)")
    run_p.add_argument("--out", default="results", help="folder for results.json and sku_parameters.csv")
    run_p.add_argument("--report", default="docs/analiza.html", help="where to write the technical report")
    run_p.add_argument("--allow-unverified", action="store_true", help="run on a file whose checksum differs from Zenodo's")
    run_p.add_argument("--open", action="store_true", help="open the report in the browser when done")
    run_p.set_defaults(func=cmd_run)

    study_p = sub.add_parser("study", help="retraining study: accuracy and stability by retraining interval (slow)")
    study_p.add_argument("--m5", help="M5 zip archive or folder with the CSV files (default: search below the current folder)")
    scope = study_p.add_mutually_exclusive_group()
    scope.add_argument("--stores", nargs="+", metavar="STORE")
    scope.add_argument("--all-stores", action="store_true")
    study_p.add_argument("--families", nargs="+", default=["GBM", "ETS"], choices=["GBM", "ETS"], help="models to study (default: both)")
    study_p.add_argument("--lead-time", dest="lead_time_weeks", type=int)
    study_p.add_argument("--review", dest="review_weeks", type=int)
    study_p.add_argument("--jobs", dest="n_jobs", type=int)
    study_p.add_argument("--out", default="results")
    study_p.add_argument("--report", default="docs/analiza.html")
    study_p.add_argument("--allow-unverified", action="store_true")
    study_p.add_argument("--open", action="store_true")
    study_p.set_defaults(func=cmd_study)

    so_p = sub.add_parser("stockouts", help="demand hidden behind stock-outs (FreshRetailNet-50K)")
    so_p.add_argument("--data", help="train.parquet of FreshRetailNet-50K (default: search below the current folder)")
    so_p.add_argument("--out", default="results")
    so_p.add_argument("--report", default="docs/analiza.html")
    so_p.add_argument("--open", action="store_true")
    so_p.set_defaults(func=cmd_stockouts)

    rep_p = sub.add_parser("report", help="rebuild the technical report from the result files")
    rep_p.add_argument("--results", default="results/results.json")
    rep_p.add_argument("--report", default="docs/analiza.html")
    rep_p.add_argument("--open", action="store_true")
    rep_p.set_defaults(func=cmd_report)

    chk_p = sub.add_parser("check", help="verify the M5 file against the Zenodo checksum")
    chk_p.add_argument("--m5")
    chk_p.set_defaults(func=cmd_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
