# Magazyn: working notes for Claude Code

An order plan for the next 52 weeks of a Walmart store (M5 data, store CA_1),
delivered as one self-contained app in Polish and English (`docs/index.html`):
what to order less of and more of than last year, what it is worth, the plan
year week by week, product segments, the model on the whole past, the
back-test, the model's equations and every measure explained. Every number has an
"i" (what it means for the client, with the products behind it) and a "?" (how
it was computed, with sources). A second page, the workbench
(`docs/pracownia.html`), is for the person who calibrates the model: the
calibration that feeds the client app, every measured approach next to it
(algorithm, groups of variables, make-up of the weekly line), and the settings
of a new run, which is started on GitHub and takes effect after approval. The
repository also holds the technical analysis that came first (rolling-origin
model comparison, safety stocks, service-level solver, retraining study,
stock-outs).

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
uv run magazyn calibrate --set "learner=...;groups=...;line=..."        # one calibration -> results/_candidate with its record (boosted trees about 12 minutes, the regression 4)
uv run python checks/verify_plan.py <M5> results/_candidate --cache results/cache --record results/_candidate/record.json   # reproduce it and stamp the record
uv run magazyn compare                                                  # the candidate next to the calibration in use (the text of a proposal)
uv run magazyn keep                                                     # file the stamped record in results/calibrations (measured only), or
uv run magazyn promote                                                  # the verified candidate becomes the client app's input
uv run magazyn workbench                                                # docs/pracownia.html from the stamped records
uv run python checks/verify_workbench.py docs/pracownia.html results    # the workbench in a real browser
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

## Rules of the workbench and of calibrations

- A calibration is three choices: the algorithm (`ModelConfig.learner`, one of
  `yearmodel.LEARNERS`), the groups of variables it may use
  (`ModelConfig.groups`, from `yearmodel.GROUPS`) and the forecasts the weekly
  line is the mean of (`PlanConfig.members`). `planrun.settings_code` writes
  them as one line, `parse_settings` reads it back and refuses anything else.
  The defaults are the published plan.
- `yearmodel.cache_identity` leaves a choice at its default out of the cache
  key, so forecasts cached before the choice existed stay valid. Do not
  rename, reorder or re-type the older fields of `ModelConfig`.
- Every algorithm trains on the same rows (`training_set` is seeded by the
  cutoff) and is tested from the same origins. A group left out is never shown
  to the algorithm (`fit` cuts the columns, `raw_predict` cuts them again).
- The Poisson regression (`PoissonGLM`) learns its preprocessing from the
  training rows only, and a fit that warns is an error. Its ridge penalty and
  its tail are fixed constants; do not tune them on the tests.
- A record is an extract of one calibration's `plan.json`
  (`workbench.calibration_record`). It waits in `results/_candidate/record.json`
  until `checks/verify_plan.py --record` has stamped it; `keep` or `promote`
  then file it as `results/calibrations/<id>.json`. Never edit a record by
  hand. The record of the calibration in use belongs to the run that wrote
  `results/plan.json`: `keep` leaves it alone, only `promote` replaces it.
