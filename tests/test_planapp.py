"""The app: one self-contained file, consistent sources, two languages, and (in a real browser) the numbers of the results."""

from __future__ import annotations

import json
import math
import re
import zipfile
from importlib import resources
from xml.etree import ElementTree

import pytest

from magazyn import planrun as pr, yearmodel as ym
from magazyn.planapp import SCRIPTS, app_script, render_app

FAST = pr.PlanConfig(n_folds=5, model=ym.ModelConfig(max_iter=30, max_leaf_nodes=15, min_samples_leaf=20, long_share=0.5))
WIDTHS = (390, 768, 1280)
VIEWS = ("plan", "actions", "future", "segments", "products", "method")
POLISH_LETTERS = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
BAD_WORDS = ("undefined", "NaN", "null", "Infinity", "[object", "false")


@pytest.fixture(scope="module")
def app(m5_zip, tmp_path_factory):
    out = tmp_path_factory.mktemp("app")
    results = json.loads(pr.run_plan(m5_zip, out / "results", FAST, log=lambda *_: None).read_text(encoding="utf-8"))
    page = render_app(results, out / "docs" / "index.html")
    return {"results": results, "page": page, "html": page.read_text(encoding="utf-8")}


def _template(name: str) -> str:
    return (resources.files("magazyn") / "templates" / name).read_text(encoding="utf-8")


def test_page_is_self_contained(app):
    html = app["html"]
    for marker in ("__DATA__", "/*__FONTS__*/", "/*__APP__*/"):
        assert marker not in html
    assert html.count("@font-face") == 2 and "Instrument Sans" in html and html.count("<script") == 2
    # nothing is loaded from the network: no external scripts, styles, fonts or images
    assert not re.search(r"""<(?:script|link|img|iframe)[^>]+(?:src|href)=["']https?://""", html)
    assert "url(http" not in html and "@import" not in html
    embedded = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S).group(1)
    assert json.loads(embedded.replace("<\\/", "</")) == app["results"]


def test_data_cannot_break_out_of_its_script_element(app, tmp_path):
    hostile = json.loads(json.dumps(app["results"]))
    hostile["meta"]["store"] = "</script><script>window.hacked = 1</script>"
    html = render_app(hostile, tmp_path / "x.html").read_text(encoding="utf-8")
    assert html.count("</script>") == 2 and "<\\/script>" in html


def test_every_source_is_cited_and_every_citation_resolves():
    js = app_script()
    block = js.split("const REFS = {", 1)[1].split("\n};", 1)[0]
    keys = set(re.findall(r"^\s*([a-z0-9]+): \[", block, re.M))
    assert len(keys) >= 18
    cited = set()
    for call in re.findall(r"\.\.\.refs\(([^)]*)\)", js):
        cited.update(re.findall(r'"([a-z0-9]+)"', call))
    assert cited - keys == set(), f"citations without a source: {cited - keys}"
    assert keys - cited == set(), f"sources never cited: {keys - cited}"
    for line in filter(None, map(str.strip, block.splitlines())):  # a link is either a full https address or absent
        assert re.search(r'", (null|"https://[^"]+")\],?$', line.strip()), line


def test_every_event_and_department_has_a_name_in_both_languages():
    from magazyn import events

    js = _template("app.i18n.js")
    block = js.split("event: {", 1)[1].split("\n  },", 1)[0]
    pairs = dict((k, (pl, en)) for k, pl, en in re.findall(r'"([^"]+)": \["([^"]+)", "([^"]+)"\]', block))
    assert set(pairs) == set(events.EVENT_TYPE)
    assert all(not (POLISH_LETTERS & set(en)) for _, en in pairs.values())
    for dept in ("FOODS_1", "FOODS_2", "FOODS_3", "HOBBIES_1", "HOBBIES_2", "HOUSEHOLD_1", "HOUSEHOLD_2"):
        assert re.search(rf'{dept}: \["[^"]+", "[^"]+"\]', js)
    for name in events.MAJOR:  # the Polish cases used in "the week before ..." exist for every major event
        assert js.count(f'"{name}": "') == 2


def test_no_leftover_wording_from_the_prototype():
    text = app_script() + _template("app.html")
    for word in ("TODO", "FIXME", "lorem", "Lorem", "console.log", "debugger"):
        assert word not in text
    assert SCRIPTS == ("app.i18n.js", "app.core.js", "app.xlsx.js", "app.views.js")


# ----------------------------------------------------------------------------- in a real browser
def _launch(p):
    for kwargs in ({"channel": "chrome"}, {"executable_path": "/usr/bin/google-chrome", "args": ["--no-sandbox"]}, {}):
        try:
            return p.chromium.launch(**kwargs)
        except Exception:  # noqa: BLE001 - try the next way of finding a browser
            continue
    return None


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api", reason="playwright is not installed")
    with sync_api.sync_playwright() as p:
        b = _launch(p)
        if b is None:
            pytest.skip("no Chrome or Chromium to run the app in")
        yield b
        b.close()


def _open(browser, app, lang="pl", view="plan", width=1280, height=900, theme="light"):
    ctx = browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(f"{app['page'].resolve().as_uri()}?lang={lang}&theme={theme}#/{view}")
    page.wait_for_selector("#view > *")
    page.wait_for_timeout(120)  # charts are drawn in the next animation frame
    return ctx, page, errors


def _go(page, view):
    page.evaluate(f"MAGAZYN.go('{view}')")
    page.wait_for_function(f"MAGAZYN.state.view === '{view}' && document.querySelector('#view > *')")
    page.wait_for_timeout(120)


def _number(text: str) -> float:
    """The first number in a text printed by the app in either language (1 234,5 or 1,234.5)."""
    cleaned = text.replace("\u2212", "-").replace(" ", "").replace("\u00a0", "").replace("\u202f", "").replace("$", "")
    match = re.search(r"-?\d[\d.,]*", cleaned).group(0).rstrip(".,")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", match):  # English thousands
        match = match.replace(",", "")
    return float(match.replace(",", "."))


def _percents(text: str) -> list[float]:
    """Every percentage printed in a text, in either language, with its sign."""
    return [float(x.replace("\u2212", "-").replace(",", ".")) for x in re.findall(r"([\u2212-]?\d+(?:[.,]\d+)?)%", text)]


def _whole(value: float) -> float:
    """A value as the page prints it: rounded half up to a whole number (JavaScript's Math.round)."""
    return float(math.floor(value + 0.5))


def _csv(download, sep: str) -> list[list[str]]:
    text = open(download.path(), encoding="utf-8-sig", newline="").read()
    return [line.split(sep) for line in text.strip().split("\r\n")]


def _prose(page, selector: str) -> str:
    """Text of an element without its lists of sources (author names keep their own letters in every language)."""
    return page.evaluate("""sel => { const n = document.querySelector(sel).cloneNode(true);
        n.querySelectorAll('ol.refs').forEach(e => e.remove()); return n.textContent; }""", selector)


