# Testing rules

The app shows money. A wrong number is worse than no number, so every number
has to survive three independent looks before it is published: local tests,
global tests, and a second implementation on the real data.

## The rules

1. **One source for every number.** Results are computed in Python and written
   to `results/plan.json`. The app formats them; the only arithmetic it does is
   adding up published per-product values and multiplying units by price and
   margin. A browser test compares what the page shows with the file.
2. **No look-ahead.** A forecast made at an origin may use nothing from the
   origin on. This is tested five ways: features are identical when all later
   data are changed, training rows are identical when the test weeks are
   poisoned, a test's forecast is identical when later data are erased, the
   weekly shape of a test (calendar effects, last year's weeks, the season
   line and every line built from them) is identical when its own test year
   is rewritten, and so is the bound on its forecasts. One line reads the
   tested year on purpose: the season line of hindsight, which marks the limit
   and is used by no forecast; the same test shows that it does change.
3. **Hand-computed expectations.** Each formula has a test with numbers small
   enough to check on paper (plan rule, units gained, stock avoided, R2, MAPE,
   ABC classes and demand patterns, the plan line of a two-product department
   with three forecasts and with two, R2 against a reference forecast).
4. **Known answers from outside the project.** Easter and holiday dates from
   public calendars, the worked examples of FAO-56 for day length and solar
   radiation, and the real M5 calendar: the event rules must reproduce it.
5. **Totals follow from parts.** Totals equal the sum over products,
   departments and segments add up to the store, products add up to the plan
   line of their department, weekly forecasts add up to yearly ones, the year
   of a department keeps the model's total, units are conserved (what is not
   ordered is either not sold or not left over).
6. **Undefined is shown as undefined.** A measure that cannot be computed
   (MAPE of a series with no sales, R2 of a constant) is `null` in the results
   and a dash in the app, never `NaN`, `inf` or zero.
7. **The app is tested in a real browser, in both languages.** Zero console
   errors and warnings, no `undefined`/`NaN`/`null`/`false` in any text, no
   Polish letter in the English version, no sideways scrolling at 390, 768 and
   1280 px, both colour schemes, every "i" and "?" opens with content, every
   download holds exactly the rows the page lists, the header names the store
   and both periods on every view, no line of a chart is broken, and no
   equation shows a trace of the formula language it was written in.
8. **Synthetic data never reaches a result.** Tests run on a synthetic sales
   file (with the real M5 calendar). Published numbers come from the real M5
   files only.
9. **A failing test blocks delivery.** The fix goes into the code, not into
   the test, unless the test itself is shown to be wrong; then the reason is
   written into the test.
10. **Every bug becomes a test.** When a check outside the suite finds a
    defect, a test that would have caught it is added with the fix.
11. **Fit, training and test are never mixed.** Fit: the final model one week
    ahead on the weeks it learned from. Training: the final model a year ahead
    on years it has seen (every origin of the past, 13 weeks apart). Test: a
    separate model a year ahead on a year it has not seen. Each number in the
    app carries its name; a training or fit number is never shown as a test.
12. **The model is described from the results, not from memory.** Library,
    version, estimator, loss, settings and the count of training rows are
    written into `plan.json` by the code that fits the model; the app prints
    them from there, and a test compares them with scikit-learn itself.
13. **A change of method is chosen on the older tests and reported on the
    later ones.** The older half of the test folds decides
    (`model.shape.comparison.choice`); the later half takes no part and shows
    what the choice is worth; the last test, which shares no week with the
    tests of the choice, is given on its own. Variants that were tried and not
    taken are kept with their numbers (`checks/alternatives.py`), including
    those that scored higher.
14. **A sentence that states an outcome is built from the numbers.** "Rose",
    "fell", "better than each" and "removes" are chosen by the data in
    `plan.json`; a browser test checks the words against the numbers in both
    languages.

## Local tests (one module each)

| File | What it pins down |
|---|---|
| `tests/test_events.py` | Easter and holiday rules against public dates; all 155 rule-based events of the real M5 calendar (154 to the day, 155 to the week); SNAP rule for three states; weekly calendar of history and plan year |
| `tests/test_climate.py` | FAO-56 examples 8 and 9; day-length geometry (equinox, equator, hemispheres) |
| `tests/test_yearmodel.py` | feature shapes and targets; eligibility; no look-ahead in features, training rows and test forecasts; reproducible fit |
| `tests/test_yearshape.py` | the calendar regression recovers effects planted in a synthetic series on the real calendar; it reads nothing from the future; the calendar change is exactly 1 where the calendar repeats and moves the Christmas closure by one week in 2016; the season line follows the planted season and calendar; the plan line is the mean of the forecasts a department has (three, two or the model alone) and every line keeps the model's yearly total; products add up to the plan line; a two-product case by hand; what the regression leaves is told apart by week and by year, with gaps in the series |
| `tests/test_orderplan.py` | plan rule and tolerance; realised and expected effects by hand; conservation of units; bands and quantiles of the demand spread; the 80% range holds 80%; the months of the plan year and the days of every week in them; the division of a yearly quantity over months in whole units, by hand, with ties and without a weekly shape |
| `tests/test_data.py`, `test_segments.py`, `test_metrics.py`, `test_inventory.py`, `test_optimize.py`, `test_bootstrap.py`, `test_forecast.py`, `test_study.py`, `test_stockouts.py` | segments and the modules of the technical analysis |

