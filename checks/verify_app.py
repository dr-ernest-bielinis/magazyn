"""Acceptance of the built app in a real browser, against the results file it was built from.

    python checks/verify_app.py docs/index.html results/plan.json

Opens the page in Chrome (through Playwright) the way a client would: both
languages, every view, every "i" and "?", the lists, the downloads, phone and
desktop widths, light and dark. Every number read off the screen is compared
with results/plan.json or recomputed here from its per-product arrays. Ends
with APP CHECKS PASSED or the list of failures.
"""

from __future__ import annotations

import json
import math
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from playwright.sync_api import sync_playwright

VIEWS = ("plan", "actions", "future", "segments", "products", "method")
POLISH = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
BAD = ("undefined", "NaN", "null", "Infinity", "[object", "false")
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
XL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
MARKS = {"pl": {"less": "▼ zamów mniej", "more": "▲ zamów więcej", "same": "= bez zmian", "new": "● nowy"},
         "en": {"less": "▼ order less", "more": "▲ order more", "same": "= no change", "new": "● new"}}


def workbook(path) -> tuple[list[str], dict]:
    """An Excel workbook read with the standard library: for every sheet {cell: (value, formula, colour of the font)}."""
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:
            raise ValueError("damaged workbook")
        parts = {name: ElementTree.fromstring(z.read(name)) for name in z.namelist()}
    names = [sheet.get("name") for sheet in parts["xl/workbook.xml"].iter(XL + "sheet")]
    styles = parts["xl/styles.xml"]
    colours = [font.find(XL + "color").get("rgb") for font in styles.find(XL + "fonts")]
    fonts = [colours[int(xf.get("fontId"))] for xf in styles.find(XL + "cellXfs")]
    sheets = {}
    for k, name in enumerate(names):
        cells = {}
        for cell in parts[f"xl/worksheets/sheet{k + 1}.xml"].iter(XL + "c"):
            text, value, formula = cell.find(f"{XL}is/{XL}t"), cell.find(XL + "v"), cell.find(XL + "f")
            got = text.text if text is not None else None if value is None else float(value.text)
            cells[cell.get("r")] = (got, None if formula is None else formula.text, fonts[int(cell.get("s"))])
        sheets[name] = cells
    return names, sheets


def launch(p):
    for kwargs in ({"channel": "chrome"}, {"executable_path": "/usr/bin/google-chrome", "args": ["--no-sandbox"]}, {}):
        try:
            return p.chromium.launch(**kwargs)
        except Exception:  # noqa: BLE001 - try the next way of finding a browser
            continue
    sys.exit("no Chrome or Chromium found")


def number(text: str) -> float:
    cleaned = text.replace("−", "-").replace(" ", "").replace(" ", "").replace(" ", "").replace("$", "")
    match = re.search(r"-?\d[\d.,]*", cleaned).group(0).rstrip(".,")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", match):
        match = match.replace(",", "")
    return float(match.replace(",", "."))


def whole(value: float) -> float:
    return float(math.floor(value + 0.5))  # JavaScript's Math.round


class Checks:
    def __init__(self) -> None:
        self.n, self.failed = 0, []

    def ok(self, name: str, condition: bool, detail: str = "") -> None:
        self.n += 1
        if not condition:
            self.failed.append(f"{name} {detail}".strip())
            print(f"  FAIL {name} {detail}")

    def eq(self, name: str, got, want, tol: float = 0.0) -> None:
        if tol == 0:
            good = got == want
        elif isinstance(got, list):  # several numbers read off the screen at once
            good = len(got) == len(want) and all(math.isclose(float(g), float(w), rel_tol=tol, abs_tol=tol) for g, w in zip(got, want))
        else:
            good = math.isclose(float(got), float(want), rel_tol=tol, abs_tol=tol)
        self.ok(name, good, f"(screen: {got}, results: {want})")