def _close_drawer(page):
    page.keyboard.press("Escape")
    page.wait_for_selector("#drawer:not(.on)", state="attached")


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_tiles_show_the_numbers_of_the_results(browser, app, lang):
    ctx, page, errors = _open(browser, app, lang=lang)
    res = app["results"]
    tot, year, store = res["totals"], res["model"]["products"]["year"], res["scopes"]["store"]["accuracy"]
    # the page adds up the same published arrays the totals were built from: whole dollars must agree exactly
    assert _number(page.inner_text("#lessValue")) == _whole(tot["less"]["saving"])
    assert _number(page.inner_text("#moreValue")) == _whole(tot["more"]["profit"])
    assert _number(page.inner_text("#planValue")) == tot["plan_units"]
    exact = page.evaluate("() => { const s = MAGAZYN.summarize(); return [s.less.saving, s.more.profit, s.less.profit, s.more.saving, s.less.units, s.more.units]; }")
    assert exact == pytest.approx([tot["less"]["saving"], tot["more"]["profit"], tot["less"]["profit"], tot["more"]["saving"],
                                   tot["less"]["units"], tot["more"]["units"]], rel=1e-9)
    counts = page.evaluate("() => { const s = MAGAZYN.summarize(); return [s.less.ids.length, s.more.ids.length, s.same.ids.length, s.fresh.length, s.out.length, s.all.length]; }")
    assert counts == [tot["less"]["n"], tot["more"]["n"], tot["same"]["n"], tot["new"]["n"], res["data"]["n_not_planned"], res["data"]["n_plan"]]
    # training (the final model on the whole past) on the tile next to the test value, for R2 and for the weekly error
    assert _number(page.inner_text("#r2Train")) == pytest.approx(year["train_all"]["r2"] * 100, abs=0.51)
    assert _number(page.inner_text("#r2Test")) == pytest.approx(year["test"]["r2"] * 100, abs=0.51)
    assert _number(page.inner_text("#mapeTrain")) == pytest.approx(store["train_all"]["mape"] * 100, abs=0.051)
    assert _number(page.inner_text("#mapeTest")) == pytest.approx(store["test"]["mape"] * 100, abs=0.051)
    assert ("$" in page.inner_text("#lessValue")) == (lang == "en") and ("USD" in page.inner_text("#lessValue")) == (lang == "pl")
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_margin_slider_rescales_the_money(browser, app):
    ctx, page, errors = _open(browser, app)
    read = "() => { const s = MAGAZYN.summarize(); return [s.less.saving, s.more.profit, s.less.units, s.planUnits]; }"
    saving25, profit25, units, plan = page.evaluate(read)
    page.evaluate("() => { const m = document.getElementById('margin'); m.value = 50; m.dispatchEvent(new Event('input', { bubbles: true })); }")
    saving50, profit50, units50, plan50 = page.evaluate(read)
    # stock is valued at cost = price x (1 - margin); margin is price x margin; the plan in units does not move
    assert saving50 == pytest.approx(saving25 * 0.50 / 0.75) and profit50 == pytest.approx(profit25 * 2)
    assert (units50, plan50) == (units, plan)
    assert page.inner_text("#marginVal").startswith("50")
    assert _number(page.inner_text("#lessValue")) == _whole(saving50) and _number(page.inner_text("#moreValue")) == _whole(profit50)
    assert str(int(_whole(saving50))) in page.inner_text("#lead").replace(" ", "").replace("\u00a0", "")
    _go(page, "actions")  # the margin travels with the user to the other views
    assert _number(page.inner_text("#actLess")) == _whole(saving50) and _number(page.inner_text("#actMore")) == _whole(profit50)
    assert errors == []
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_header_names_the_store_and_both_periods(browser, app, lang):
    ctx, page, errors = _open(browser, app, lang=lang)
    d = app["results"]["data"]

    def shown(iso: str) -> str:
        y, m, day = iso.split("-")
        month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(m) - 1]
        return f"{day}.{m}.{y}" if lang == "pl" else f"{int(day)} {month} {y}"

    for view in VIEWS:  # the header with both periods stays on every view
        _go(page, view)
        data, plan = page.inner_text("#periodData").replace("\u00a0", " "), page.inner_text("#periodPlan").replace("\u00a0", " ")
        assert shown(d["first_week"]) in data and shown(d["last_week_end"]) in data
        assert shown(d["plan_start"]) in plan and shown(d["plan_end"]) in plan
        assert ("Dane" if lang == "pl" else "Data") in data and ("Przyszłość" if lang == "pl" else "The future") in plan
        head = page.inner_text("#view .eyebrow")
        assert "Walmart" in head and app["results"]["meta"]["store"] in head
    assert "Walmart" in page.inner_text("#storeCard") and "Walmart" in page.title()
    _go(page, "plan")
    ribbon = page.inner_text("#ribbon").replace("\u00a0", " ")
    assert shown(d["first_week"]) in ribbon and shown(d["plan_end"]) in ribbon and str(d["n_weeks"]) in ribbon
    assert shown(d["plan_start"]) in page.inner_text("#title").replace("\u00a0", " ")
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_language_switch_translates_every_view_and_panel(browser, app):
    ctx, page, errors = _open(browser, app, lang="pl")
    assert page.evaluate("document.documentElement.lang") == "pl"
    polish = {}
    for view in VIEWS:
        _go(page, view)
        polish[view] = page.inner_text("#app")
        assert POLISH_LETTERS & set(polish[view]), view
    page.click("button[data-lang=en]")
    page.wait_for_function("document.documentElement.lang === 'en'")
    for view in VIEWS:
        _go(page, view)
        text = _prose(page, "#app")
        assert not (POLISH_LETTERS & set(text)), (view, sorted(POLISH_LETTERS & set(text)))
        assert page.inner_text("#app") != polish[view]
    # every explanation, for the client and for the method, in English
    for group in ("INFO", "METHOD"):
        for name in page.evaluate(f"Object.keys(MAGAZYN.{group})"):
            page.evaluate(f"MAGAZYN.{group}.{name}()")
            page.wait_for_selector("#drawer.on")
            text = _prose(page, "#drawer")
            assert len(text) > 150 and not (POLISH_LETTERS & set(text)), (group, name, sorted(POLISH_LETTERS & set(text)))
            assert not [w for w in BAD_WORDS if w in text], (group, name)
            _close_drawer(page)
    for kind in ("less", "more", "same", "fresh", "out", "all"):
        page.evaluate(f"MAGAZYN.openList('{kind}')")
        page.wait_for_selector("#drawer.on")
        assert not (POLISH_LETTERS & set(_prose(page, "#drawer"))), kind
        _close_drawer(page)
    assert page.evaluate("MAGAZYN.planHead().concat(MAGAZYN.weekHead().slice(0, 2), MAGAZYN.calendarHead()).join('|')").isascii()
    # the choice is remembered and the switch works both ways
    page.reload()
    page.wait_for_selector("#view > *")
    page.goto(app["page"].resolve().as_uri())
    page.wait_for_selector("#view > *")
    assert page.evaluate("document.documentElement.lang") == "en"
    page.click("button[data-lang=pl]")
    page.wait_for_function("document.documentElement.lang === 'pl'")
    assert POLISH_LETTERS & set(page.inner_text("#app"))
    assert errors == []
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize("lang,sep", [("pl", ";"), ("en", ",")])
def test_lists_show_the_products_and_download_them(browser, app, lang, sep):
    ctx, page, errors = _open(browser, app, lang=lang)
    res, P = app["results"], app["results"]["products"]
    tot = res["totals"]
    page.click("#tiles .kpi:nth-child(1) button.i")
    page.wait_for_selector("#drawer.on")
    assert str(tot["less"]["n"]) in page.inner_text("#drTitle")
    assert page.locator("#drBody tbody tr").count() == min(tot["less"]["n"], 50)
    with page.expect_download() as info:
        page.locator("#drBody .tools-row button", has_text="CSV").click()
    rows = _csv(info.value, sep)
    assert rows[0][0] == ("produkt" if lang == "pl" else "product") and len(rows) == 1 + tot["less"]["n"]
    expected = {P["id"][i] for i in range(len(P["id"])) if P["status"][i] == 0 and P["plan"][i] < P["last_year"][i]}
    assert {r[0] for r in rows[1:]} == expected
    assert all(r[4] == ("zamów mniej" if lang == "pl" else "order less") for r in rows[1:])
    # a row of the list opens the product on top of the list; "back" returns to it
    first = page.locator("#drBody tbody tr").first
    pid = first.get_attribute("data-id")
    first.click()
    page.wait_for_function(f"document.getElementById('drTitle').textContent === '{pid}'")
    page.wait_for_selector("#drBody .plot svg rect.bar-plan", state="attached")  # the chart is drawn in the next frame
    assert page.locator("#drBody .plot svg rect.bar-past").count() > 20 and page.locator("#drBody .plot svg rect.bar-plan").count() == 13
    page.click("#drBody button.back")
    page.wait_for_function(f"document.getElementById('drTitle').textContent !== '{pid}'")
    _close_drawer(page)
    # the whole plan and the weekly plan from the download panel
    page.click("#downloads")
    page.wait_for_selector("#drawer.on")
    buttons = page.locator("#drBody ul.rows button")
    assert buttons.count() == 5
    with page.expect_download() as info:
        buttons.nth(0).click()
    plan = _csv(info.value, sep)
    assert len(plan) == 1 + res["data"]["n_plan"] and len(plan[0]) == 14
    column = [float(r[8].replace(",", ".")) for r in plan[1:]]
    assert sum(column) == tot["plan_units"]
    with page.expect_download() as info:
        buttons.nth(1).click()
    weekly = _csv(info.value, sep)
    assert len(weekly) == 1 + res["data"]["n_plan"] and len(weekly[0]) == 2 + 52 and weekly[0][2] == res["data"]["plan_start"]
    with page.expect_download() as info:
        buttons.nth(4).click()
    assert len(_csv(info.value, sep)) == 1 + 52
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_every_question_mark_and_info_circle_opens_with_content(browser, app):
    ctx, page, errors = _open(browser, app)
    opened = 0
    for view in VIEWS:
        _go(page, view)
        for kind in ("q", "i"):
            for j in range(page.locator(f"#view button.{kind}:visible").count()):
                button = page.locator(f"#view button.{kind}:visible").nth(j)
                button.scroll_into_view_if_needed()
                button.click()
                page.wait_for_selector("#drawer.on")
                body = page.inner_text("#drawer")
                assert len(body) > 150, f"{view} {kind} #{j} is nearly empty"
                assert not [w for w in BAD_WORDS if w in body], f"{view} {kind} #{j}: {body[:200]}"
                assert page.inner_text("#drKind") == ("?" if kind == "q" else "i")
                _close_drawer(page)
                opened += 1
    assert opened >= 30
    assert errors == []
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_no_broken_text_and_no_sideways_scrolling(browser, app, theme):
    for width in WIDTHS:
        ctx, page, errors = _open(browser, app, width=width, theme=theme, lang="en" if width == 768 else "pl")
        assert page.evaluate("document.documentElement.dataset.theme") == theme
        for view in VIEWS:
            _go(page, view)
            text = page.inner_text("#app")
            assert not [w for w in BAD_WORDS if w in text], (width, view)
            scroll_width, inner = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
            assert scroll_width <= inner, f"{view} is wider than the screen at {width}px"
            assert page.locator("#view h1").count() == 1
        nav = "#dock" if width < 1020 else "#nav"
        assert page.locator(f"{nav} a:visible").count() == len(VIEWS)
        page.locator(f"{nav} a[data-view=segments]").click()
        page.wait_for_function("MAGAZYN.state.view === 'segments'")
        assert page.locator(f"{nav} a[aria-current=page]").get_attribute("data-view") == "segments"
        page.click("#theme")
        assert page.evaluate("document.documentElement.dataset.theme") == ("dark" if theme == "light" else "light")
        assert errors == [], (width, errors)
        ctx.close()


