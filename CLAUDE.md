# Magazyn: working notes for Claude Code

An order plan for the next 52 weeks of a Walmart store (M5 data, store CA_1),
delivered as one self-contained app in Polish and English (`docs/index.html`):
what to order less of and more of than last year, what it is worth, the plan
year week by week, product segments, the model on the whole past, the
back-test, the model's equations and every measure explained. Every number has an
"i" (what it means for the client, with the products behind it) and a "?" (how
it was computed, with sources). The repository also holds the technical
analysis that came first (rolling-origin model comparison, safety stocks,
service-level solver, retraining study, stock-outs).

## Commands

```bash
uv sync                          # install (Python 3.11 to 3.13)
uv run pytest                    # local and global tests on synthetic sales, about 5 minutes
uv run magazyn plan --open       # the plan for store CA_1 -> results/plan.json, docs/index.html (first run about 25 minutes)
uv run magazyn app               # rebuild the app from results/plan.json only
uv run python checks/verify_plan.py <M5 folder or zip> results          # second implementation of the numbers
uv run python checks/verify_app.py docs/index.html results/plan.json    # the app in a real browser
uv run python checks/sample_size.py <M5 folder or zip> results          # stress test of the model, about 15 minutes
uv run python checks/alternatives.py <M5 folder or zip> results         # what else was tried on the tests of the choice, a minute
uv run magazyn run | study | stockouts | report                         # the technical analysis -> docs/analiza.html
```

## Rules that keep the numbers honest

Read `TESTING.md` first; these are the points that are easiest to break.

- Every figure in the app comes from `results/plan.json`. The scripts only add
  up published per-product values and multiply units by price and margin.
  Totals in `plan.json` are built from the same published values, so the two
  agree to the cent. Text that states an outcome is generated from the data.
- No look-ahead: a forecast made at an origin uses nothing from the origin on.
  `tests/test_yearmodel.py` holds three leakage tests, `tests/test_planrun.py`
  a fourth for the weekly shape (calendar effects of a test come from the
  weeks before its origin). Keep them passing.
- The plan year is not in the data. Three things are measured and never mixed:
  fit (the final model one week ahead on the weeks it learned from: the line
  over the past, `scopes.*.fit`), training (the final model a year ahead from
  every origin of the past 13 weeks apart: `train_all`; the fold origins alone
  are `train`) and test (rolling origin, a separate model, 52 weeks it has not
  seen). Never present a fit or training number as a test.
- The final model learns from every week of the data. Say so wherever training
  is described, with the counts of `model.training` (rows, rows possible).
- Everything the app says about the model (library, version, estimator, loss,
  settings) comes from `model.spec`, which `planrun.model_spec` reads back from
  scikit-learn. Do not type such facts into the page.
- A weekly forecast is bounded by `forecast_cap` (3) times the product's
  highest week before the origin (`planrun.guard`, after the cache, before the
  shape). The bound is not tuned; `checks/sample_size.py` shows why it exists.
  Its counts are in `model.guard` and are shown with the model's equation.
- R2 is reported for the yearly and the monthly quantity per product (the
  plan and the purchase list), with training and test side by side, and for
  the store's weeks within a year. The weekly R2 a year ahead is about 0.38
  (`scopes.store.accuracy.test.r2`) and is always shown with its limit: the
  season line of hindsight (`model.shape.comparison.hindsight`, 0.53), which
  reads the tested year and is never a forecast. Weekly R2 inside single
  departments is given as a range with the reason it says little there. The
  R2 of the store's monthly totals is not reported: it is carried by the
  lengths of the months.
- The plan line of a department is the mean of the forecasts it has
  (`yearshape.MEMBERS`: the model's curve, last year's weeks on the new
  calendar, the season line), with equal weights. No weight is fitted and no
  forecast is dropped because a table says so.
- A change of method is chosen on the older half of the test folds and
  reported on the later half (`model.shape.comparison.choice`); the last fold
  is given on its own. Do not tune anything on the later folds. What was tried
  and not taken stays on record: `checks/alternatives.py` and the README,
  including the variants that scored higher.
- A sentence of the app that states an outcome ("rose", "fell", "better than
  each", "removes") is chosen by the numbers, never typed (`r2Moved`,
  `lineErrorsText`, `againstText`, `choiceText`, `limitText` in
  `app.views.js`).
- Money is an expected value over the demand spread seen in the tests, never
  "forecast = truth". The other side of each number is shown with it, and the
  check on the tested years (`money_check`) is shown as it came out.
- The plan by month is computed in Python (`orderplan.month_table`,
  `allocate`): whole units per calendar month that add up to the yearly plan,
  from the published weekly values, in whole-number arithmetic so that anyone
  can reproduce it. The app and the Excel workbook (`app.xlsx.js`) only add up
  `plan_months` and `last_months`; costs are kept in whole millionths of a
  dollar, so rows and totals are exact.
- After any change to the pipeline run `checks/verify_plan.py` and
  `checks/verify_app.py`; both must pass before a result is published.
- Published results come from the real M5 files only. The fixture in
  `tests/fixture_m5.py` is synthetic (with the real M5 calendar).