## Global tests (the whole chain)

| File | What it pins down |
|---|---|
| `tests/test_planrun.py` | the plan pipeline end to end on the fixture: complete and finite results, statuses, totals from parts for the store, every department and every segment, the plan rule replayed from the published forecast, scopes add up, the band, the back-test windows, the shape applied the same way to tests, training and plan, no look-ahead in the shape or in any line it is built from; the lines of the weekly shape compared on the tests (each forecast alone, the mean of two, the mean of three, hindsight), the choice on the older half of the tests, what season and calendar leave unexplained; the accuracy by calendar month and the R2 against ordering as last year, recomputed in the test; the bound on forecasts (a runaway forecast is brought down, nothing else is touched, nothing after the origin is read) and its report; the fit of the final model over the whole past, like with like, for the store and every department; training on every year of the past; the count of training rows against the rows the model was really fitted on; the model described as scikit-learn builds it; the calendar of the plan year, the money check; the cache reproduces the run, does not depend on the shape, the bound or the plan rule, and a cache of an earlier version is completed or, when it cannot be reproduced, recomputed; the plan by month rebuilt from the published weekly values with plain whole-number arithmetic, and `plan_months.csv` |
| `tests/test_planapp.py` | the page is self-contained and cannot be broken by its data; sources and citations match; every event and department has a name in both languages; in a browser: tiles equal the results in both languages, the margin slider rescales the money and travels across views, the header names the store and both periods on every view, the language switch translates every view and panel and is remembered, lists and downloads hold the right products with the right separators, every "?" and "i" has content, charts show the past with the model's line and the future week by week without a break, the back-test runs through its years on one axis, the method view names the model from the results and shows eight equations and every measure in both languages, the table of accuracy gives training and test for the year, the month and the store's weeks, the panel of the weekly shape compares its lines and tells how the line was chosen (numbers and words against the results), the panel of accuracy reports the months, ordering as last year and the overlap of the tests, the formula language builds fractions, sums and scripts and fails loudly on a broken formula, a product's history marks every period without a sale, the segment matrix and its lists, filters, sorting and exports, no layout or console errors; the purchase list: the table of the months, and the Excel workbook downloaded in both languages and read back cell by cell (quantities, markings, the year earlier in grey, formulas and their stored values, the summary, another margin) |
| `tests/test_pipeline.py`, `tests/test_cli.py` | the technical analysis and the command line end to end |

The browser tests need the `playwright` package and Chrome or Chromium; they
are skipped, with the reason, where no browser is available.

## Acceptance on the real data

```bash
uv run pytest                                           # local and global tests
uv run magazyn plan                                     # the real run
uv run python checks/verify_plan.py <M5 folder> results # second implementation
uv run python checks/verify_app.py docs/index.html results/plan.json   # the built app in a browser
uv run python checks/sample_size.py <M5 folder> results # stress test of the model (about 15 minutes)
uv run python checks/alternatives.py <M5 folder> results # what else was tried on the tests of the choice (a minute)
```

`checks/verify_plan.py` imports nothing from the package. From the raw CSV
files and the cached model forecasts it rebuilds, in its own code, the weekly
sales and prices, the list of planned products, the calendar of all 329 weeks
against the calendar file, the calendar regression of every department, the
bound on weekly forecasts, the calendar change, the three forecasts of the
weekly shape (the model's curve, last year on the new calendar, the season
line), the plan line and the weekly plan of every product, every line of the
shape on the store's tested weeks with the choice and the limit of hindsight,
what season and calendar leave unexplained, the plan rule, the plan by month,
the segments, the spread of demand, the money for the store, every department
and every segment, the accuracy of every test by year, by calendar month and
by week, also against ordering as last year, the training accuracy on every
year of the past, the band, the back-test, the fit of the final model over
the whole past for the store and every department, the count of training rows
and the money check, and compares each of 217 numbers and arrays with
`plan.json`. It must end with `ALL CHECKS PASSED`.