@pytest.mark.browser
def test_chart_tooltip_never_outlives_the_pointers_visit(browser, app):
    """The tooltip of a chart closes when the pointer leaves, and also where a browser reports no leaving at all:
    the pointer seen elsewhere, anything scrolling, Escape, the window losing the pointer. Found by the app's user:
    the tooltip of the plan year stayed open."""
    shown = "document.getElementById('tip').classList.contains('on')"
    drawn = ("document.querySelectorAll('.plot svg .pt').length"
             " + [...document.querySelectorAll('.plot svg .cross')].filter(e => e.getAttribute('visibility') === 'visible').length")
    unreported = (
        "document.body.dispatchEvent(new PointerEvent('pointermove', {bubbles: true, clientX: 3, clientY: 3, pointerType: 'mouse'}))",
        "document.getElementById('view').dispatchEvent(new Event('scroll'))",
        "document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))",
        "window.dispatchEvent(new Event('blur'))",
        "document.documentElement.dispatchEvent(new PointerEvent('pointerleave', {pointerType: 'mouse'}))",
        "document.body.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, clientX: 3, clientY: 3, pointerType: 'mouse'}))",
    )
    ctx, page, errors = _open(browser, app)
    seen = 0
    for view in ("plan", "future", "method"):
        _go(page, view)
        charts = page.locator("#view .plot svg")
        for k in range(charts.count()):
            hit = charts.nth(k).locator(".hit")
            hit.scroll_into_view_if_needed()
            box = hit.bounding_box()
            x, y = box["x"] + box["width"] * 0.6, box["y"] + box["height"] * 0.5
            charts.nth(k).evaluate("""svg => { window.tipLost = 0; new MutationObserver(list => { for (const m of list) for (const node of m.removedNodes)
                if (node.nodeType === 1 && node.classList.contains('hit')) window.tipLost++; }).observe(svg, { childList: true }); }""")
            page.mouse.move(x - 60, y, steps=2)
            page.mouse.move(x, y, steps=10)
            assert page.evaluate(shown) and page.evaluate(drawn) >= 1, (view, k)
            # the area that listens is never taken out of the page under the pointer: a browser would not report the leave
            assert page.evaluate("window.tipLost") == 0 and charts.nth(k).evaluate("svg => svg.lastElementChild.classList.contains('hit')"), (view, k)
            page.mouse.move(x, box["y"] + box["height"] + 60, steps=1)
            page.wait_for_timeout(60)
            assert not page.evaluate(shown) and page.evaluate(drawn) == 0, (view, k)
            for act in unreported:
                page.mouse.move(x - 20, y, steps=2)
                page.mouse.move(x, y, steps=3)
                assert page.evaluate(shown), (view, k, act)
                page.evaluate(act)
                assert not page.evaluate(shown) and page.evaluate(drawn) == 0, (view, k, act)
            page.mouse.move(5, 5)
            seen += 1
    assert seen >= 4 and errors == []
    ctx.close()
    # on a touch screen a tap opens the tooltip and it stays readable; a tap elsewhere or a scroll closes it
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    page = ctx.new_page()
    page.goto(f"{app['page'].resolve().as_uri()}?lang=pl#/future")
    page.wait_for_selector("#yearPlot svg .hit")
    hit = page.locator("#yearPlot svg .hit")
    hit.scroll_into_view_if_needed()
    box = hit.bounding_box()
    x, y = box["x"] + box["width"] * 0.5, box["y"] + box["height"] * 0.5
    page.touchscreen.tap(x, y)
    page.wait_for_timeout(200)
    assert page.evaluate(shown)
    page.touchscreen.tap(box["x"] + 30, max(70.0, box["y"] - 40))
    page.wait_for_timeout(200)
    assert not page.evaluate(shown) and page.evaluate(drawn) == 0
    page.touchscreen.tap(x, y)
    page.wait_for_timeout(150)
    assert page.evaluate(shown)
    page.evaluate("window.scrollBy(0, 400)")
    page.wait_for_timeout(250)
    assert not page.evaluate(shown)
    ctx.close()