def main(page_path: Path, results_path: Path) -> bool:
    R = json.loads(results_path.read_text(encoding="utf-8"))
    P, tot, d = R["products"], R["totals"], R["data"]
    arr = {k: np.array(P[k], dtype=float) for k in ("plan", "last_year", "gained", "avoided", "price", "forecast", "low", "high")}
    status, dept, abc, pattern = (np.array(P[k]) for k in ("status", "dept", "abc", "pattern"))
    direction = np.where(status == 0, np.sign(arr["plan"] - arr["last_year"]), 9)
    c = Checks()

    def shown_date(iso: str, lang: str) -> str:
        y, m, day = iso.split("-")
        return f"{day}.{m}.{y}" if lang == "pl" else f"{int(day)} {MONTHS[int(m) - 1]} {y}"

    with sync_playwright() as p:
        browser = launch(p)

        def open_page(lang="pl", view="plan", width=1440, height=900, theme="light"):
            ctx = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
            page = ctx.new_page()
            errors: list[str] = []
            page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.goto(f"{page_path.resolve().as_uri()}?lang={lang}&theme={theme}#/{view}")
            page.wait_for_selector("#view > *")
            page.wait_for_timeout(150)
            return ctx, page, errors

        def go(page, view):
            page.evaluate(f"MAGAZYN.go('{view}')")
            page.wait_for_function(f"MAGAZYN.state.view === '{view}' && document.querySelector('#view > *')")
            page.wait_for_timeout(150)

        def prose(page, selector):
            return page.evaluate("""sel => { const n = document.querySelector(sel).cloneNode(true);
                n.querySelectorAll('ol.refs').forEach(e => e.remove()); return n.textContent; }""", selector)

        def close(page):
            page.keyboard.press("Escape")
            page.wait_for_selector("#drawer:not(.on)", state="attached")

        def csv(download, sep):
            text = open(download.path(), encoding="utf-8-sig", newline="").read()
            return [line.split(sep) for line in text.strip().split("\r\n")]

        for lang, sep in (("pl", ";"), ("en", ",")):
            print(f"Language {lang}: header, tiles, margin")
            ctx, page, errors = open_page(lang)
            c.eq(f"{lang}: page language", page.evaluate("document.documentElement.lang"), lang)
            for view in VIEWS:
                go(page, view)
                data, plan = (page.inner_text(s).replace(" ", " ") for s in ("#periodData", "#periodPlan"))
                c.ok(f"{lang} {view}: header gives the data period", shown_date(d["first_week"], lang) in data and shown_date(d["last_week_end"], lang) in data, data)
                c.ok(f"{lang} {view}: header gives the future period", shown_date(d["plan_start"], lang) in plan and shown_date(d["plan_end"], lang) in plan, plan)
                head = page.inner_text("#view .eyebrow")
                c.ok(f"{lang} {view}: names the Walmart store", "Walmart" in head and R["meta"]["store"] in head, head)
                text = page.inner_text("#app")
                c.ok(f"{lang} {view}: no broken text", not [w for w in BAD if w in text])
                if lang == "en":
                    c.ok(f"en {view}: fully translated", not (POLISH & set(prose(page, "#app"))), str(sorted(POLISH & set(prose(page, "#app")))))
            go(page, "plan")
            c.eq(f"{lang}: unsold stock avoided on the tile", number(page.inner_text("#lessValue")), whole(tot["less"]["saving"]))
            c.eq(f"{lang}: additional margin on the tile", number(page.inner_text("#moreValue")), whole(tot["more"]["profit"]))
            c.eq(f"{lang}: plan units on the tile", number(page.inner_text("#planValue")), tot["plan_units"])
            year, acc = R["model"]["products"]["year"], R["scopes"]["store"]["accuracy"]
            c.eq(f"{lang}: R2 training (the final model on the whole past)", number(page.inner_text("#r2Train")), whole(year["train_all"]["r2"] * 100))
            c.eq(f"{lang}: R2 test", number(page.inner_text("#r2Test")), whole(year["test"]["r2"] * 100))
            c.ok(f"{lang}: R2 test on the tile is at least 80%", number(page.inner_text("#r2Test")) >= 80)
            c.eq(f"{lang}: weekly error training", number(page.inner_text("#mapeTrain")), round(acc["train_all"]["mape"] * 100, 1), tol=0.051)
            c.eq(f"{lang}: weekly error test", number(page.inner_text("#mapeTest")), round(acc["test"]["mape"] * 100, 1), tol=0.051)
            lead = page.inner_text("#lead").replace(" ", "").replace(" ", "").replace(",", "")
            for key in ("less", "more", "same"):
                c.ok(f"{lang}: the lead sentence gives the count for '{key}'", str(tot[key]["n"]) in lead, lead[:120])
            for m in (0.15, 0.25, 0.40):  # the margin set by the user: money recomputed here from the published arrays
                page.evaluate(f"() => {{ const s = document.getElementById('margin'); s.value = {round(m * 100)}; s.dispatchEvent(new Event('input', {{ bubbles: true }})); }}")
                saving = float((arr["avoided"] * arr["price"] * (1 - m))[direction < 0].sum())
                profit = float((arr["gained"] * arr["price"] * m)[direction == 1].sum())
                c.eq(f"{lang}: stock tile at margin {m:.0%}", number(page.inner_text("#lessValue")), whole(saving))
                c.eq(f"{lang}: margin tile at margin {m:.0%}", number(page.inner_text("#moreValue")), whole(profit))
            page.evaluate("() => { const s = document.getElementById('margin'); s.value = 25; s.dispatchEvent(new Event('input', { bubbles: true })); }")

            print(f"Language {lang}: lists and downloads")
            groups = {"less": direction < 0, "more": direction == 1, "same": direction == 0, "fresh": status == 1, "out": status == 2, "all": status != 2}
            for kind, mask in groups.items():
                page.evaluate(f"MAGAZYN.openList('{kind}')")
                page.wait_for_selector("#drawer.on")
                c.eq(f"{lang}: list '{kind}' counts its products", number(page.inner_text("#drTitle").split(":")[1]), float(mask.sum()))
                c.eq(f"{lang}: list '{kind}' shows rows", page.locator("#drBody tbody tr").count(), int(min(mask.sum(), 50)))
                if mask.sum():
                    with page.expect_download() as info:
                        page.locator("#drBody .tools-row button", has_text="CSV").click()
                    rows = csv(info.value, sep)
                    c.ok(f"{lang}: file '{kind}' holds exactly these products", {r[0] for r in rows[1:]} == {P["id"][i] for i in np.flatnonzero(mask)})
                    c.eq(f"{lang}: file '{kind}' plan units", sum(float(r[8].replace(",", ".")) for r in rows[1:]), float(arr["plan"][mask].sum()))
                close(page)
            page.click("#downloads")
            page.wait_for_selector("#drawer.on")
            with page.expect_download() as info:
                page.locator("#drBody ul.rows button").nth(1).click()
            weekly = csv(info.value, sep)
            c.eq(f"{lang}: weekly file rows", len(weekly) - 1, d["n_plan"])
            c.eq(f"{lang}: weekly file first week", weekly[0][2], d["plan_start"])
            week_sum = sum(float(v.replace(",", ".")) for r in weekly[1:] for v in r[2:])
            c.eq(f"{lang}: weekly file adds up to the yearly forecasts", week_sum, float(arr["forecast"][status != 2].sum()), tol=2e-4)
            with page.expect_download() as info:
                page.locator("#drBody ul.rows button").nth(4).click()
            cal_rows = csv(info.value, sep)
            c.eq(f"{lang}: calendar file plan units", sum(float(r[2].replace(",", ".")) for r in cal_rows[1:]), float(np.sum(R["scopes"]["store"]["plan"])), tol=1e-6)
            with page.expect_download() as info:
                page.locator("#drBody .pick button").click()
            names, sheets = workbook(info.value.path())
            listed = [i for i in range(len(P["id"])) if P["status"][i] != 2]
            keep = 10000 - round(R["meta"]["config"]["margin"] * 10000)  # purchase cost in millionths of a dollar: units x cents x this
            c.eq(f"{lang}: purchase list: a summary and a sheet for every month", len(names), len(d["months"]) + 1)
            c.eq(f"{lang}: purchase list: names of the sheets", names[1:], page.evaluate("MAGAZYN.MONTHS.map((_, m) => MAGAZYN.monthName(m))"))
            wrong, grey, annual = 0, 0, {"plan": 0, "last": 0, "cost": 0}
            for m, name in enumerate(names[1:]):
                cells, month = sheets[name], {"plan": 0, "last": 0, "cost": 0}
                for row, i in enumerate(listed, start=6):
                    plan, last = P["plan_months"][i][m], P["last_months"][i][m]
                    mark = "new" if P["status"][i] == 1 else ("less", "same", "more")[int(np.sign(P["plan"][i] - P["last_year"][i])) + 1]
                    cost = plan * round(P["price"][i] * 100) * keep
                    want = [P["id"][i], MARKS[lang][mark], plan, last, plan - last, P["price"][i], cost / 1e6]
                    got = [cells[f"{col}{row}"][0] for col in "BCDEFGH"]
                    wrong += sum(1 for a, b in zip(got, want) if (abs(a - b) > 1e-9 if isinstance(b, float) and isinstance(a, float) else a != b))
                    grey += cells[f"E{row}"][2] == "FF8891A3" and cells[f"D{row}"][2] != "FF8891A3"
                    month = {"plan": month["plan"] + plan, "last": month["last"] + last, "cost": month["cost"] + cost}
                totals = [cells["D3"][0], cells["E3"][0], cells["F3"][0], cells["H3"][0]]
                c.eq(f"{lang}: purchase list {d['months'][m]['key']}: totals above the table", totals, [month["plan"], month["last"], month["plan"] - month["last"], month["cost"] / 1e6], tol=1e-6)
                c.ok(f"{lang}: purchase list {d['months'][m]['key']}: the totals are formulas over the rows", cells["D3"][1] == f"SUBTOTAL(109,D6:D{5 + len(listed)})")
                annual = {k: annual[k] + month[k] for k in annual}
            c.eq(f"{lang}: purchase list: cells that differ from the results ({7 * len(listed) * len(d['months']):,} compared)", wrong, 0)
            c.eq(f"{lang}: purchase list: rows with the year earlier in grey", grey, len(listed) * len(d["months"]))
            end = 5 + len(d["months"])
            summary = sheets[names[0]]
            c.eq(f"{lang}: purchase list: the year on the summary sheet", [summary[f"{col}{end}"][0] for col in "CDE"], [annual["plan"], annual["last"], annual["plan"] - annual["last"]])
            c.eq(f"{lang}: purchase list: all months add up to the plan", annual["plan"], tot["plan_units"])
            c.eq(f"{lang}: purchase list: cost of the year is the plan at shelf prices x (1 - margin)", summary[f"F{end}"][0], tot["plan_value"] * (1 - R["meta"]["config"]["margin"]), tol=0.006)
            close(page)

            print(f"Language {lang}: every explanation")
            for group in ("INFO", "METHOD"):
                for name in page.evaluate(f"Object.keys(MAGAZYN.{group})"):
                    page.evaluate(f"MAGAZYN.{group}.{name}()")
                    page.wait_for_selector("#drawer.on")
                    text = page.inner_text("#drawer")
                    c.ok(f"{lang}: {group}.{name} has content", len(text) > 150 and not [w for w in BAD if w in text])
                    if lang == "en":
                        c.ok(f"en: {group}.{name} is translated", not (POLISH & set(prose(page, "#drawer"))))
                    page.wait_for_function("getComputedStyle(document.getElementById('drawer')).transform === 'none'")  # the slide-in has ended
                    box = page.locator("#drawer").bounding_box()
                    c.ok(f"{lang}: {group}.{name} fits the screen", box["x"] >= 0 and box["x"] + box["width"] <= 1440 + 1)
                    close(page)
            c.ok(f"{lang}: no errors in the console", errors == [], str(errors[:3]))
            ctx.close()

        print("Actions, the future, segments, products, method (Polish)")
        ctx, page, errors = open_page("pl", "actions")
        c.eq("actions: stock amount", number(page.inner_text("#actLess")), whole(tot["less"]["saving"]))
        c.eq("actions: margin amount", number(page.inner_text("#actMore")), whole(tot["more"]["profit"]))
        listed = [i for i in range(len(P["id"])) if P["status"][i] != 2]
        for m, month in enumerate(d["months"]):
            cells = page.locator(f"#months tbody tr[data-month='{month['key']}'] td").all_inner_texts()
            plan, last = sum(P["plan_months"][i][m] for i in listed), sum(P["last_months"][i][m] for i in listed)
            cost = sum(P["plan_months"][i][m] * round(P["price"][i] * 100) for i in listed) * (1 - R["meta"]["config"]["margin"]) / 100
            c.eq(f"month {month['key']}: to order, a year earlier, change", [number(x) for x in cells[1:4]], [float(plan), float(last), float(plan - last)])
            c.eq(f"month {month['key']}: purchase cost", number(cells[4]), whole(cost))
        foot = page.locator("#months tfoot td").all_inner_texts()
        c.eq("months: the total is the plan of the year", number(foot[1]), tot["plan_units"])
        c.eq("months: the year earlier, all products of the plan", number(foot[2]), float(sum(P["last_year"][i] for i in listed)))
        for j, name in enumerate(d["dept_names"]):
            cells = page.locator(f"#depts tr[data-dept='{name}'] td").all_inner_texts()
            t = R["scopes"][name]["totals"]
            c.eq(f"department {name}: products, less, more", [number(x) for x in cells[1:4]], [float(t["n"]), float(t["less"]["n"]), float(t["more"]["n"])])
            c.eq(f"department {name}: change in units", number(cells[4]), t["less"]["units"] + t["more"]["units"])
            c.eq(f"department {name}: unsold stock", number(cells[5]), whole(-(t["less"]["saving"] + t["more"]["saving"])) + 0.0)
            c.eq(f"department {name}: margin", number(cells[6]), whole(t["less"]["profit"] + t["more"]["profit"]) + 0.0)
            c.eq(f"department {name}: weekly error", number(cells[7]), round(R["scopes"][name]["accuracy"]["test"]["mape"] * 100, 1), tol=0.051)
        go(page, "future")
        change = np.array(R["scopes"]["store"]["change"]) - 1
        moved = np.flatnonzero(np.abs(change) >= 0.01)
        page.locator("#view .more-row button").first.click()
        page.wait_for_function(f"document.querySelectorAll('#weeks tbody tr').length === {len(moved)}")
        shown = [number(t) for t in page.locator("#weeks tbody tr td:nth-child(2)").all_inner_texts()]
        c.eq("future: calendar changes, largest first", shown, [round(float(v) * 100, 1) + 0.0 for v in sorted(change[moved], key=lambda v: -abs(v))])
        plans = [number(t) for t in page.locator("#weeks tbody tr td:nth-child(3)").all_inner_texts()]
        c.eq("future: plan of the changed weeks", sorted(plans), sorted(whole(R["scopes"]["store"]["plan"][w]) for w in moved))
        c.eq("future: holidays in another week", page.locator("#moves tbody tr").count(), sum(1 for m in R["calendar"]["moves"] if m["shift"]))
        snap = {k: R["scopes"][k]["effects"]["snap_week"] for k in ["store", *d["dept_names"]]}
        c.eq("future: SNAP effects, largest first", [number(t) for t in page.locator("#snap .meter span:last-child").all_inner_texts()], [whole(v * 100) + 0.0 for v in sorted(snap.values(), reverse=True)])
        for scope in ["store", *d["dept_names"]]:
            page.select_option("#scope", scope)
            c.eq(f"future {scope}: triangles mark the changed weeks", page.locator("#yearPlot path.up, #yearPlot path.down").count(), int((np.abs(np.array(R["scopes"][scope]["change"]) - 1) >= 0.01).sum()))
        go(page, "plan")
        for scope in ["store", *d["dept_names"]]:
            page.select_option("#scope", scope)
            past, plan_line, fit_line = (page.get_attribute(f"#plot path.{cls}", "d") for cls in ("l-past", "l-plan", "l-fit"))
            fit = R["scopes"][scope]["fit"]
            c.eq(f"chart {scope}: one point per week of the past", past.count("L"), d["n_weeks"] - 1)
            c.eq(f"chart {scope}: 52 weeks of the plan, starting from the last week of the data", plan_line.count("L"), 52)
            c.eq(f"chart {scope}: the model's line covers every week it can forecast", fit_line.count("L"), d["n_weeks"] - fit["start"] - 1)
            c.ok(f"chart {scope}: no line is broken", past.count("M") == plan_line.count("M") == fit_line.count("M") == 1)
            c.ok(f"chart {scope}: the plan continues where the past ends", plan_line[1:].split("L")[0] == past.split("L")[-1])
            drawn = np.array(page.evaluate(f"MAGAZYN.fitLine('{scope}')"))
            want = np.array(fit["model"]) + np.array(R["scopes"][scope]["history"][fit["start"]:]) - np.array(fit["actual"])
            c.ok(f"chart {scope}: the model's line is the fit plus the sales of the products it does not cover", np.allclose(drawn, want, atol=1e-6))
            note = [number(t) for t in page.locator("#fitNote b").all_inner_texts()]
            c.eq(f"chart {scope}: weeks, R2 and weekly error of the fit under the chart", note, [float(d["n_weeks"]), round(fit["r2"] * 100, 1), round(fit["mape"] * 100, 1)], tol=0.051)
        go(page, "segments")
        for cell in R["segments"]["cells"]:
            key = f"{cell['abc']}-{cell['pattern']}"
            c.eq(f"segment {key}: products in the field", number(page.inner_text(f"#matrix button[data-cell='{key}'] b")), float(cell["n"]))
            page.click(f"#matrix button[data-cell='{key}']")
            page.wait_for_selector(f"#matrix button[data-cell='{key}'][aria-pressed=true]")
            mask = (abc == cell["abc"]) & (pattern == cell["pattern"])
            facts = page.locator("#cell .facts b").all_inner_texts()
            c.eq(f"segment {key}: less, more, no change", [number(x) for x in facts[:3]], [float((mask & (direction < 0)).sum()), float((mask & (direction == 1)).sum()), float((mask & (direction == 0)).sum())])
            c.eq(f"segment {key}: plan units", number(facts[3]), float(arr["plan"][mask & (status != 2)].sum()))
        go(page, "products")
        options = {"fDir": {"less": direction < 0, "more": direction == 1, "same": direction == 0, "fresh": status == 1, "out": status == 2},
                   "fDept": {str(j): dept == j for j in range(len(d["dept_names"]))}, "fAbc": {str(k): abc == k for k in range(3)}, "fPattern": {str(k): pattern == k for k in range(4)}}
        for control, values in options.items():
            for value, mask in values.items():
                page.select_option(f"#{control}", value)
                c.eq(f"products: filter {control}={value}", number(page.inner_text("#count").split(" z ")[-1]), float(mask.sum()))
            page.select_option(f"#{control}", "all" if control == "fDir" else "-1")
        rng = np.random.default_rng(11)
        for i in rng.choice(np.flatnonzero(status == 0), size=12, replace=False):
            page.evaluate(f"MAGAZYN.openProduct({int(i)})")
            page.wait_for_selector("#drBody .plot svg", state="attached")
            facts = page.locator("#drBody .facts b").all_inner_texts()
            c.eq(f"product {P['id'][i]}: last year, plan", [number(facts[0]), number(facts[2])], [arr["last_year"][i], arr["plan"][i]])
            c.eq(f"product {P['id'][i]}: forecast", number(facts[1]), round(float(arr["forecast"][i]), 1), tol=0.051)
            low, high = facts[3].split("–")
            c.eq(f"product {P['id'][i]}: 80% range", [number(low), number(high)], [arr["low"][i], arr["high"][i]])
            c.eq(f"product {P['id'][i]}: 13 bars of the plan", page.locator("#drBody .plot rect.bar-plan").count(), 13)
            hist = P["history"][i]
            first = next(k for k, v in enumerate(hist) if v > 0)
            empty = sum(1 for v in hist[first:] if v == 0)
            c.eq(f"product {P['id'][i]}: a mark for every four weeks without a sale", page.locator("#drBody .plot rect.bar-none").count(), empty)
            c.eq(f"product {P['id'][i]}: a bar for every other period of the past", page.locator("#drBody .plot rect.bar-past").count(), len(hist) - empty)
            c.ok(f"product {P['id'][i]}: the note under the chart counts the periods without a sale", (str(empty) in page.inner_text("#gaps")) if empty else ("bez przerw" in page.inner_text("#gaps")))
            close(page)
        go(page, "method")
        cmp_ = year["comparable"]
        seen = year["train_all"], acc["train_all"]  # training: the final model on every year of the past
        want = [[seen[0]["r2"], year["test"]["r2"], None], [None, cmp_["model_r2"], cmp_["last_year_r2"]], [seen[0]["wape"], year["test"]["wape"], None],
                [None, cmp_["model_wape"], cmp_["last_year_wape"]], [seen[1]["mape"], acc["test"]["mape"], None], [seen[1]["year_error"], acc["test"]["year_error"], None]]
        for r, row in enumerate(want):
            cells = page.locator(f"#accTable tbody tr:nth-child({r + 1}) td").all_inner_texts()[1:]
            for got, value in zip(cells, row):
                c.ok(f"accuracy table row {r + 1}", (value is None and got == "–") or (value is not None and math.isclose(number(got), round(value * 100, 1), abs_tol=0.051)), f"({got} / {value})")
        summary = R["money_check"]["summary"]
        got = [number(t) for t in page.locator("#moneyCheck .v").all_inner_texts()]
        c.eq("money check on the page", got, [whole(summary["less_saving_ratio"] * 100), whole(summary["more_profit_ratio"] * 100), whole(-summary["excess_cut"] * 100) + 0.0, whole(-summary["missed_cut"] * 100) + 0.0])
        years = len(R["scopes"]["store"]["backtest"])
        for cls in ("l-past", "l-plan"):
            line = page.get_attribute(f"#backPlot path.{cls}", "d")
            c.ok(f"back-test: {cls} runs through all tested years without a break", page.locator(f"#backPlot path.{cls}").count() == 1 and line.count("M") == 1 and line.count("L") == 52 * years - 1)
        c.eq("back-test: a mark where a new forecast starts", page.locator("#backPlot line.zone-edge").count(), years - 1)
        spec, facts = R["model"]["spec"], R["model"]["training"]
        for scope in ["store", *d["dept_names"]]:
            page.select_option("#scope", scope)
            fit = R["scopes"][scope]["fit"]
            past, fit_line = (page.get_attribute(f"#fitPlot path.{cls}", "d") for cls in ("l-past", "l-fit"))
            c.ok(f"fit {scope}: sales over all weeks, the model from its first forecast week, no breaks",
                 past.count("L") == d["n_weeks"] - 1 and fit_line.count("L") == fit["weeks"] - 1 and past.count("M") == fit_line.count("M") == 1)
            shown = page.locator("#fitFacts b").all_inner_texts()
            c.eq(f"fit {scope}: R2 and mean weekly error", [number(shown[0]), number(shown[1])], [round(fit["r2"] * 100, 1), round(fit["mape"] * 100, 1)], tol=0.051)
            c.eq(f"fit {scope}: weeks and rows of training", [number(shown[2]), number(shown[3])], [float(facts["weeks"]), float(facts["rows"])])
            c.eq(f"fit {scope}: the test chart shows the same scope", page.input_value("#scopeTest"), scope)
        page.select_option("#scope", "store")
        model_facts = page.inner_text("#modelFacts")
        c.ok("model: library, version and estimator named", f"{spec['library']} {spec['version']}" in model_facts and spec["estimator"] in model_facts, model_facts[:160])
        digits = lambda text: re.sub(r"[^0-9]", "", text)  # noqa: E731
        told = digits(page.inner_text("#trainingText"))
        for key in ("rows", "rows_near", "rows_far", "rows_far_possible"):
            c.ok(f"model: training text gives {key}", str(facts[key]) in told)
        c.eq("model: eight numbered steps with equations", [t.strip() for t in page.locator("#equations .eq-step h4 .n").all_inner_texts()], [str(k) for k in range(1, 9)])
        formulas = page.locator("#equations .eq").all_inner_texts()
        c.ok("model: every equation is built (nothing of the formula language left)", len(formulas) == 8 and all(len(f) > 5 and not re.search(r"[\\{}_^]", f) for f in formulas))
        guard = R["model"]["guard"]
        c.ok("model: the bound on weekly forecasts is reported with its counts", digits(str(guard["test"]["of_weeks"])) in digits(page.inner_text("#equations [data-eq=model] .where")))
        c.eq("measures: every term explained", page.locator("#glossary .term").count(), page.evaluate("Object.keys(MAGAZYN.GLOSSARY).length"))
        here = page.inner_text("#glossary .term[data-term=r2] .here")
        c.eq("measures: R2 of training, test and fit", [float(x.replace(",", ".")) for x in re.findall(r"(\d+[.,]\d)%", here)],
             [round(year["train_all"]["r2"] * 100, 1), round(year["test"]["r2"] * 100, 1), round(R["scopes"]["store"]["fit"]["r2"] * 100, 1)], tol=0.051)
        for target in page.eval_on_selector_all("#jumps button", "els => els.map(e => e.dataset.jump)"):
            c.eq(f"method: the link '{target}' has its section", page.locator(f"#{target}").count(), 1)
        page.evaluate("MAGAZYN.METHOD.accuracy()")
        page.wait_for_selector("#drawer.on")
        rows = page.locator("#drBody table").first.locator("tbody tr")
        c.eq("method: one row per yearly plan of the final model, early and tested", rows.count(), len(R["model"]["early"]) + len(R["model"]["folds"]))
        tested = [number(t) for t in page.locator("#drBody table").first.locator("tbody tr td:nth-child(4)").all_inner_texts() if t.strip() != "–"]
        c.eq("method: a test result for every fold", len(tested), len(R["model"]["folds"]))
        c.ok("method: every test has R2 of at least 80%", min(tested) >= 80.0, str(tested))
        close(page)
        c.ok("no errors in the console", errors == [], str(errors[:3]))
        ctx.close()

        print("Widths, themes, every i and ?")
        for width in (390, 768, 1280, 1440):
            for theme in ("light", "dark"):
                ctx, page, errors = open_page("en" if theme == "dark" else "pl", "plan", width=width, height=844 if width < 500 else 900, theme=theme)
                for view in VIEWS:
                    go(page, view)
                    scroll_width, inner = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
                    c.ok(f"{width}px {theme} {view}: no sideways scrolling", scroll_width <= inner, f"({scroll_width} > {inner})")
                    if width in (390, 1440) and theme == "light":
                        for kind in ("i", "q"):
                            for j in range(page.locator(f"#view button.{kind}:visible").count()):
                                button = page.locator(f"#view button.{kind}:visible").nth(j)
                                button.scroll_into_view_if_needed()
                                button.click()
                                page.wait_for_selector("#drawer.on")
                                page.wait_for_function("getComputedStyle(document.getElementById('drawer')).transform === 'none'")
                                box = page.locator("#drawer").bounding_box()
                                text = page.inner_text("#drawer")
                                c.ok(f"{width}px {view}: {kind} #{j} opens with content and fits", len(text) > 150 and not [w for w in BAD if w in text] and box["x"] >= -0.5 and box["x"] + box["width"] <= width + 0.5)
                                close(page)
                c.ok(f"{width}px {theme}: no errors in the console", errors == [], str(errors[:3]))
                ctx.close()
        browser.close()

    print(f"\n{c.n} checks, {len(c.failed)} failures")
    if c.failed:
        print("FAILURES:")
        for name in c.failed:
            print("  " + name)
        return False
    print("APP CHECKS PASSED")
    return True


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(0 if main(Path(sys.argv[1]), Path(sys.argv[2])) else 1)