`checks/verify_app.py` opens the built page in Chrome in both languages and
compares what the screen shows with `plan.json`: tiles at three margins,
lists and downloaded files, departments, segments, changed weeks, SNAP
effects, product panels with their periods without a sale, the lines of every
chart (one point per week, no break, the plan continuing where the past
ends), the fit and its numbers for every scope, the model's description, the
eight equations, the measures, the accuracy table, the lines of the weekly
shape with the sentences on the choice and the limit, the three forecasts
drawn behind the plan line, the accuracy of the months, the table of the
months and every cell of the Excel purchase list in both languages, every "i"
and "?", four widths and both themes: more than 900 checks. It must end with
`APP CHECKS PASSED`.

`checks/sample_size.py` is a stress test, not a comparison: it refits the last
test with half, the same and twice the training sample and writes what came
out to `results/sample_size.json`. Its run with the pipeline's own sample must
reproduce the cached forecasts exactly.

`checks/alternatives.py` keeps the record of what was tried when the weekly
shape was changed: on the tests of the choice only, the yearly quantity from
the model, from last year, from a second model trained on yearly totals and
from their averages, and the weekly line from every combination of its three
forecasts, from older years and with 2 to 12 harmonics. It writes
`results/alternatives.json` and must reproduce the two lines that `plan.json`
reports as well.

What neither can rebuild is the model itself; the model is covered by rule 2,
by the reproducibility test (a second fit returns the same forecasts to the
last digit, which the stress test confirms on the real data) and by the bound
on its forecasts.

## Bugs the tests have caught

| Found by | Defect | Fix |
|---|---|---|
| `test_yearmodel.py` (fold on a short history) | scikit-learn cannot bin a variable without a single value, which happens when nothing lies two years back | such a column becomes a constant before fitting |
| `test_planrun.py` (small departments) | MAPE divided by a week with no sales and wrote `inf` | measures are `null` when undefined; the app shows a dash |
| browser check of a product panel | an empty slot was rendered as the word "null" | empty slots are dropped; the browser test now opens product panels |
| `checks/verify_plan.py`, first run | the check re-read the compressed cache on every access and never finished | arrays are read once |
| browser test of the lists | `replaceChildren` printed a missing "show more" button as the word "null", and a missing legend entry as "false" | one helper, `fill()`, drops missing pieces; "false" joined the list of words no text may contain |
| screenshot review of the plan year | month labels overlapped at the start of the axis; titles of the future did not fit a narrow field | labels are measured and skipped when they would collide; titles take the longest text that fits |
| review of the yearly money check | in the tested years the plan cut unsold stock by 27% but lost 9% more sales than ordering as last year | not hidden: the check shows all four amounts as realised, and every "order less" advice names its risk |
| `checks/sample_size.py` (the last test refitted with twice the training sample) | one product with almost no sales in its last year was forecast at 754,834 units against 960 sold: a level close to zero times a multiplier of tens of thousands; the same pattern, milder, sat in two of the eight tests | a weekly forecast may not exceed three times the product's highest week so far (`PlanConfig.forecast_cap`); a test plants such a forecast and checks the bound, and the app reports how many forecasts it changed |
| review of the app by its user | the model was drawn only on the last two years, so the past looked unused for learning; the back-test chart had a gap between its two years; a product's history showed holes | the final model's fitted values are drawn over the whole past and training is reported on every year of it; the tested years share one unbroken axis; a four-week period without a sale gets a mark on the axis and a sentence under the chart; tests count the points and the breaks of every line |
| first screenshots of the model card | the name of the estimator ran into the next column | long values wrap; the card uses a four-column grid of its own |
| screenshots for the README | two new class names (`where`, `lead`) were already in use: the header lost its two lines and one legend mark slid below its text | the new rules are scoped (`dl.where`, `leadin`); a browser test measures the header and every legend mark |
| schema validation of the Excel workbook (the official SpreadsheetML schema) | every text cell carried an attribute the schema does not allow there | the attribute is written only where the text needs it. Checked once by hand on the real build: the workbook validates against the schema, opens in openpyxl, and LibreOffice recalculates every formula to the stored value; the repository's test reads the file back with the standard library |
| review of the first monthly accuracy numbers | the R2 of the store's monthly totals came out at 96%: it was carried by the lengths of the months (per day the months hardly differ, R2 0.04) | the number is not reported; the store's months get their percentage error only, and a test keeps an R2 out of that block |
| `checks/alternatives.py` against the first experiments | the experiments behind version 0.6 had built the copy of last year slightly differently from the pipeline and had not tried two harmonics; with the pipeline's own functions two variants score higher than the adopted line on the tests of the choice | the record is the script, not the experiments: it uses the pipeline's functions, must reproduce the numbers of `plan.json`, and the README reports the higher-scoring variants and why they were not taken |
| the workbook's yearly cost against the plan value at shelf prices | the cost of each row was rounded to the cent, half up; over 39,624 rows this added 51 USD to the year | the cost is kept exact in whole millionths of a dollar; the year now equals the plan value x (1 - margin) to the cent |