@pytest.mark.browser
def test_charts_show_the_past_and_the_future(browser, app):
    ctx, page, errors = _open(browser, app)
    res = app["results"]
    T = res["data"]["n_weeks"]
    for scope in page.eval_on_selector_all("#scope option", "els => els.map(e => e.value)"):
        page.select_option("#scope", scope)
        assert page.locator("#plot path.l-past").count() == 1 and page.locator("#plot path.l-plan").count() == 1
        assert page.locator("#plot rect.zone").count() == 1 and page.locator("#plot path.band").count() == 1
        # one point per week: the whole past, then the 52 weeks of the plan, which start from the last week of the data
        past, plan_line, fit_line = (page.get_attribute(f"#plot path.{c}", "d") for c in ("l-past", "l-plan", "l-fit"))
        assert past.count("L") == T - 1 and plan_line.count("L") == 52
        # the model's line covers every week of the past it can forecast: from its first origin to the end of the data
        fit = res["scopes"][scope]["fit"]
        assert fit_line.count("L") == fit["weeks"] - 1 == T - fit["start"] - 1
        # no line is broken anywhere, and the plan continues exactly where the past ends
        assert past.count("M") == plan_line.count("M") == fit_line.count("M") == 1
        assert plan_line[1:].split("L")[0] == past.split("L")[-1]
        drawn = page.evaluate(f"MAGAZYN.fitLine('{scope}')")
        want = [m + h - a for m, h, a in zip(fit["model"], res["scopes"][scope]["history"][fit["start"]:], fit["actual"])]
        assert drawn == pytest.approx(want, abs=1e-6)
        note = page.inner_text("#fitNote")
        assert _number(note.split("R²")[1]) == pytest.approx(fit["r2"] * 100, abs=0.051)
    labels = " ".join(page.locator("#plot text").all_text_contents())
    assert "Przeszłość" in labels and "Przyszłość" in labels
    page.locator("#plot").scroll_into_view_if_needed()
    box = page.locator("#plot rect.hit").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.3, box["y"] + box["height"] / 2)
    assert "Sprzedaż" in page.inner_text("#tip") and "Model" in page.inner_text("#tip") and "Plan" not in page.inner_text("#tip")
    page.mouse.move(box["x"] + 3, box["y"] + box["height"] / 2)  # the first weeks: history only, the model has no forecast yet
    assert "Sprzedaż" in page.inner_text("#tip") and "Model" not in page.inner_text("#tip")
    page.mouse.move(box["x"] + box["width"] - 4, box["y"] + box["height"] / 2)
    assert "Plan" in page.inner_text("#tip") and "rok temu" in page.inner_text("#tip")
    # the plan year week by week, with and without its parts
    _go(page, "future")
    assert page.locator("#yearPlot path.l-plan").count() == 1 and page.locator("#yearPlot path.l-ghost").count() == 1
    assert page.locator("#yearPlot path.l-a, #yearPlot path.l-b, #yearPlot path.l-c").count() == 0
    assert page.locator("#view .legend span").count() == 3
    page.click("#parts")
    # the three forecasts the plan line is the mean of: last year on the new calendar, the model, the typical year
    for line in ("l-a", "l-b", "l-c"):
        assert page.locator(f"#yearPlot path.{line}").count() == 1, line
        assert "NaN" not in page.locator(f"#yearPlot path.{line}").get_attribute("d")
    assert page.locator("#view .legend span").count() == 6 and "typowy rok" in page.inner_text("#view .legend")
    box = page.locator("#yearPlot rect.hit").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.5, box["y"] + box["height"] / 2)
    tip = page.inner_text("#tip")
    assert "Typowy rok" in tip and "Model" in tip and "Rok temu na nowym kalendarzu" in tip
    week = page.evaluate("""() => { const S = MAGAZYN.R.scopes[MAGAZYN.state.scope], n = MAGAZYN.R.model.shape.members_used;
        const j = MAGAZYN.R.data.dept_names.indexOf(MAGAZYN.state.scope); return { k: n[j], plan: S.plan, model: S.model, copy: S.copy, season: S.season }; }""")
    k = week["k"]  # the chart shows the last department: its plan line is the mean of the forecasts it has
    for w in range(52):
        mean = (week["model"][w] + week["copy"][w] + week["season"][w] - (3 - k) * week["model"][w]) / k
        assert week["plan"][w] == pytest.approx(mean, abs=0.11)
    # the chart keeps the scope chosen before (the last department); the table below is always the whole store
    assert page.locator("#yearPlot path.up, #yearPlot path.down").count() == page.evaluate("MAGAZYN.changedWeeks(MAGAZYN.state.scope).length")
    changed = page.evaluate("MAGAZYN.changedWeeks('store').length")
    assert page.locator("#weeks tbody tr").count() == min(8, changed)
    if changed > 8:
        page.locator("#view .more-row button").first.click()
        page.wait_for_function(f"document.querySelectorAll('#weeks tbody tr').length === {changed}")
    assert page.locator("#moves tbody tr").count() == sum(1 for m in res["calendar"]["moves"] if m["shift"])
    # the back-test: the tested years follow one another on one axis, without a break between them
    _go(page, "method")
    windows = len(res["scopes"]["store"]["backtest"])
    assert windows == 2 and page.locator("#backPlot path.l-past").count() == 1 and page.locator("#backPlot path.l-plan").count() == 1
    for cls in ("l-past", "l-plan"):
        d = page.get_attribute(f"#backPlot path.{cls}", "d")
        assert d.count("M") == 1 and d.count("L") == windows * 52 - 1
    assert page.locator("#backPlot line.zone-edge").count() == windows - 1  # the day a new forecast starts
    # the whole past with the model's line, for every scope
    for scope in page.eval_on_selector_all("#scope option", "els => els.map(e => e.value)"):
        page.select_option("#scope", scope)
        fit = res["scopes"][scope]["fit"]
        past, fit_line = (page.get_attribute(f"#fitPlot path.{c}", "d") for c in ("l-past", "l-fit"))
        assert past.count("M") == fit_line.count("M") == 1 and past.count("L") == T - 1 and fit_line.count("L") == fit["weeks"] - 1
        assert page.locator("#fitPlot path.l-plan").count() == 0 and page.locator("#fitPlot rect.lead-in").count() == 1
        shown = page.locator("#fitFacts b").all_inner_texts()
        assert _number(shown[0]) == pytest.approx(fit["r2"] * 100, abs=0.051) and _number(shown[1]) == pytest.approx(fit["mape"] * 100, abs=0.051)
        assert page.input_value("#scopeTest") == scope  # the two charts of the view always show the same scope
    page.select_option("#scopeTest", "store")
    assert page.input_value("#scope") == "store" and _number(page.locator("#fitFacts b").first.inner_text()) == pytest.approx(res["scopes"]["store"]["fit"]["r2"] * 100, abs=0.051)
    assert page.locator("#bibliography li").count() >= 20
    # accuracy in numbers: training and test side by side for the year, the month and the store's weeks
    year, month, acc = res["model"]["products"]["year"], res["model"]["products"]["month"], res["scopes"]["store"]["accuracy"]
    want = [[year["train_all"]["r2"], year["test"]["r2"], None], [None, year["comparable"]["model_r2"], year["comparable"]["last_year_r2"]],
            [year["train_all"]["wape"], year["test"]["wape"], None], [None, year["comparable"]["model_wape"], year["comparable"]["last_year_wape"]],
            [month["train_all"]["r2"], month["test"]["r2"], None], [None, month["comparable"]["model_r2"], month["comparable"]["last_year_r2"]],
            [acc["train_all"]["r2"], acc["test"]["r2"], None],
            [acc["train_all"]["mape"], acc["test"]["mape"], None], [acc["train_all"]["year_error"], acc["test"]["year_error"], None]]
    assert page.locator("#accTable tbody tr").count() == len(want)
    for r, row in enumerate(want):
        cells = page.locator(f"#accTable tbody tr:nth-child({r + 1}) td").all_inner_texts()[1:]
        for got, value in zip(cells, row):
            assert got == "–" if value is None else _percents(got) == pytest.approx([100 * value], abs=0.051), (r, got, value)
    assert acc["train_all"]["r2"] == pytest.approx(sum(f["train_r2"] for f in acc["early"] + acc["folds"]) / (len(acc["early"]) + len(acc["folds"])))
    shown = page.locator("#accuracy .facts b").all_inner_texts()
    assert [_percents(t)[0] for t in shown] == pytest.approx([100 * v for v in (year["test"]["r2"], year["test"]["wape"], month["test"]["r2"], acc["test"]["r2"],
                                                                                acc["test"]["mape"], acc["test"]["year_error"])], abs=0.051)
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_segments_matrix_and_its_lists(browser, app):
    ctx, page, errors = _open(browser, app, view="segments")
    cells = app["results"]["segments"]["cells"]
    assert page.locator("#matrix button.cell").count() == len(cells)
    assert page.locator("#matrix button.cell[aria-pressed=true]").count() == 1
    shown = sum(_number(t) for t in page.locator("#matrix button.cell b").all_inner_texts())
    assert shown == app["results"]["data"]["n_plan"]
    for c in cells[:4]:
        page.click(f"#matrix button.cell[data-cell='{c['abc']}-{c['pattern']}']")
        page.wait_for_selector(f"#matrix button.cell[data-cell='{c['abc']}-{c['pattern']}'][aria-pressed=true]")
        title = page.inner_text("#cell h2")
        assert _number(title.split(":")[1]) == c["n"]
        page.locator("#cell .more-row button").first.click()
        page.wait_for_selector("#drawer.on")
        assert _number(page.inner_text("#drTitle").split(":")[1]) == c["n"]
        _close_drawer(page)
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_products_table_filters_sorting_and_export(browser, app):
    ctx, page, errors = _open(browser, app, view="products")
    res, P = app["results"], app["results"]["products"]
    assert page.evaluate("MAGAZYN.filteredRows().length") == len(P["id"])
    stem = P["id"][0][:7]
    page.fill("#search", stem.lower())
    assert page.evaluate("MAGAZYN.filteredRows().length") == sum(1 for pid in P["id"] if stem in pid)
    page.fill("#search", "")
    page.select_option("#fDir", "more")
    assert page.evaluate("MAGAZYN.filteredRows().length") == res["totals"]["more"]["n"]
    page.locator("#table thead button[data-sort=plan]").click()
    plans = [_number(t) for t in page.locator("#table tbody tr td:nth-child(5)").all_inner_texts()]
    assert len(plans) == min(25, res["totals"]["more"]["n"]) and plans == sorted(plans, reverse=True)
    page.locator("#table thead button[data-sort=plan]").click()
    plans = [_number(t) for t in page.locator("#table tbody tr td:nth-child(5)").all_inner_texts()]
    assert plans == sorted(plans)
    with page.expect_download() as info:
        page.locator("#moreRow button", has_text="CSV").click()
    rows = _csv(info.value, ";")
    assert len(rows) == 1 + res["totals"]["more"]["n"]
    assert sum(float(r[9].replace(",", ".")) for r in rows[1:]) == res["totals"]["more"]["units"]
    # a filter that leaves nothing says so instead of showing an empty table
    page.fill("#search", "no-such-product")
    assert "Żaden produkt" in page.inner_text("#table")
    page.fill("#search", "")
    page.select_option("#fDir", "all")
    for row in (0, 3, 7):  # the product behind a row opens with its own chart and advice
        page.locator("#table tbody tr").nth(row).click()
        page.wait_for_selector("#drBody .plot svg", state="attached")
        assert page.locator("#drBody .plot svg").count() == 1 and page.locator("#drBody .advice").count() == 1
        body = page.inner_text("#drawer")
        assert not [w for w in BAD_WORDS if w in body], body[-200:]
        _close_drawer(page)
    assert errors == []
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_method_view_names_the_model_and_shows_its_equations(browser, app, lang):
    ctx, page, errors = _open(browser, app, lang=lang, view="method")
    res = app["results"]
    spec, training, year = res["model"]["spec"], res["model"]["training"], res["model"]["products"]["year"]
    plain = lambda text: text.replace("\u00a0", "").replace(",", "").replace(" ", "")  # noqa: E731 - numbers without separators
    # which model: read from the results, not typed into the page
    facts = page.inner_text("#modelFacts")
    assert f"scikit-learn {spec['version']}" in facts and spec["estimator"] in facts
    assert ("Poisson" in facts) and str(spec["trees"]) in facts and str(res["model"]["features"]) in facts
    # what it learned from: every week, and the count of training rows
    told = plain(page.inner_text("#trainingText"))
    for key in ("rows", "rows_near", "rows_far", "rows_far_possible"):
        assert str(training[key]) in told, key
    assert str(training["weeks"]) in page.inner_text("#view .lead")
    # the eight steps, each with a title, a sentence, an equation and the meaning of its symbols
    steps = page.locator("#equations .eq-step")
    assert steps.count() == 8 == page.evaluate("Object.keys(MAGAZYN.EQS).length")
    for j in range(8):
        step = steps.nth(j)
        assert step.locator("h4 .n").inner_text() == str(j + 1) and len(step.locator(".say").inner_text()) > 60
        assert step.locator(".eq > div").count() >= 1 and step.locator(".where dt").count() == step.locator(".where dd").count() >= 1
        formula = step.locator(".eq").inner_text()
        assert len(formula) > 5 and not re.search(r"[\\{}_^]", formula), formula  # nothing of the formula language is left on the page
    equations = page.inner_text("#equations")
    assert "∑" in equations and "exp" in equations and "ln" in equations
    assert str(spec["trees"]) in equations and str(training["rows"]) in plain(equations)
    assert page.locator("#equations .mf").count() >= 6 and page.locator("#equations .mb").count() >= 6  # fractions and sums are built, not typed
    # the measures: every term has a name and an explanation, and the values of the results
    terms = page.locator("#glossary .term")
    assert terms.count() == page.evaluate("Object.keys(MAGAZYN.GLOSSARY).length") >= 8
    for j in range(terms.count()):
        assert len(terms.nth(j).locator("h4").inner_text()) > 4 and len(terms.nth(j).locator(".text").inner_text()) > 80
    month, store = res["model"]["products"]["month"], res["scopes"]["store"]
    shown = _percents(page.locator("#glossary .term[data-term=r2] .here").inner_text())
    assert shown == pytest.approx([100 * v for v in (year["train_all"]["r2"], year["test"]["r2"], month["train_all"]["r2"], month["test"]["r2"],
                                                     store["fit"]["r2"], store["accuracy"]["test"]["r2"])], abs=0.051)
    note = _percents(page.locator("#glossary .term[data-term=r2] .note").inner_text())  # the room to explain, the error, the limit of hindsight
    assert note == pytest.approx([100 * v for v in (store["accuracy"]["test"]["spread"], store["accuracy"]["test"]["mape"],
                                                    res["model"]["shape"]["comparison"]["hindsight"]["r2"])], abs=0.051)
    against = _percents(page.locator("#glossary .term[data-term=r2base] .here").inner_text())
    assert against == pytest.approx([100 * year["comparable"]["r2_against_last_year"], 100 * month["comparable"]["r2_against_last_year"]], abs=0.051)
    # the links at the top lead to the sections of the page
    for target in page.eval_on_selector_all("#jumps button", "els => els.map(e => e.dataset.jump)"):
        assert page.locator(f"#{target}").count() == 1, target
    if lang == "en":
        assert not (POLISH_LETTERS & set(_prose(page, "#view")))
    text = page.inner_text("#view")
    assert not [w for w in BAD_WORDS if w in text]
    assert errors == []
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_shape_panel_compares_the_lines_and_tells_how_the_line_was_chosen(browser, app, lang):
    ctx, page, errors = _open(browser, app, lang=lang, view="future")
    res = app["results"]
    shape = res["model"]["shape"]
    c, ch, residual = shape["comparison"], shape["comparison"]["choice"], shape["residual"]
    page.locator("#view button.q").first.click()  # the "?" of the chart of the plan year
    page.wait_for_selector("#drawer.on")
    assert ("Trzy prognozy" if lang == "pl" else "Three forecasts") in page.inner_text("#drSub")
    # every line of the comparison with its error and its R2
    rows = page.locator("#lines tbody tr")
    order = ("model", "copy_plain", "copy", "season", "pair", "plan", "hindsight")
    assert rows.count() == len(order)
    for j, name in enumerate(order):
        cells = rows.nth(j).locator("td")
        assert _percents(cells.nth(1).inner_text()) == pytest.approx([c[name]["mape"] * 100], abs=0.0051), name
        assert _percents(cells.nth(2).inner_text()) == pytest.approx([c[name]["r2"] * 100], abs=0.051), name
    paragraphs = page.locator("#drBody > p").all_inner_texts()
    # how the make-up of the line was chosen: every number and every "rose" or "fell" follows from the results
    chosen = next(p for p in paragraphs if p.startswith("Jak wybrano" if lang == "pl" else "How the make-up"))
    pairs = [(ch["before"][key], ch["after"][key]) for key in ("chosen", "confirmed", "last")]
    assert _percents(chosen) == pytest.approx([100 * v for pair in pairs for v in pair], abs=0.051)
    rose, fell = ("wzrosło", "spadło") if lang == "pl" else ("rose", "fell")
    assert re.findall(f"{rose}|{fell}", chosen) == [rose if after > before else fell for before, after in pairs]
    folds = res["model"]["folds"]
    apart = folds[-1]["origin"] >= folds[ch["folds"] - 1]["origin"] + 52
    assert (("żadnego wspólnego tygodnia" if lang == "pl" else "shares no week") in chosen) == apart
    assert str(ch["folds"]) in chosen and str(len(folds) - ch["folds"]) in chosen
    # the limit: the season line of hindsight, and what is left once season and calendar are taken out
    limit = next(p for p in paragraphs if p.startswith("Granica" if lang == "pl" else "The limit"))
    assert _percents(limit) == pytest.approx([100 * c["hindsight"]["r2"], 100 * c["hindsight"]["mape"], 100 * residual["r2"]], abs=0.051)
    for lag in ("1", "52"):
        assert page.evaluate("x => MAGAZYN.F.dec(x, 2)", residual["autocorrelation"][lag]) in limit
    gone = abs(residual["autocorrelation"]["52"]) < 0.1
    assert (("nie da się przewidzieć" if lang == "pl" else "cannot be predicted") in limit) == gone
    # the equation of the plan line: three forecasts, a third each
    line = page.locator("#drBody .eq-step[data-eq=line]")
    assert line.locator(".eq > div").count() == 4 and line.locator(".where dt").count() == 4
    assert "1\n3" in line.locator(".eq > div").nth(3).inner_text() or "13" in line.locator(".eq > div").nth(3).inner_text().replace("\n", "")
    text = page.inner_text("#drawer")
    assert "Dynamic harmonic regression" in text and not [w for w in BAD_WORDS if w in text]
    if lang == "en":
        assert not (POLISH_LETTERS & set(_prose(page, "#drBody")))
    _close_drawer(page)
    # the same for the client, in plain words: three views, and what the tests said about their average
    page.locator("#view button.i").first.click()
    page.wait_for_selector("#drawer.on")
    told = page.inner_text("#drBody")
    alone = [c[name]["mape"] for name in ("copy", "season", "model")]
    better = c["plan"]["mape"] < min(alone)
    assert (("lepiej niż każde" if lang == "pl" else "better than each") in told) == better
    assert page.evaluate("x => MAGAZYN.F.pct(x, 1)", c["plan"]["mape"]) in told
    assert ("Typowy rok" if lang == "pl" else "The typical year") in told
    assert errors == []
    ctx.close()


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_accuracy_panel_reports_months_last_year_and_the_overlap_of_the_tests(browser, app, lang):
    ctx, page, errors = _open(browser, app, lang=lang, view="method")
    res = app["results"]
    year, month = res["model"]["products"]["year"], res["model"]["products"]["month"]
    store, folds = res["scopes"]["store"]["accuracy"], res["model"]["folds"]
    page.evaluate("MAGAZYN.METHOD.accuracy()")
    page.wait_for_selector("#drawer.on")
    rows = page.locator("#monthAccuracy tbody tr")
    want = [(month["train_all"]["r2"], month["train_all"]["wape"]), (month["train"]["r2"], month["train"]["wape"]), (month["test"]["r2"], month["test"]["wape"]),
            (month["comparable"]["model_r2"], month["comparable"]["model_wape"]), (month["comparable"]["last_year_r2"], month["comparable"]["last_year_wape"])]
    assert rows.count() == len(want)
    for j, (r2, wape) in enumerate(want):
        cells = rows.nth(j).locator("td")
        assert _percents(cells.nth(1).inner_text()) == pytest.approx([100 * r2], abs=0.051) and _percents(cells.nth(2).inner_text()) == pytest.approx([100 * wape], abs=0.051)
    paragraphs = page.locator("#drBody > p").all_inner_texts()
    plain = lambda text: text.replace("\u00a0", "").replace(",", "").replace(" ", "")  # noqa: E731 - numbers without separators
    # the yearly quantity against ordering as last year
    last = next(p for p in paragraphs if p.startswith("Wobec zamawiania" if lang == "pl" else "Against ordering"))
    cmp = year["comparable"]
    assert _percents(last) == pytest.approx([100 * cmp["model_r2"], 100 * cmp["last_year_r2"], 100 * abs(cmp["r2_against_last_year"])], abs=0.051)
    assert (("usuwa" if lang == "pl" else "removes") in last) == (cmp["r2_against_last_year"] >= 0) and str(cmp["n"]) in plain(last)
    # the months: the counts and the store's monthly error
    told = next(p for p in paragraphs if p.startswith("Miesiąc kalendarzowy" if lang == "pl" else "A calendar month"))
    assert str(month["test"]["n"]) in plain(told) and str(month["train_all"]["n"]) in plain(told)
    assert _percents(told) == pytest.approx([100 * abs(month["comparable"]["r2_against_last_year"]), 100 * month["store"]["mape"],
                                              100 * month["store"]["mape_range"][0], 100 * month["store"]["mape_range"][1]], abs=0.051)
    # weekly R2 of the store a year ahead, and why single departments are not judged by it
    weekly = next(p for p in paragraphs if p.startswith("R² tygodni sklepu" if lang == "pl" else "R² of the store"))
    depts = [res["scopes"][k]["accuracy"]["test"]["r2"] for k in res["data"]["dept_names"]]
    assert _percents(weekly)[:5] == pytest.approx([100 * store["train_all"]["r2"], 100 * store["train"]["r2"], 100 * store["test"]["r2"],
                                                   100 * store["test"]["r2_range"][0], 100 * store["test"]["r2_range"][1]], abs=0.051)
    assert _percents(weekly)[5:] == pytest.approx([100 * min(depts), 100 * max(depts)], abs=0.51)
    # the tested years overlap: the number of different weeks they cover
    covered = folds[-1]["origin"] + 52 - folds[0]["origin"]
    overlap = next(p for p in paragraphs if p.startswith("Testy nachodzą" if lang == "pl" else "The tests overlap"))
    assert covered < len(folds) * 52 and str(covered) in overlap and str(len(folds) * 52) in overlap
    # the measure "R2 against last year" is explained next to the ordinary one
    assert page.locator("#drBody .term[data-term=r2base] .eq").count() == 1
    text = page.inner_text("#drawer")
    assert "Campbell" in text and not [w for w in BAD_WORDS if w in text]
    if lang == "en":
        assert not (POLISH_LETTERS & set(_prose(page, "#drBody")))
    _close_drawer(page)
    # the rule of the plan says what the plan quantity is and is not
    page.evaluate("MAGAZYN.METHOD.planrule()")
    page.wait_for_selector("#drawer.on")
    rule = page.inner_text("#drBody")
    assert ("oczekiwana sprzedaż, a nie poziom zapasu" if lang == "pl" else "expected sales, not a stock level") in rule and "Silver" in rule
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_formula_language_builds_fractions_sums_and_scripts(browser, app):
    ctx, page, errors = _open(browser, app, view="method")
    html = lambda src: page.evaluate("src => MAGAZYN.tex(src).innerHTML", src)  # noqa: E731
    text = lambda src: page.evaluate("src => MAGAZYN.tex(src).textContent", src)  # noqa: E731
    assert html("x_i") == "<i>x</i><sub><i>i</i></sub>" and html("x^2") == '<i>x</i><sup><span class="mn">2</span></sup>'
    assert html("\\frac{a}{b}") == '<span class="mf"><span><i>a</i></span><span><i>b</i></span></span>'
    assert 'class="mb"' in html("\\sum_{t=1}^{52} y_t") and text("\\sum_{t=1}^{52} y_t") == "52∑t=1yt"
    assert 'class="big1"' in html("\\sum y") and 'class="mb"' not in html("\\sum y")  # a sum without limits stays in the line
    assert text("\\hat{y} \\tilde{y} \\hat{Y}") == "ŷỹŶ" and 'class="bar"' in html("\\bar{L}")
    assert text("\\alpha \\beta \\kappa \\lambda \\nu \\tau") == "αβκλντ"
    assert text("a - b") == "a−b" and 'class="mo"' in html("a - b") and 'class="mu"' in html("-b")  # a true minus; unary without the gaps
    assert text("0,05 B") == "0,05B" and html("1,5").count("mn") == 1  # a decimal comma stays inside its number
    assert text("\\text{gdy} x") == "gdyx" and 'class="mt"' in html("\\text{gdy}")
    assert text("\\exp F(x)") == "expF(x)" and 'class="mfn"' in html("\\ln y")
    for broken in ("\\unknown", "x_{i", "\\hat{q}", "a } b", "\\text x"):  # a broken formula fails loudly instead of reaching the reader
        with pytest.raises(Exception, match="formula"):
            page.evaluate("src => MAGAZYN.tex(src)", broken)
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_product_history_marks_periods_without_a_sale(browser, app):
    ctx, page, errors = _open(browser, app, view="products")
    P, res = app["results"]["products"], app["results"]
    T = res["data"]["n_weeks"]

    def empty_after_first(i: int) -> int:
        hist = P["history"][i]
        first = next((k for k, v in enumerate(hist) if v > 0), None)
        return 0 if first is None else sum(1 for v in hist[first:] if v == 0)

    planned = [i for i, s in enumerate(P["status"]) if s == 0]
    with_gap = next(i for i in planned if empty_after_first(i) > 0)
    without = next(i for i in planned if empty_after_first(i) == 0 and P["first_week"][i] > 0)
    from_start = next(i for i in planned if P["first_week"][i] == 0)
    for i in (with_gap, without, from_start):
        page.evaluate(f"MAGAZYN.openProduct({i})")
        page.wait_for_selector("#drBody .plot svg", state="attached")
        gaps = empty_after_first(i)
        hist = P["history"][i]
        assert page.locator("#drBody .plot rect.bar-none").count() == gaps  # a mark on the axis for every period without a sale
        sold = sum(1 for v in hist if v > 0)
        assert page.locator("#drBody .plot rect.bar-past").count() == len(hist) - gaps and sold + gaps <= len(hist)
        note = page.inner_text("#gaps")
        assert (str(gaps) in note) if gaps else ("bez przerw" in note)
        assert ("od początku danych" in note) == (P["first_week"][i] == 0)
        assert page.evaluate(f"MAGAZYN.productGaps({i}).empty") == gaps and P["first_week"][i] < T
        assert (page.locator("#drBody .legend i.none").count() == 1) == (gaps > 0)
        _close_drawer(page)
    assert errors == []
    ctx.close()