- Only a calibration the client app can describe may become its input
  (`planrun.publishable`): today boosted trees with a Poisson loss and the line
  of all three forecasts, with any groups of variables. Before another
  algorithm or line is allowed there, the client app needs its own words and
  equations for it (`EQS`, the model card, every sentence that says "three
  forecasts"), with tests. What the client app says about variables is built
  from `model.feature_groups`; keep it that way.
- Approaches are chosen on the tests of the choice (the older half) and the
  later half only reports. The table of the workbench is sorted by the tests of
  the choice by default, and bold marks the best on those tests; do not point
  at the later tests as a criterion.
- The workbench computes nothing and holds no token. A run is started on
  GitHub (`.github/workflows/recalibrate.yml`, by hand) and files its result as
  a branch with a pull request; merging is the approval. Do not let a workflow
  push to `main` or publish without that step.
- A source the workbench shares with the client app is written the same way in
  both (`tests/test_workbench.py`); a new source is checked against the
  publisher's page first.

## Layout

```
src/magazyn/
  events.py      events by rule (validated against the M5 calendar), SNAP days, closures, weekly calendar
  climate.py     day length and extraterrestrial radiation (FAO-56), seasonal position
  yearmodel.py   FeatureBuilder (rows per product, origin, horizon), GROUPS, LEARNERS, ModelConfig, cache_identity,
                 PoissonGLM, training_set, estimator, fit, raw_predict, predict
  yearshape.py   calendar_design, fit_calendar (ridge), calendar_change, season_profile, department_changes,
                 shape_year (the mean of the forecasts a department has), residual_memory
  orderplan.py   plan_quantity, DemandSpread, expected_effect, realised_effect, money, month_table, allocate
  segments.py    abc_classes, adi_cv2, demand_pattern
  planrun.py     PlanConfig, settings_code, parse_settings, calibration_id, publishable, prepare, forecasts (cached), guard,
                 shape, shape_comparison (lines, choice, hindsight), fit_block, accuracy (year, month, week), training_facts,
                 model_spec, segments, fold_money, assemble, run_plan
  workbench.py   calibration_record, calibrate, comparison, keep, promote, workbench_data, render_workbench (-> docs/pracownia.html)
  planapp.py     plan.json -> docs/index.html
  templates/app.html       markup and styles
  templates/app.i18n.js    names in both languages
  templates/app.core.js    data, formats, money, calendar reasons, CSV, charts, drawer, tex() for equations
  templates/app.xlsx.js    the purchase list by month as an Excel workbook: SpreadsheetML parts and the zip
                           container written in the browser, no library
  templates/app.views.js   sources, the model in equations (EQS), the measures (GLOSSARY), "i" and "?" panels,
                           the six views, shell, routing, language
  templates/workbench.html markup of the workbench; its styles are those of app.html, taken at build time, plus its own
  templates/workbench.js   the workbench: names of the choices, sources, the four views (selected now, approaches,
                           new run, how it works), the settings of a run, shell, routing, language
  data.py        M5 files -> weekly panel (only full Walmart weeks)
  pipeline.py, forecast.py, metrics.py, inventory.py, optimize.py, bootstrap.py,
  study.py, stockouts.py, report.py, templates/dashboard.html   the technical analysis
  cli.py         magazyn plan | app | calibrate | compare | keep | promote | workbench | run | study | stockouts | report | check
checks/          verify_plan.py, verify_app.py, verify_workbench.py, approaches.py (the README tables from the records),
                 sample_size.py, alternatives.py, verify_headline.py
.github/workflows/tests.yml         the test suite on every push, on Python 3.11, 3.12 and 3.13
.github/workflows/recalibrate.yml   one recalibration, started by hand: data from Zenodo, the calibration, the checks, a proposal
results/calibrations/               the stamped records of the measured calibrations (results/_candidate is not kept)
tests/           test_events, test_climate, test_yearmodel, test_yearshape, test_orderplan, test_segments (local);
                 test_planrun, test_planapp, test_workbench (global); tests of the technical analysis
```

## Conventions

- Code, comments and README in English; the app in Polish and English, written
  for a client: plain words, no statistical terms outside "?".
- Arrays are `(n_products, n_weeks)`. An origin `o` is the number of known
  weeks; week columns are 0-based, so the first forecast week is column `o`.
- The forecast cache (`results/cache/plan_*.npz`) holds the model's raw
  forecasts only, one file per model; `plan.json` names its file
  (`meta.forecasts`). Its key depends on the data and on `ModelConfig`
  (algorithm and groups of variables included), the number of tests and their
  spacing; the bound on forecasts, the weekly shape (the make-up of the line
  included), the plan rule and the margin are applied after it, so changing
  them never retrains the model. A cache written before the plans of the early years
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