- A measure that cannot be computed is `null` in the results and a dash in the
  app; never `NaN`, `inf` or a made-up zero.
- "i" is for the client: what it means, which products, with a download. "?"
  is for the method: formulas, tests, sources. Keep them apart.
- Equations are written in the small formula language of `tex()` in
  `app.core.js` (a subset of TeX rendered as plain HTML, no library). Every
  equation in `EQS` (`app.views.js`) must match the code it describes; when
  the code changes, the equation changes with it. A formula `tex()` cannot
  read throws, and the browser tests fail.
- No line of a chart may be broken. A value that does not exist is not drawn
  as a hole: it is explained (the first weeks before the model's first
  forecast, a period without a sale).
- No banners and no warnings in the app.
- Every source in `REFS` (`app.views.js`) must be cited and every citation
  must resolve (`tests/test_planapp.py`). Do not add a reference that has not
  been checked against the publisher's page.
- Both languages always. Every text goes through `L(polish, english)`; names
  live in `app.i18n.js` as `[Polish, English]` pairs. The browser tests fail
  when a Polish letter shows up in the English version.
- The app runs on Walmart's public data and is not a Walmart product: no
  Walmart logo, colours or wording that would suggest otherwise.
- Run one heavy job at a time: two gradient-boosting runs on the same cores
  slow each other down far more than twofold.

## Layout

```
src/magazyn/
  events.py      events by rule (validated against the M5 calendar), SNAP days, closures, weekly calendar
  climate.py     day length and extraterrestrial radiation (FAO-56), seasonal position
  yearmodel.py   FeatureBuilder (rows per product, origin, horizon), training_set, fit, predict
  yearshape.py   calendar_design, fit_calendar (ridge), calendar_change, season_profile, department_changes,
                 shape_year (the mean of the forecasts a department has), residual_memory
  orderplan.py   plan_quantity, DemandSpread, expected_effect, realised_effect, money, month_table, allocate
  segments.py    abc_classes, adi_cv2, demand_pattern
  planrun.py     PlanConfig, prepare, forecasts (cached), guard, shape, shape_comparison (lines, choice, hindsight),
                 fit_block, accuracy (year, month, week), training_facts, model_spec, segments, fold_money, assemble, run_plan
  planapp.py     plan.json -> docs/index.html
  templates/app.html       markup and styles
  templates/app.i18n.js    names in both languages
  templates/app.core.js    data, formats, money, calendar reasons, CSV, charts, drawer, tex() for equations
  templates/app.xlsx.js    the purchase list by month as an Excel workbook: SpreadsheetML parts and the zip
                           container written in the browser, no library
  templates/app.views.js   sources, the model in equations (EQS), the measures (GLOSSARY), "i" and "?" panels,
                           the six views, shell, routing, language
  data.py        M5 files -> weekly panel (only full Walmart weeks)
  pipeline.py, forecast.py, metrics.py, inventory.py, optimize.py, bootstrap.py,
  study.py, stockouts.py, report.py, templates/dashboard.html   the technical analysis
  cli.py         magazyn plan | app | run | study | stockouts | report | check
checks/          verify_plan.py, verify_app.py, sample_size.py, alternatives.py, verify_headline.py
.github/workflows/tests.yml    the test suite on every push, on Python 3.11, 3.12 and 3.13
tests/           test_events, test_climate, test_yearmodel, test_yearshape, test_orderplan, test_segments (local);
                 test_planrun, test_planapp (global); tests of the technical analysis
```

## Conventions

- Code, comments and README in English; the app in Polish and English, written
  for a client: plain words, no statistical terms outside "?".
- Arrays are `(n_products, n_weeks)`. An origin `o` is the number of known
  weeks; week columns are 0-based, so the first forecast week is column `o`.
- The forecast cache (`results/cache/plan_*.npz`) holds the model's raw
  forecasts only. Its key depends on the data and on `ModelConfig`, the number
  of tests and their spacing; the bound on forecasts, the weekly shape, the
  plan rule and the margin are applied after it, so changing them never
  retrains the model. A cache written before the plans of the early years
  existed is completed by one more fit of the final model, which must
  reproduce the cached plan exactly.
- Plan settings live in `PlanConfig` and `ModelConfig`; the technical analysis
  keeps its own in `config.py`.
- Dependencies: numpy, pandas, scipy, scikit-learn, convertdate (Hebrew and
  Islamic calendars), statsforecast and mlforecast (technical analysis only).
  LightGBM is avoided on purpose: its macOS wheel needs a separate OpenMP
  install. scikit-learn's histogram gradient boosting cannot bin a column
  without a single value; `yearmodel.fit` turns such a column into a constant.
- The app must open from disk with a double click: no CDN, no network request.
  The typeface (Instrument Sans, OFL) is embedded.
- Never pass `null` or `false` to `replaceChildren`: it prints the word. Use
  `fill(el, ...)` from `app.core.js`.
- Colours of the app carry meaning: teal = order less, orange = order more,
  blue = the plan and the future, dark = the past (also the "typical year",
  the season line, which comes from the whole past). Both palettes pass the
  dataviz validator (light `#1f6fd6,#e0621b,#0c8f7f`, dark
  `#3f8ae6,#e8742f,#1aa594`).