@pytest.mark.browser
def test_new_styles_do_not_leak_into_older_elements(browser, app):
    """Two class names were once reused by accident: the header lost its two lines and a legend mark slid down."""
    ctx, page, errors = _open(browser, app, view="method", width=1440)
    # the header: the name of the view above the name of the store
    title, store = page.locator("#top .where b").bounding_box(), page.locator("#top .where span").bounding_box()
    assert store["y"] >= title["y"] + title["height"] - 1 and abs(store["x"] - title["x"]) < 1
    assert page.evaluate("getComputedStyle(document.querySelector('#top .where')).display") == "block"
    # every mark of every legend sits on the middle of its line
    for view in ("method", "plan", "future"):
        _go(page, view)
        offsets = page.evaluate("""() => [...document.querySelectorAll('#view .legend span')].map(s => {
            const a = s.getBoundingClientRect(), b = s.querySelector('i').getBoundingClientRect();
            return Math.abs((a.top + a.height / 2) - (b.top + b.height / 2)); })""")
        assert offsets and max(offsets) <= 1.5, (view, offsets)
    # class names of the formula language and of the measures are not used anywhere outside them
    _go(page, "method")
    stray = page.evaluate("""() => [...document.querySelectorAll('.where')].filter(e => e.tagName !== 'DL' && !e.closest('#top')).length""")
    assert stray == 0
    assert errors == []
    ctx.close()


