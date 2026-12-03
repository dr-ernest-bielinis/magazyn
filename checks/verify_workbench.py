"""Acceptance of the built workbench in a real browser, against the records it was built from.

    python checks/verify_workbench.py docs/pracownia.html <results folder>

Opens the page in Chrome (through Playwright): both languages, every view, phone and desktop
widths, light and dark. What it reads off the screen is compared with the records in
<results folder>/calibrations and with the calibration named in <results folder>/plan.json:

    the data        the page holds exactly the records of the folder, each one stamped by verify_plan
    production      one row is marked, and it is the calibration of plan.json; the tiles show its numbers
    the registry    every number of every row against its record; every header sorts the rows; an ablation
                    (algorithm, predictors, weekly profile) narrows it to what differs in that choice only
    a new run       the configuration the page writes for a choice, written again here; what the client app
                    can take; whether the choice has been measured; the address of the workflow on GitHub
    every record    opens with its configuration and its folds, in both languages, without a broken word
    macro           the series the page lists are the files of the package (checksums computed here); a
                    record that read them shows the values of its plan day and the month they come from
    files           the registry downloaded as CSV holds the rows on the screen, in their order, with the
                    numbers of the records at full precision; a record downloaded as JSON is the record

Uses no function of the `magazyn` package. Ends with WORKBENCH CHECKS PASSED or the list of failures.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWS = ("now", "approaches", "new", "how")
POLISH = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
BAD = ("undefined", "NaN", "null", "Infinity", "[object")
GROUPS = ("level", "assortment", "season", "climate", "events", "calendar", "macro")
BASE = GROUPS[:-1]  # the groups that need nothing but the sales files; a calibration starts from them
MACRO = Path(__file__).resolve().parent.parent / "src" / "magazyn" / "assets" / "macro"
MEMBERS = ("model", "copy", "season")
LEARNERS = ("boosting_poisson", "boosting_squared", "glm_poisson")
COLUMNS = {  # the sortable columns of the table: where the number lives in a record
    "year_chosen": lambda r: r["accuracy"]["year"]["choice"]["chosen"], "year_later": lambda r: r["accuracy"]["year"]["choice"]["confirmed"],
    "week_chosen": lambda r: r["accuracy"]["week"]["choice"]["chosen"], "week_later": lambda r: r["accuracy"]["week"]["choice"]["confirmed"],
    "month_test": lambda r: r["accuracy"]["month"]["test_r2"], "year_train": lambda r: r["accuracy"]["year"]["train_r2"],
    "plan": lambda r: r["plan"]["units"],
}


class Checks:
    def __init__(self) -> None:
        self.n, self.failed = 0, []

    def ok(self, name: str, condition: bool, detail: str = "") -> None:
        self.n += 1
        print(f"  {'ok  ' if condition else 'FAIL'} {name}" + (f": {detail}" if detail and not condition else ""))
        if not condition:
            self.failed.append(name)


def launch(p):
    for kwargs in ({"channel": "chrome"}, {"executable_path": "/usr/bin/google-chrome", "args": ["--no-sandbox"]}, {}):
        try:
            return p.chromium.launch(**kwargs)
        except Exception:  # noqa: BLE001 - try the next way of finding a browser
            continue
    sys.exit("no Chrome or Chromium found")


def number(text: str) -> float:
    """The first number of a text as the page writes it: Polish or English separators, a real minus sign."""
    cleaned = text.replace("−", "-").replace(" ", "").replace(" ", "").replace(" ", "")
    match = re.search(r"-?\d[\d.,]*", cleaned).group(0).rstrip(".,")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", match):
        match = match.replace(",", "")
    return float(match.replace(",", "."))


def shown_percent(text: str, value: float) -> bool:
    return abs(number(text) - value * 100) <= 0.05 + 1e-9


def percents(text: str) -> list[float]:
    """Every percentage written in a text."""
    return [number(found) for found in re.findall(r"[-−]?\d[\d.,\u00a0\u202f]*%", text)]


def code_of(learner: str, groups: list[str], line: list[str]) -> str:
    return f"learner={learner};groups={','.join(g for g in GROUPS if g in groups)};line={','.join(m for m in MEMBERS if m in line)}"


def blocked_of(learner: str, groups: list[str], line: list[str]) -> list[str]:
    """What keeps a configuration out of the client app: it documents one algorithm, one line and the groups of GROUPS."""
    return [name for name, differs in (("learner", learner != LEARNERS[0]), ("line", [m for m in MEMBERS if m in line] != list(MEMBERS)),
                                       ("variables", any(g not in GROUPS for g in groups))) if differs]


def main(page_path: Path, results_dir: Path) -> bool:
    c = Checks()
    html = page_path.read_text(encoding="utf-8")
    records = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted((results_dir / "calibrations").glob("*.json"))}
    plan = json.loads((results_dir / "plan.json").read_text(encoding="utf-8"))
    selected = plan["meta"]["calibration"]["id"]
    now = records.get(selected)

    print("The file")
    c.ok("the page is one file: nothing is loaded from the network",
         not re.search(r"""<(?:script|link|img|iframe)[^>]+(?:src|href)=["']https?://""", html) and "url(http" not in html and "@import" not in html)
    c.ok("no template marker is left", not any(marker in html for marker in ("__DATA__", "/*__STYLE__*/", "/*__APP__*/", "/*__FONTS__*/")))
    embedded = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1).replace("<\\/", "</"))
    c.ok("the page holds exactly the records of the folder", {r["id"]: r for r in embedded["records"]} == records, f"{len(embedded['records'])} against {len(records)}")
    c.ok("every record carries the stamp of the second implementation, with no difference",
         all(r["checks"].get("verify_plan", {}).get("differences") == 0 and r["checks"]["verify_plan"]["comparisons"] > 200 for r in records.values()))
    c.ok("every record's name fits its settings", all(r["code"] == code_of(r["learner"], r["groups"], r["line"]) for r in records.values()))
    c.ok("every record says what keeps it out of the client app", all(r["blocked"] == blocked_of(r["learner"], r["groups"], r["line"]) for r in records.values()))
    c.ok("the calibration of plan.json has a record, written for that run", now is not None and now["generated"] == plan["meta"]["generated"] and embedded["selected"] == selected)
    c.ok("the calibration in use can feed the client app", now is not None and now["blocked"] == [])
    if now is None:
        print(f"\n{c.n} checks, {len(c.failed)} failures")
        return False
    half = now["tests"]["choice_folds"]
    c.ok("all records were measured on the same tests", all([f["origin"] for f in r["tests"]["folds"]] == [f["origin"] for f in now["tests"]["folds"]]
                                                               and r["tests"]["choice_folds"] == half for r in records.values()))
    c.ok("all records were measured on the same data", all(r["data"]["files"] == now["data"]["files"] for r in records.values()))
    run_url = f"https://github.com/{embedded['repository']}/actions/workflows/{embedded['workflow']}"

    print("Macro-economic series")
    manifest = json.loads((MACRO / "sources.json").read_text(encoding="utf-8"))
    series = embedded["macro"]["series"]
    c.ok("the page lists the series of the package", {k: v for k, v in embedded["macro"].items() if k != "names"} == manifest and len(series) == 3)
    c.ok("every series file has the checksum the page shows",
         all(hashlib.sha256((MACRO / f"{s['id']}.csv").read_bytes()).hexdigest() == s["sha256"] for s in series))
    with_macro = {rid: r for rid, r in records.items() if "macro" in r["groups"]}
    c.ok("a record holds the macro-economic series exactly when it read them", all((r["model"].get("macro") is not None) == (rid in with_macro) for rid, r in records.items()))
    c.ok("every record that read them read the files the page lists", all(
        [s["sha256"] for s in r["model"]["macro"]["series"]] == [s["sha256"] for s in series] and r["model"]["macro"]["names"] == embedded["macro"]["names"]
        and r["model"]["macro"]["plan"]["day"] == r["data"]["plan_start"] for r in with_macro.values()))
    c.ok("no value of a later month: the month read on a plan day lies two months before it", all(
        (int(at["day"][:4]) * 12 + int(at["day"][5:7])) - (int(at["latest_month"][:4]) * 12 + int(at["latest_month"][5:7])) == r["model"]["macro"]["lag_months"] == 2
        for r in with_macro.values() for at in [r["model"]["macro"]["plan"], *r["model"]["macro"]["tests"]]))

    with sync_playwright() as p:
        browser = launch(p)
        for width, theme in ((1280, "light"), (390, "dark")):
            for lang in ("pl", "en"):
                print(f"{width} px, {theme}, {lang}")
                ctx = browser.new_context(viewport={"width": width, "height": 900})
                page = ctx.new_page()
                errors: list[str] = []
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(f"{page_path.resolve().as_uri()}?lang={lang}&theme={theme}")
                tag = f"{width}px {lang}"

                def clean(name: str, text: str) -> None:
                    polish = sorted(set(text) & POLISH) if lang == "en" else []
                    c.ok(f"{tag} {name}: no broken word, one language", not [w for w in BAD if w in text] and not polish, f"{[w for w in BAD if w in text]} {polish}")

                for view in VIEWS:
                    page.evaluate(f"PRACOWNIA.go('{view}')")
                    page.wait_for_function(f"document.querySelector('#nav a[aria-current]').dataset.view === '{view}'")
                    text = page.inner_text("#app")
                    clean(f"view {view}", text)
                    c.ok(f"{tag} view {view}: has content and fits the width", len(text) > 600 and page.evaluate(
                        "document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"))

                # ---- selected now: the tiles
                page.evaluate("PRACOWNIA.go('now')")
                tiles = page.locator("#tiles .kpi .val").all_inner_texts()
                acc = now["accuracy"]
                c.ok(f"{tag} tiles: R2 of the year, the month and the store's weeks on the tests", len(tiles) == 4 and all(
                    shown_percent(t, v) for t, v in zip(tiles, (acc["year"]["test_r2"], acc["month"]["test_r2"], acc["week"]["test_r2"]))), str(tiles))
                c.ok(f"{tag} tiles: the plan in units", len(tiles) == 4 and number(tiles[3]) == round(now["plan"]["units"]), str(tiles))
                more = page.locator("#tiles .kpi .more").all_inner_texts()
                c.ok(f"{tag} tiles: training next to every test", len(more) == 4 and all(
                    shown_percent(t, v) for t, v in zip(more, (acc["year"]["train_r2"], acc["month"]["train_r2"], acc["week"]["train_r2"]))), str(more))
                c.ok(f"{tag} settings of the calibration in use are written out", page.locator("#nowCode").text_content() == now["code"])
                tests = page.locator("#tests tbody tr").all_inner_texts()
                c.ok(f"{tag} every test of the calibration in use", len(tests) == len(now["tests"]["folds"]) and all(
                    shown_percent(row.split("\t")[2], fold["year_r2"]) and shown_percent(row.split("\t")[3], fold["week_r2"])
                    for row, fold in zip(tests, now["tests"]["folds"])), str(tests[:2]))
                c.ok(f"{tag} tests of the choice are marked apart from the later ones",
                     page.locator("#tests tbody .mark:not(.later)").count() == half and page.locator("#tests tbody .mark.later").count() == len(now["tests"]["folds"]) - half)
                stamp = now["checks"]["verify_plan"]
                c.ok(f"{tag} the check is reported as it came out", str(stamp["comparisons"]) in page.inner_text("#provenance").replace(" ", ""))

                # ---- the table of approaches
                page.evaluate("PRACOWNIA.go('approaches')")
                rows = page.locator("#board tbody tr")
                ids = [rows.nth(k).get_attribute("data-id") for k in range(rows.count())]
                c.ok(f"{tag} table: one row per record", sorted(ids) == sorted(records))
                marked = page.locator("#board tbody tr.now")
                c.ok(f"{tag} table: one row is marked as selected, the calibration of plan.json",
                     marked.count() == 1 and marked.first.get_attribute("data-id") == selected and page.locator("#board .chip.now").count() == 1)
                good = True
                for k, rid in enumerate(ids):
                    cells = rows.nth(k).locator("td").all_inner_texts()
                    r = records[rid]
                    for cell, (key, get) in zip(cells[1:], COLUMNS.items()):
                        value = get(r)
                        good &= number(cell) == round(value) if key == "plan" else shown_percent(cell, value)
                c.ok(f"{tag} table: every number of every row is the record's", good)
                for key, get in COLUMNS.items():
                    seen = {}
                    for _ in range(2):  # a first click on a header sorts downwards, a second one turns the order round
                        page.locator(f"#board button[data-sort='{key}']").click()
                        way = page.get_attribute(f"#board button[data-sort='{key}']", "aria-sort")
                        seen[way] = [get(records[rows.nth(k).get_attribute("data-id")]) for k in range(rows.count())]
                    c.ok(f"{tag} table: sorted by {key}, both ways", set(seen) == {"descending", "ascending"}
                         and seen["descending"] == sorted(seen["descending"], reverse=True) and seen["ascending"] == sorted(seen["ascending"]), str(seen))
                best = max(COLUMNS["year_chosen"](r) for r in records.values())
                leader = page.inner_text("#leader")
                c.ok(f"{tag} table: the sentence above gives the highest R2 of the product-year on the tests of the choice",
                     len(records) == 1 or any(abs(shown - best * 100) <= 0.05 + 1e-9 for shown in percents(leader)), leader)
                shown = lambda v: math.floor(v * 1000 + 0.5) / 1000  # noqa: E731 - as the page shows it: a tenth of a percentage point
                lead = shown(best) - shown(COLUMNS["year_chosen"](now))
                spread = shown(now["accuracy"]["year"]["test_r2_range"][1]) - shown(now["accuracy"]["year"]["test_r2_range"][0])
                smaller, larger = {"pl": ("mniejsza niż rozrzut", "większa niż rozrzut"), "en": ("smaller than the spread", "larger than the spread")}[lang]
                lead = 0.0 if lead < 0.0005 else lead  # the same to a tenth of a percentage point: no lead to speak of
                c.ok(f"{tag} table: whether the lead exceeds the spread between the tests is said as the numbers have it",
                     (smaller in leader, larger in leader) == ((lead > 0 and lead < spread), (lead > 0 and lead >= spread)), leader)
                equal = {"pl": "równe najwyższemu", "en": "equals the highest"}[lang]
                c.ok(f"{tag} table: a lead that does not show at the precision of the table is called none",
                     (equal in leader) == (len(records) > 1 and lead == 0 and max(records.values(), key=COLUMNS["year_chosen"])["id"] != selected), leader)
                points = [number(found) for found in re.findall(r"[\d.,]+(?=\u00a0(?:pkt proc\.|pp))", leader)]
                c.ok(f"{tag} table: the lead and the spread are the differences of the percentages shown",
                     lead <= 0 or [round(v, 1) for v in points] == [round(lead * 100, 1), round(spread * 100, 1)], f"{points} {leader}")

                kept = {"all": lambda r: True,
                        "learner": lambda r: r["groups"] == now["groups"] and r["line"] == now["line"],
                        "groups": lambda r: r["learner"] == now["learner"] and r["line"] == now["line"],
                        "line": lambda r: r["learner"] == now["learner"] and r["groups"] == now["groups"]}
                good = True
                for question, keep in kept.items():
                    page.locator(f"#questions button[data-question='{question}']").click()
                    listed = sorted(rows.nth(k).get_attribute("data-id") for k in range(rows.count()))
                    expected = sorted(rid for rid, r in records.items() if keep(r))
                    good &= listed == expected and selected in listed and number(page.inner_text("#shownCount")) == len(expected)
                    good &= number(page.inner_text(f"#questions button[data-question='{question}']")) == len(expected)
                c.ok(f"{tag} table: a question narrows it to the approaches that differ from the selected one in one choice", good)
                page.locator("#questions button[data-question='all']").click()
                with page.expect_download() as got:
                    page.click("#exportCsv")
                table = list(csv.reader(io.StringIO(Path(got.value.path()).read_text(encoding="utf-8"))))
                on_screen = [rows.nth(k).get_attribute("data-id") for k in range(rows.count())]
                exported = {row[0]: dict(zip(table[0], row)) for row in table[1:]}
                c.ok(f"{tag} CSV: one row per calibration on the screen, in the same order", [row[0] for row in table[1:]] == on_screen
                     and got.value.suggested_filename == f"magazyn-{now['data']['store']}-calibrations.csv" and len(table[0]) == len(set(table[0])) >= 20)
                c.ok(f"{tag} CSV: the numbers of the records at full precision, the settings and the marks", all(
                    float(e["r2_product_year_validation"]) == COLUMNS["year_chosen"](r) and float(e["r2_product_year_holdout"]) == COLUMNS["year_later"](r)
                    and float(e["r2_store_week_validation"]) == COLUMNS["week_chosen"](r) and float(e["r2_store_week_holdout"]) == COLUMNS["week_later"](r)
                    and float(e["r2_product_month_all_folds"]) == COLUMNS["month_test"](r) and float(e["r2_product_year_in_sample"]) == COLUMNS["year_train"](r)
                    and float(e["r2_product_year_all_folds"]) == r["accuracy"]["year"]["test_r2"] and float(e["wape_product_year_all_folds"]) == r["accuracy"]["year"]["test_wape"]
                    and float(e["plan_units"]) == r["plan"]["units"] and int(e["predictors"]) == r["model"]["features"] and e["settings"] == r["code"]
                    and e["learner"] == r["learner"] and e["groups"].split("+") == r["groups"] and e["line"].split("+") == r["line"]
                    and e["production"] == str(int(rid == selected)) and e["deployable"] == str(int(not r["blocked"]))
                    and int(e["verified_values"]) == r["checks"]["verify_plan"]["comparisons"] and e["mismatches"] == "0"
                    for rid, r in records.items() for e in [exported[rid]]))

                # ---- every record opens
                for rid, r in records.items():
                    page.evaluate(f"PRACOWNIA.openRecord(PRACOWNIA.RECORDS.find(r => r.id === '{rid}'))")
                    page.wait_for_selector("#drawer.on")
                    text = page.inner_text("#drawer")
                    clean(f"record {rid}", text)
                    c.ok(f"{tag} record {rid}: settings, tests and the check", page.locator("#recordCode").text_content() == r["code"]
                         and page.locator("#drBody table").count() >= 3 and str(r["checks"]["verify_plan"]["comparisons"]) in text.replace(" ", ""))
                    if rid == selected or rid in with_macro:  # a browser stops a page that starts many downloads in a row
                        with page.expect_download() as got:
                            page.click("#recordJson")
                        c.ok(f"{tag} record {rid}: downloaded as JSON, it is the record", got.value.suggested_filename == f"{rid}.json"
                             and json.loads(Path(got.value.path()).read_text(encoding="utf-8")) == r)
                    if rid in with_macro:
                        m = r["model"]["macro"]
                        month = f"{m['plan']['latest_month'][5:]}.{m['plan']['latest_month'][:4]}"
                        c.ok(f"{tag} record {rid}: the macro-economic predictors of its plan day, with the month they come from",
                             all(name in text for name in m["names"]) and month in text and page.locator("#drBody table").count() >= 4, month)
                    page.keyboard.press("Escape")
                    page.wait_for_selector("#drawer:not(.on)", state="attached")

                # ---- a new run
                page.evaluate("PRACOWNIA.go('new')")
                c.ok(f"{tag} new run: starts from the calibration in use", page.locator("#code").text_content() == now["code"])
                c.ok(f"{tag} new run: the run is started on GitHub, in the workflow of this repository", page.get_attribute("#github", "href") == run_url)
                good_code = good_block = good_known = True
                c.ok(f"{tag} new run: every group of predictors can be chosen, macro among them",
                     page.locator("#groupsPick input").count() == len(GROUPS) == len(embedded["options"]["groups"]) and list(embedded["options"]["groups"]) == list(GROUPS))
                picks = [(learner, list(BASE), list(MEMBERS)) for learner in LEARNERS]
                picks += [(LEARNERS[0], [g for g in BASE if g not in drop], list(MEMBERS)) for drop in (("climate",), ("climate", "events"), ("level", "assortment", "season", "climate", "events"))]
                picks += [(LEARNERS[0], list(BASE), line) for line in (["model"], ["copy", "season"], ["model", "copy"])]
                picks += [(LEARNERS[2], ["level", "season"], ["model", "season"])]
                picks += [(LEARNERS[0], list(GROUPS), list(MEMBERS)), (LEARNERS[0], ["level", "assortment", "season", "calendar", "macro"], list(MEMBERS)),
                          (LEARNERS[2], list(GROUPS), list(MEMBERS)), (LEARNERS[1], ["macro"], ["model"])]
                for learner, groups, line in picks:
                    page.locator(f"#learner-{learner}").check()
                    for g in GROUPS:  # a group is added before one is taken away: the last one cannot be unchecked
                        if g in groups:
                            page.locator(f"#group-{g}").check()
                    for g in GROUPS:
                        if g not in groups:
                            page.locator(f"#group-{g}").uncheck()
                    for m in MEMBERS:
                        if m in line:
                            page.locator(f"#member-{m}").check()
                    for m in MEMBERS:
                        if m not in line:
                            page.locator(f"#member-{m}").uncheck()
                    code = code_of(learner, groups, line)
                    good_code &= page.locator("#code").text_content() == code
                    good_block &= page.locator("#mode-publish").is_disabled() == bool(blocked_of(learner, groups, line))
                    known = any(r["code"] == code for r in records.values())
                    good_known &= page.locator("#known").count() == int(known) and page.locator("#unknown").count() == int(not known)
                c.ok(f"{tag} new run: the settings written for {len(picks)} choices", good_code)
                c.ok(f"{tag} new run: only what the client app can describe may be proposed as its input", good_block)
                c.ok(f"{tag} new run: says whether the choice has been measured", good_known)
                page.locator("#learner-" + now["learner"]).check()
                for g in GROUPS:  # back to the configuration in use: its groups are added first, the others taken away after
                    if g in now["groups"]:
                        page.locator(f"#group-{g}").check()
                for g in GROUPS:
                    if g not in now["groups"]:
                        page.locator(f"#group-{g}").uncheck()
                for m in MEMBERS:
                    page.locator(f"#member-{m}").check()
                page.locator("#mode-publish").check()
                c.ok(f"{tag} new run: a proposal for the client app writes publish=true for the terminal",
                     page.locator("#command").text_content().endswith(f'-f settings="{now["code"]}" -f publish=true'))
                page.locator(f"#group-{GROUPS[-1]}").check()
                for g in GROUPS[:-1]:
                    page.locator(f"#group-{g}").uncheck()
                page.locator(f"#group-{GROUPS[-1]}").click()
                c.ok(f"{tag} new run: the last group of variables stays selected", page.locator(f"#group-{GROUPS[-1]}").is_checked()
                     and page.locator("#code").text_content() == code_of(now["learner"], [GROUPS[-1]], list(MEMBERS)))
                clean("new run", page.inner_text("#view"))

                # ---- methodology: the macro-economic series and the predictors made of them
                page.evaluate("PRACOWNIA.go('how')")
                listed = page.locator("#macro table").first.locator("tbody tr").all_inner_texts()
                c.ok(f"{tag} methodology: every macro-economic series with its publisher, range and checksum", len(listed) == len(series) and all(
                    s["id"] in row and s["source"] in row and s["sha256"][:12] in row and s["first"][:7] in row and s["last"][:7] in row for s, row in zip(series, listed)), str(listed[:1]))
                defined = page.locator("#macro table").nth(1).locator("tbody tr").all_inner_texts()
                c.ok(f"{tag} methodology: every macro-economic predictor is defined", len(defined) == len(embedded["macro"]["names"]) and all(
                    name in row for name, row in zip(embedded["macro"]["names"], defined)), str(defined[:1]))
                cited = page.locator("#macroRefs li").all_inner_texts()
                c.ok(f"{tag} methodology: every series is cited with its publisher, its address and the day it was read", len(cited) == len(series) and all(
                    s["source"] in text and f"[{s['id']}]" in text and s["page"] in text and "FRED" in text and embedded["macro"]["retrieved"][:4] in text for s, text in zip(series, cited)), str(cited[:1]))
                c.ok(f"{tag}: no errors in the console", errors == [], str(errors[:3]))
                ctx.close()
        browser.close()

    print(f"\n{c.n} checks, {len(c.failed)} failures")
    if c.failed:
        print("FAILURES:")
        for name in c.failed:
            print("  " + name)
        return False
    print("WORKBENCH CHECKS PASSED")
    return True


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(0 if main(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