# ----------------------------------------------------------------------------- the purchase list in Excel
XL = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
MARKS = {"pl": {"less": "▼ zamów mniej", "more": "▲ zamów więcej", "same": "= bez zmian", "new": "● nowy"},
         "en": {"less": "▼ order less", "more": "▲ order more", "same": "= no change", "new": "● new"}}


def _workbook(path):
    """Read a workbook with the standard library only: sheets as {cell: (value, formula, style)}, and the fonts of the styles."""
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None and z.namelist()[0] == "[Content_Types].xml"
        parts = {name: ElementTree.fromstring(z.read(name)) for name in z.namelist()}  # every part is well-formed XML
    names = [sheet.get("name") for sheet in parts["xl/workbook.xml"].iter(XL + "sheet")]
    assert len(names) == len(set(names)) and all(0 < len(n) <= 31 and not set(n) & set("[]:*?/\\") for n in names)
    styles = parts["xl/styles.xml"]
    fonts = [{"bold": f.find(XL + "b") is not None, "color": f.find(XL + "color").get("rgb")} for f in styles.find(XL + "fonts")]
    xfs = [{"font": fonts[int(x.get("fontId"))], "format": int(x.get("numFmtId")), "fill": int(x.get("fillId"))} for x in styles.find(XL + "cellXfs")]
    sheets = {}
    for k, name in enumerate(names):
        root, cells = parts[f"xl/worksheets/sheet{k + 1}.xml"], {}
        for c in root.iter(XL + "c"):
            text, value, formula = c.find(f"{XL}is/{XL}t"), c.find(XL + "v"), c.find(XL + "f")
            got = text.text if text is not None else None if value is None else float(value.text)
            cells[c.get("r")] = (got, None if formula is None else formula.text, xfs[int(c.get("s"))])
        pane, filt = root.find(f"{XL}sheetViews/{XL}sheetView/{XL}pane"), root.find(XL + "autoFilter")
        sheets[name] = {"cells": cells, "frozen": None if pane is None else pane.get("topLeftCell"), "filter": None if filt is None else filt.get("ref")}
    return names, sheets


def _download(page, click, folder):
    with page.expect_download() as info:
        click()
    path = folder / info.value.suggested_filename
    info.value.save_as(path)
    return path


@pytest.mark.browser
@pytest.mark.parametrize("lang", ["pl", "en"])
def test_purchase_list_downloads_as_an_excel_workbook_that_matches_the_results(browser, app, lang, tmp_path):
    R = app["results"]
    P, months = R["products"], R["data"]["months"]
    ids = [i for i in range(len(P["id"])) if P["status"][i] != 2]
    ctx, page, errors = _open(browser, app, lang=lang, view="actions")
    # the table on the page: one row per month, and the totals of the plan
    rows = page.locator("#months tbody tr")
    assert rows.count() == len(months) and [rows.nth(m).get_attribute("data-month") for m in range(len(months))] == [m["key"] for m in months]
    for m in range(len(months)):
        cells = [_number(t) for t in rows.nth(m).locator("td").all_inner_texts()[1:5]]
        plan, last = sum(P["plan_months"][i][m] for i in ids), sum(P["last_months"][i][m] for i in ids)
        cost = sum(P["plan_months"][i][m] * round(P["price"][i] * 100) * 75 for i in ids) / 10000  # margin 25%
        assert cells[:3] == [plan, last, plan - last] and cells[3] == pytest.approx(cost, abs=0.51)
    foot = [_number(t) for t in page.locator("#months tfoot td").all_inner_texts()[1:3]]
    assert foot == [sum(P["plan"][i] for i in ids), sum(P["last_year"][i] for i in ids)] and foot[0] == R["totals"]["plan_units"]
    assert page.evaluate("getComputedStyle(document.querySelector('#months td.before')).color") != page.evaluate("getComputedStyle(document.querySelector('#months td.id')).color")

    # the workbook of the whole year
    path = _download(page, lambda: page.locator("#months").locator("xpath=ancestor::section").locator(".cta .btn.primary").click(), tmp_path)
    assert path.name == f"magazyn-{R['meta']['store']}-lista-zakupow.xlsx"
    names, sheets = _workbook(path)
    assert names[1:] == page.evaluate("MAGAZYN.MONTHS.map((_, m) => MAGAZYN.monthName(m))") and len(names) == len(months) + 1
    last_row = 5 + len(ids)
    grand = {"plan": 0, "last": 0, "cost": 0}
    for m, name in enumerate(names[1:]):
        sheet, cells = sheets[name], sheets[name]["cells"]
        assert sheet["frozen"] == "A6" and sheet["filter"] == f"A5:H{last_row}"
        total = {"plan": 0, "last": 0, "cost": 0}
        for row, i in enumerate(ids, start=6):
            plan, last = P["plan_months"][i][m], P["last_months"][i][m]
            mark = "new" if P["status"][i] == 1 else ("less", "same", "more")[(P["plan"][i] > P["last_year"][i]) - (P["plan"][i] < P["last_year"][i]) + 1]
            cost = plan * round(P["price"][i] * 100) * 7500  # millionths of a dollar at a margin of 25%
            got = [cells[f"{col}{row}"][0] for col in "BCDEFGH"]
            assert got[:6] == [P["id"][i], MARKS[lang][mark], plan, last, plan - last, P["price"][i]] and got[6] == pytest.approx(cost / 1e6, abs=1e-9)
            total = {"plan": total["plan"] + plan, "last": total["last"] + last, "cost": total["cost"] + cost}
        # the year earlier is grey and not bold, the quantity to order is bold, both as whole numbers with thousands separators
        before, order = cells["E6"][2], cells["D6"][2]
        assert before["font"] == {"bold": False, "color": "FF8891A3"} and order["font"]["bold"] and before["format"] == order["format"] == 3
        assert order["font"]["color"] != before["font"]["color"]
        # the total above the table follows the filter, and the value stored with the formula is the sum of the rows
        for col, key in (("D", "plan"), ("E", "last"), ("H", "cost")):
            value, formula, _ = cells[f"{col}3"]
            assert formula == f"SUBTOTAL(109,{col}6:{col}{last_row})"
            assert value == pytest.approx(total[key] / (1e6 if key == "cost" else 1), abs=1e-6)
        assert cells["F3"][0] == total["plan"] - total["last"]
        grand = {k: grand[k] + total[k] for k in grand}
    # the summary: one row per month, formulas over the month's sheet, and the year
    summary = sheets[names[0]]["cells"]
    for m, name in enumerate(names[1:]):
        quoted = "'" + name + "'"
        assert summary[f"A{5 + m}"][0] == name and summary[f"C{5 + m}"][1] == f"SUM({quoted}!D6:D{last_row})"
        assert summary[f"C{5 + m}"][0] == sheets[name]["cells"]["D3"][0] and summary[f"D{5 + m}"][0] == sheets[name]["cells"]["E3"][0]
    end = 5 + len(months)
    assert [summary[f"{col}{end}"][0] for col in "CDE"] == [grand["plan"], grand["last"], grand["plan"] - grand["last"]]
    assert grand["plan"] == R["totals"]["plan_units"] and summary[f"F{end}"][0] == pytest.approx(grand["cost"] / 1e6, abs=1e-6)
    assert summary[f"F{end}"][0] == pytest.approx(R["totals"]["plan_value"] * 0.75, abs=0.01)  # the plan at shelf prices x (1 - margin)

    # one month alone, and the cost at another margin
    page.evaluate("MAGAZYN.setMargin(0.4)")
    page.wait_for_selector("#months tbody tr")
    path = _download(page, lambda: page.locator(f'#months tbody tr[data-month="{months[1]["key"]}"] .btn').click(), tmp_path)
    assert path.name == f"magazyn-{R['meta']['store']}-lista-zakupow-{months[1]['key']}.xlsx"
    names, sheets = _workbook(path)
    assert len(names) == 1
    cells = sheets[names[0]]["cells"]
    i = ids[0]
    assert cells["D6"][0] == P["plan_months"][i][1] and cells["H6"][0] == pytest.approx(P["plan_months"][i][1] * P["price"][i] * 0.6, abs=1e-6)
    assert not errors, errors
    ctx.close()


@pytest.mark.browser
def test_purchase_list_is_offered_among_the_downloads_and_explained(browser, app, tmp_path):
    ctx, page, errors = _open(browser, app, lang="en", view="actions")
    closed = "!document.querySelector('#drawer').classList.contains('on')"
    section = page.locator("#months").locator("xpath=ancestor::section")
    for button, words in ((".i", ("every month", "The marking")), (".q", ("whole units", "Saturday to Friday", "product-months", "before rounding"))):
        section.locator(f"header .help {button}").click()
        page.wait_for_selector("#drawer.on")
        text = page.locator("#drawer").inner_text()
        assert all(word in text for word in words) and not any(bad in text for bad in BAD_WORDS)
        page.keyboard.press("Escape")
        page.wait_for_function(closed)
    # the same workbook from the panel "Download the plan"
    page.locator("#downloads").click()
    page.wait_for_selector("#drawer.on")
    item = page.locator("#drawer .pick", has_text="Purchase list month by month")
    assert item.count() == 1 and item.locator(".btn").inner_text().strip() == "Excel"
    path = _download(page, item.locator(".btn").click, tmp_path)
    names, _ = _workbook(path)
    assert path.suffix == ".xlsx" and names[0] == "Summary" and len(names) == len(app["results"]["data"]["months"]) + 1
    assert not errors, errors
    ctx.close()
