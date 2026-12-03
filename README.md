# Magazyn

[![tests](https://github.com/dr-ernest-bielinis/magazyn/actions/workflows/tests.yml/badge.svg)](https://github.com/dr-ernest-bielinis/magazyn/actions/workflows/tests.yml)

**Open the app: <https://dr-ernest-bielinis.github.io/magazyn/>** (Polish and English, nothing to install).
**The model workbench: <https://dr-ernest-bielinis.github.io/magazyn/pracownia.html>** (the production calibration, the registry of experiments, a new calibration, the methodology).

An order plan for the next 52 weeks of a Walmart store, product by product and
week by week, with the answer a buyer asks for: what do I order differently
from last year, and what is it worth?

![The plan view: the past with the model's fit, the future with the plan](docs/img/plan.png)

Magazyn reads five years of daily sales of one Walmart store (the public M5
competition data, store CA_1 in California), trains one demand model on all
3,049 products and all 277 weeks, and plans the 52 weeks that follow the data.
The result is one HTML file, the app, in Polish and English:

- **Plan**: the whole period on one axis: the past (data, 29 Jan 2011 to
  20 May 2016) with the model's line on the weeks it learned from, and the
  future (plan, 21 May 2016 to 19 May 2017); the plan in money at the store's
  gross margin.
- **Actions**: which products to order less of, which more, which to leave,
  with the largest items, the full lists and CSV downloads; and the purchase
  list for every month of the plan year as an Excel workbook: every product,
  its recommendation, and in grey the units sold in the same weeks a year
  earlier.
- **The future**: the plan year week by week next to the same weeks last year,
  the three forecasts the weekly plan is the average of, and every week in
  which the new calendar (holidays, SNAP benefit days, the Christmas closure)
  moves sales.
- **Segments**: ABC value class by demand pattern, with advice on how to order
  each segment.
- **Products**: every product with its plan, range and history.
- **Accuracy and method**: the model on the whole past, the back-test, which
  model it is, its equations step by step, every measure explained, the
  literature.

Every number has two doors. The **i** circle says what it means for the client
and lists the products behind it. The **?** shows how it was computed, with
the equations and the sources.

A second page, the **workbench**, is the tool of the person who calibrates
the model: the calibration in production, every other one measured on the same
folds (three algorithms, seven groups of predictors, the make-up of the weekly
line), the configuration of a new run, and the methodology. One of the groups
is macro-economic: unemployment, consumer prices and the price of fuel, read
from series of U.S. statistical agencies as they had been published before the
day of each plan. A run is started with one click on GitHub and replaces the
app's input only after it has been approved. See
[The workbench](#the-workbench-choosing-the-model-and-recalibrating-it).

Everything is free and open: Python, scikit-learn, SciPy. No paid service, no
API key, no server. The app opens from disk with a double click and can be
hosted as a static page.

## The plan for store CA_1

3,048 of 3,049 products, 21 May 2016 to 19 May 2017 (the year after the data
end). The reference is the order a buyer would place without a model: the
quantity sold in the 52 weeks before. Gross margin 25% (adjustable in the app;
Walmart reported 24.9% for fiscal 2017).

| Advice | Products | Units against last year | Unsold stock | Margin |
|---|---|---|---|---|
| Order less | 920 | -110,790 | **USD 166,731 less** | USD 35,195 at risk |
| Order more | 1,375 | +107,671 | USD 90,286 more | **USD 75,153 more** |
| No change (within 5% or one unit) | 743 | | | |
| New in the plan (less than a year on sale) | 10 | | | |

*Unsold stock* is the purchase cost of goods expected to be left at the end of
the year. *Margin* is the gross margin on the difference in expected sales.
Both sides together: USD 39,958 more margin with USD 76,446 less stock.

These are expected values, not promises. Demand around each forecast is given
the spread it actually showed in the tests, and the same accounting was run on
the tested years with the demand that really occurred. Against ordering as in
the year before, the plan cut unsold stock by 27% and raised lost sales by 9%.
Where the spread could be estimated from earlier tests only, as it is for the
future, 82% of the expected cut in stock and 98% of the expected additional
margin were realised; the margin lost on smaller orders came to 138% of the
expected amount. The app shows all of this behind "Does the money hold up".

## The model

![The model in the app: what it is, what it learned from, its equations](docs/img/model.png)

One model for all products: **gradient-boosted decision trees with a Poisson
loss** (scikit-learn 1.9, `HistGradientBoostingRegressor`: 300 trees of up to
63 leaves, learning rate 0.06, 90 variables). A forecast is the product's
level (its mean weekly sales over the last 52 weeks) times a multiplier, and
the model is asked directly for each of the 52 weeks ahead:

    forecast(product i, week o + h) = min( level(i, o) x exp F(x(i, o, h)),  3 x best week of i so far )
    F(x) = F0 + 0.06 x (tree 1(x) + ... + tree 300(x))

The trees minimise the Poisson loss, sum of (forecast - sales x ln forecast),
over the training rows. The app shows this and the seven steps that follow
(calendar regression, plan line, products, plan rule, range, money) as
typeset equations with every symbol explained.

**What it learned from.** The model the plan comes from is trained on the
whole past: all 277 weeks, none held back. A training row is a product, a
start week and a number of weeks ahead. From week 27 on, every week of sales
of every product is a one-week-ahead row (622,365 rows, all there are). For
the weeks further ahead, where the same week of sales would be a target up to
51 times with almost the same history, one start week in four is taken and a
random quarter of its rows: 1,725,430 of 27,714,639. In all 2,347,795 rows.

**The variables.** Level and trend of the product, the same weeks one and two
years earlier (product, department, store), day length and solar radiation at
California's latitude, the 30 events of the M5 calendar extended to the plan
year by rules, SNAP days, the Christmas closure, price, department and
category. The event rules reproduce the real M5 calendar: 154 of 155 dates to
the day, 155 of 155 to the week.

**The bound on forecasts.** A weekly forecast may not exceed three times the
highest weekly sales the product has ever had. For a product that barely sold
in its last year the level is close to zero and the trees can return a
multiplier in the thousands (see the stress test below). The bound changes
0 of the 158,496 weekly forecasts of the plan and 92 of 1,143,064 in the
tests (three product-years).

## How the future is built

![The plan year week by week: the plan line and the three forecasts it is the average of](docs/img/future.png)

The model says how much of every product sells in the year. How that quantity
falls on the 52 weeks is forecast three ways, department by department, and
the plan line is their average:

1. **The model's own weekly curve.** Smooth: a forecast a year ahead cannot
   know which weeks will run hot.
2. **Last year on the new calendar.** A regression of weekly sales on the
   season curve, SNAP days, the closed day, 30 event flags and the weeks around
   the six largest holidays gives the calendar effects (event effects are
   shrunk). For every week of the plan year the effect of its calendar is
   divided by the effect of the calendar of the same week a year earlier; the
   ratio is exactly 1 where nothing differs. In 29 weeks it moves the store's
   plan by 1% or more: +14.7% in the week of 17 December 2016 (the Christmas
   closure moves to the next Walmart week) and -10.2% in the week after it.
   Last year's weeks times that change are scaled to the model's yearly total.
3. **The season line** (in the app: "typical year"). The same regression's own
   forecast of the plan year: the season curve (a harmonic regression, four
   pairs of sine and cosine) and the calendar of every week, as shares of the
   model's yearly total. It rests on every year of the history and repeats no
   one-off week of last year.

The three are averaged with equal weights; no weight is fitted. Every product
keeps its own curve from the model, scaled week by week so that the products
add up to the line of their department. The yearly total of a department is
always the model's.

Weekly sales of the store in the eight test years (every line has the model's
yearly total, so the lines differ only in how it is spread over the weeks):

| Line | Mean weekly error | R² within the year |
|---|---|---|
| the model alone | 4.51% | 0.26 |
| last year's weeks, old calendar | 4.57% | 0.24 |
| last year's weeks, new calendar | 4.53% | 0.27 |
| the season line | 4.38% | 0.29 |
| mean of the model and last year (the plan line up to version 0.5) | 4.44% | 0.31 |
| **the plan line: mean of the three** | **4.24%** | **0.38** |
| limit: the season line fitted with hindsight (not a forecast) | 3.58% | 0.53 |

## Accuracy

Three different questions are put to the model, and the app keeps them apart:

- **Fit.** The final model predicts the next week in the data it learned from
  (fitted values in the textbook sense), for every week from the 27th to the
  277th. This is the model's line over the past in the charts.
- **Training.** The final model plans a year ahead, from 16 start days 13 weeks
  apart across the whole past: years it has seen.
- **Test.** Eight times the clock is turned back (13 weeks apart) and a
  separate model that knows only the earlier weeks plans the 52 weeks that
  follow. Only this speaks for the quality of the plan.

| Measure | Fit (one week ahead, whole past) | Training (a year ahead) | Test (a year ahead) | Ordering as last year |
|---|---|---|---|---|
| R², yearly quantity per product | | 95.1% | **87.3%** (83.9% to 88.9% in the eight tests) | |
| R², products with a full year of history | | | 87.2% | 83.1% |
| Weighted error, yearly quantity per product | | 21.8% | 27.2% | |
| Weighted error, products with a full year | | | 27.0% | 30.5% |
| R², monthly quantity per product | | 87.0% | **74.8%** | |
| R², months, products with a full year of history | | | 74.7% | 58.6% |
| R² of weekly store sales within the year | | 72.2% | **37.7%** (7.0% to 57.0%) | |
| Mean weekly error of store sales (MAPE) | 1.9% | 3.3% | 4.2% | |
| R² of weekly store sales over the whole past | 96.5% | | | |
| Error of yearly store sales | | 0.7% | 2.2% | |

R² is reported where the plan makes its decisions: units per product per year,
and per calendar month, which is what the purchase list holds (a week counts
towards a month with the share of its days, as in the list). Against ordering
as last year the plan removes 24% of the squared error of the yearly
quantities and 39% of the monthly ones (R² against a benchmark instead of the
mean, after Campbell & Thompson 2008).

For the weekly sales of the whole store a year ahead there is little to
explain: the weeks of one year lie only 6.4% from their own mean on average,
so a mean error of 4.2% leaves an R² of 0.38. Season and calendar cannot
carry it much further: the season line fitted with hindsight, on all weeks
including the tested year, reaches 0.53. What season and calendar leave is
correlated with the
week before (0.49) but not with the same week a year earlier (0.01), and a
deviation that does not come back after a year cannot be forecast a year
ahead. Inside single departments the same R² runs from -3.7 (HOBBIES_1) to
0.70 (HOUSEHOLD_2): where the weeks of a year hardly differ, an error in the
department's yearly level decides the number, so departments are judged by
their weekly and yearly errors. The fit over five years reaches 96.5% because
sales grow by 40% in that time, so there is far more to explain, and the
model sees the week before.

The eight tested years overlap: plans 13 weeks apart cover 143 different
weeks, not 416. The tests are not independent of one another, and the range
between them shows spread, not a confidence interval.

## Working on the test R² without tuning on the test

Version 0.6 set out to raise the R² on the test. The rule was fixed first:
every choice is made on the four oldest tests (plans from 24 August 2013 to
24 May 2014); the four later ones take no part in it, and the last one (plan
from 23 May 2015) shares no week with the four. `checks/alternatives.py`
repeats the comparisons on the four tests of the choice with the pipeline's
own functions; every number below is in `results/alternatives.json`.

**The yearly quantity per product** (mean R² of the four tests):

| Forecast | R² |
|---|---|
| the model, as in the plan | **87.7%** |
| last year's quantity | 82.9% |
| a second model, trained directly on yearly totals | 84.1% |
| mean of the model and last year | 86.5% |
| mean of the model and the yearly model | 86.7% |
| mean of all three | 86.3% |

Nothing beats the model, so the yearly level of the plan stayed as it was.

**The weekly shape of the store** (the model's yearly quantity; mean R² within
the year and mean weekly error of the four tests):

| Weekly line | R² | Weekly error |
|---|---|---|
| the model's curve alone | 0.12 | 5.08% |
| last year on the new calendar alone | 0.24 | 4.77% |
| the season line alone | 0.24 | 4.60% |
| model + last year (the plan line up to version 0.5) | 0.23 | 4.81% |
| model + season line | 0.27 | 4.58% |
| last year + season line | 0.35 | 4.40% |
| **model + last year + season line (adopted)** | **0.31** | **4.53%** |
| the three, last year joined by the year before it | 0.28 | 4.58% |
| the three, last year joined by up to three years back | 0.34 | 4.31% |
| the three, season line with 2 / 4 / 6 / 8 / 12 harmonics | 0.34 / 0.31 / 0.31 / 0.30 / 0.30 | |

Adopted: the mean of all three forecasts, with equal weights and the four
harmonics the calendar regression has had from the start. Two variants scored
higher than this in every one of the four tests, by 0.01 to 0.06: leaving out
the model's curve, and two harmonics instead of four. Going three years back
scored higher in three of the four (the two oldest tests have no third year).
They were not adopted. The plan line has always been an average with equal
weights and nothing fitted, and the new forecast joined it on the same terms:
choosing among a dozen variants on four overlapping years is the tuning that
equal weights are there to avoid (Claeskens et al. 2016). The later tests,
which had no say, show why the rule matters: there the model's curve, the
weakest of the three on the old tests (0.12), is the strongest (0.39, against
0.31 for last year and 0.34 for the season line).

What the adopted line did where it had not been chosen: on the four later
tests the R² of the store's weeks rose from 0.39 to 0.44, on the last test
from 0.475 to 0.494; over all eight from 0.31 to 0.38, and the mean weekly
error fell from 4.44% to 4.24%. The yearly total of a department is the
model's as before. A product's own yearly total moves slightly with the new
line, because its weeks are scaled by the factors of its department: the plan
differs from version 0.5 by 500 units in 1.62 million, and the R² of the
yearly quantities is unchanged at 87.3%.

## The workbench: choosing the model and recalibrating it

![The workbench: the registry of experiments, the calibration in production marked](docs/img/workbench.png)

The app shows one model. The workbench (`docs/pracownia.html`, Polish and
English) is where that model is chosen. A *calibration* is three choices:

- the **algorithm**: boosted trees with a Poisson loss (the published model),
  the same trees with a squared error, or a Poisson regression with a ridge
  penalty (Nelder and Wedderburn 1972; Hoerl and Kennard 1970), which is
  linear on the log scale and gives every variable one coefficient;
- the **groups of variables** the algorithm may use: level and trend of the
  product, price and assortment, season, climate, holidays and events,
  calendar (the six of the published model, which need nothing but the sales
  files), and a seventh, the macro-economic group
  ([below](#macro-economic-predictors));
- the **weekly line**: which of the three forecasts of the weeks it is the
  mean of.

Every calibration learns from the same training rows and is tested on the
same eight years. Its record (`results/calibrations/<id>.json`) is an extract
of its results. It is stamped only after the second implementation has
reproduced them, and only a stamped record is filed and shown. The page has
four views: the production model, the registry of experiments with the one in
production marked, the configuration of a new calibration, and the
methodology (pipeline, evaluation protocol, definitions of the measures, the
external data with their checksums, references).

The workbench is written for a data scientist and uses the terms of the
trade; this README and the client app keep their plain words. The same things
under both names: the *tests of the choice* are the workbench's **validation
folds**, the *later tests* its **hold-out folds**, *training* is
**in-sample**, the *weekly line* is the **weekly profile**, the *rise of the
error when a group is shuffled* is its **permutation importance**, and an
approach that can feed the app is **deployable**.

### What has been measured

The tables are printed by `checks/approaches.py` from the records. R² of the
year: yearly quantity per product; R² of the weeks: the store's weeks within
a year. Bold: the calibration in use.

<!-- approaches:start -->
| Algorithm (the six base groups of variables, line of three) | R² of the year, tests of the choice | later tests | R² of the weeks, tests of the choice | later tests | R² of the month, all tests | R² of the year, training |
|---|---:|---:|---:|---:|---:|---:|
| **boosted trees, Poisson loss** | 87.8% | 86.7% | 31.0% | 44.3% | 74.8% | 95.1% |
| boosted trees, squared error | 87.5% | 87.8% | 15.0% | 57.6% | 75.2% | 94.8% |
| Poisson regression, ridge penalty | 86.6% | 86.9% | −50.1% | 4.3% | 74.3% | 87.0% |

| Variables (boosted trees, Poisson loss; line of three) | R² of the year, tests of the choice | later tests | R² of the weeks, tests of the choice | later tests | R² of the month, all tests | R² of the year, training |
|---|---:|---:|---:|---:|---:|---:|
| all 6 base groups, with macro: 94 variables | 88.6% | 87.2% | 33.3% | 47.0% | 75.5% | 95.1% |
| without climate and events, with macro: 50 variables | 88.1% | 87.3% | 27.6% | 40.2% | 75.4% | 95.2% |
| without events: 49 variables | 88.0% | 86.9% | 28.1% | 46.2% | 75.1% | 95.1% |
| without climate and events: 46 variables | 87.9% | 86.6% | 33.5% | 46.2% | 74.9% | 95.2% |
| **all 6 base groups: 90 variables** | 87.8% | 86.7% | 31.0% | 44.3% | 74.8% | 95.1% |
| without climate: 87 variables | 87.7% | 86.8% | 31.3% | 45.2% | 74.8% | 95.1% |

| Weekly line (the model in use) | R² of the year, tests of the choice | later tests | R² of the weeks, tests of the choice | later tests | R² of the month, all tests | R² of the year, training |
|---|---:|---:|---:|---:|---:|---:|
| last year + season line | 87.8% | 86.7% | 34.5% | 43.4% | 74.8% | 95.1% |
| **model + last year + season line** | 87.8% | 86.7% | 31.0% | 44.3% | 74.8% | 95.1% |
| model + season line | 87.8% | 86.7% | 27.3% | 43.8% | 74.7% | 95.1% |
| season line | 87.9% | 86.7% | 23.6% | 34.4% | 74.7% | 95.1% |
| last year | 87.7% | 86.7% | 23.5% | 31.1% | 74.8% | 95.1% |
| model + last year | 87.7% | 86.7% | 22.9% | 38.6% | 74.8% | 95.1% |
| model | 87.7% | 86.7% | 12.2% | 39.3% | 74.7% | 95.1% |

| Macro-economic group (the same model without and with it; line of three) | R² of the year, tests of the choice | later tests | R² of the weeks, tests of the choice | later tests | R² of the month, all tests | R² of the year, training |
|---|---:|---:|---:|---:|---:|---:|
| **boosted trees, Poisson loss; all 6 base groups: 90 variables** | 87.8% | 86.7% | 31.0% | 44.3% | 74.8% | 95.1% |
| boosted trees, Poisson loss; all 6 base groups, with macro: 94 variables | 88.6% | 87.2% | 33.3% | 47.0% | 75.5% | 95.1% |
| boosted trees, Poisson loss; without climate and events: 46 variables | 87.9% | 86.6% | 33.5% | 46.2% | 74.9% | 95.2% |
| boosted trees, Poisson loss; without climate and events, with macro: 50 variables | 88.1% | 87.3% | 27.6% | 40.2% | 75.4% | 95.2% |
| Poisson regression, ridge penalty; all 6 base groups: 90 variables | 86.6% | 86.9% | −50.1% | 4.3% | 74.3% | 87.0% |
| Poisson regression, ridge penalty; all 6 base groups, with macro: 94 variables | 87.2% | 86.9% | 4.7% | −3.7% | 74.6% | 87.1% |
<!-- approaches:end -->

<!-- reading:start -->
What the records say:

- **The loss.** On the tests of the choice the Poisson loss is ahead of the
  squared error in the yearly quantity (87.8% against 87.5%) and in the
  store's weeks (31.0% against 15.0%). On the later tests it is the other
  way round (86.7% against 87.8%, and 44.3% against 57.6%). Neither lead in
  the yearly quantity reaches the spread of the published model between its
  own tests (5.0 points), and the later tests have no say: the published
  model stays, and the other result is on record.
- **The regression.** A model that is linear on the log scale comes close in
  the yearly quantity (86.6% on the tests of the choice, 86.9% on the later
  ones) and memorises nothing: 87.0% in training against 86.7% on all
  tests, where the trees have 95.1% against 87.3%. Its weeks within a year
  are far off (−50.1% and 4.3%): it misses the store's yearly total by
  4.8% on average, the trees by 2.2%, and the R² of the weeks, taken
  within a year, punishes an error of level at once.
- **The variables.** Leaving out the 41 event variables, the 3 climate variables,
  or both (49, 87 and 46 variables instead of 90) moves the R² of the yearly
  quantity by no more than 0.2 points on either half of the tests: 88.0% and
  86.9% without events, 87.7% and 86.8% without climate, 87.9% and 86.6% without
  both, against 87.8% and 86.7% with everything. Recurring events are already
  visible in the sales of the same weeks a year earlier. The differences are
  far inside the spread between tests, so nothing was switched; each leaner
  model is a calibration the client app can take, one approval away.
- **The weekly line.** The seven make-ups of the line give the numbers of
  `checks/alternatives.py` again, from a different code path: last year with
  the season line is highest on the tests of the choice (34.5%) and not on
  the later ones (43.4% against 44.3% for the mean of all three).
<!-- reading:end -->

The rule for reading the tables is the one of the previous section: an
approach is chosen on the tests of the choice, and the later tests only say
what the choice is worth. The workbench adds a second one in plain words: the
R² of the model in use ranges between its own tests from 83.9% to 88.9%, the
tests overlap, and every further comparison on the same years raises the odds
that chance wins; a lead smaller than that spread is no ground for a change.

### Macro-economic predictors

The seventh group gives the model what was known about the economy on the day
a plan is drawn. Three monthly series, read from FRED (Federal Reserve Bank of
St. Louis) on 3 December 2026 and kept in the package as the exact files FRED
served (`src/magazyn/assets/macro`, with their SHA-256 in `sources.json`; a
file that does not match its checksum is refused):

| Series | Content | Publisher, release |
|---|---|---|
| [`UNRATENSA`](https://fred.stlouisfed.org/series/UNRATENSA) | unemployment rate, percent | U.S. Bureau of Labor Statistics, Employment Situation |
| [`CPIAUCNS`](https://fred.stlouisfed.org/series/CPIAUCNS) | consumer price index for all urban consumers, all items | U.S. Bureau of Labor Statistics, Consumer Price Index |
| [`GASREGM`](https://fred.stlouisfed.org/series/GASREGM) | retail price of regular gasoline, dollars per gallon, end of month | U.S. Energy Information Administration, Gasoline and Diesel Fuel Update |

All three are the series that are not seasonally adjusted. Four variables are
made of them, each a change, so that none is a level that drifts with time:

| Variable | Definition (L: the last month published by the day of the plan) |
|---|---|
| `macro_unemployment_yoy` | mean rate of the three months to L minus the same three months a year earlier |
| `macro_inflation_yoy` | price index of L over the index twelve months earlier, minus 1 |
| `macro_fuel_yoy` | log of the fuel price of L over the price twelve months earlier |
| `macro_fuel_quarter` | log of the mean price of the three months to L over the mean of the three before them |

**No look-ahead.** A value enters a forecast only after it has been
published. One rule for the three series, on the safe side of their release
calendars: the value of a month is used from the first day of the second
month after it (January's from 1 March). The published plan is drawn on
21 May 2016, so the last month it could read is March 2016. The rule holds
for every origin of the training rows, for every test and for the plan. The
variables describe the day of the plan: all products and all 52 weeks of one
plan share the same four values.

How this is kept honest:

- `tests/test_macro.py`: the rule on four dates by hand; the values of
  21 May 2016 from the figures of the files; whatever the later months hold,
  the variables of a day do not move, and the last usable month does move
  them; the training rows and the forecasts of a test stay the same when the
  macro values of later plans are replaced; a model that does not choose the
  group is the model without it, forecast for forecast; the cache key of the
  published model and the name of every earlier calibration are unchanged.
- `checks/verify_plan.py` computes the four variables again from the files
  with pandas, for the day of the plan and of every test, with the checksums
  and the last published month, and compares them with what the results
  publish: 34 comparisons more for a calibration that reads the series.
- The results (`model.macro`) and the record carry the sources with their
  checksums, the values of every plan day and the range of each variable the
  final model learned from; the workbench shows them, and the client app
  names them when its input uses the group.
- Shuffling the group between the rows of one plan would change nothing, its
  values being the same in every row. Its importance is measured by giving
  each row the values of an earlier plan day, picked at random.

<!-- macro:start -->
What was measured, on the same eight tests, each model without and with the group:

- **Boosted trees, all base groups (90 and 94 variables).** R² of the yearly quantity: from 87.8% to 88.6% on the
  tests of the choice, from 86.7% to 87.2% on the later tests. R² of the store's weeks: from 31.0% to 33.3%
  and from 44.3% to 47.0%. Error of the store's yearly total: from 2.2% to 1.9%. Giving every row the
  macro values of an earlier plan day raises the error of the last test by 17.2%.
- **Boosted trees without climate and events (46 and 50 variables).** R² of the yearly quantity: from 87.9% to 88.1% on the
  tests of the choice, from 86.6% to 87.3% on the later tests. R² of the store's weeks: from 33.5% to 27.6%
  and from 46.2% to 40.2%. Error of the store's yearly total: from 2.1% to 2.3%. Giving every row the
  macro values of an earlier plan day raises the error of the last test by 11.0%.
- **Poisson regression (90 and 94 variables).** R² of the yearly quantity: from 86.6% to 87.2% on the
  tests of the choice, unchanged at 86.9% on the later tests. R² of the store's weeks: from −50.1% to 4.7%
  and from 4.3% to −3.7%. Error of the store's yearly total: from 4.8% to 4.1%. Giving every row the
  macro values of an earlier plan day leaves the error of the last test where it was.

On the tests of the choice the group raises the R² of the yearly quantity in all three models, by 0.2 to 0.8 points. For the store's weeks it cuts both ways with the trees: −6.0 to +2.7 points, up in the model with all base groups and down in the one without climate and events. The best of them on the tests of the choice (88.6%, 94 variables) leads the published model (87.8%) by 0.8 points. It is the highest value of all 15 calibrations on record. It is ahead on the later tests as well (87.2% against 86.7%). The lead is inside the spread of the published model between its own tests (5.0 points), which by the rule set before any of this was measured is no ground for a change: the published model stays, and the calibration is one approval away. The regression with the group is on record; both calibrations with boosted trees can feed the client app.

A caution that the tests cannot settle: the trees lean on the group (their error rises by 11.0% and 17.2% without its true values), and through all five years of the data the economy moved one way (on every plan day the unemployment rate stood below its level of a year earlier). The variables therefore also tell the model which year it is, and how they behave at a turn of the cycle is not in this data.
<!-- macro:end -->

### A recalibration on a click

1. In the workbench, *New run*: choose the algorithm, the groups of variables
   and the weekly line. The page writes the settings, for example
   `learner=boosting_poisson;groups=level,assortment,season,calendar;line=model,copy,season`,
   and says whether this choice has been measured and whether the client app
   can take it.
2. On GitHub: Actions, **recalibrate**, *Run workflow*. Paste the settings;
   tick *publish* to propose the result as the app's input, or leave it empty
   to only measure. (From a terminal:
   `gh workflow run recalibrate.yml -f settings="..." -f publish=true`.)
3. The run (`.github/workflows/recalibrate.yml`) downloads the M5 archive from
   Zenodo and verifies its checksum, computes the calibration, has it
   reproduced by `checks/verify_plan.py`, sets it against the calibration in
   use, rebuilds the pages and checks them in a browser. Then it pushes a
   branch and opens a pull request with the comparison. If the repository
   does not let Actions open pull requests, the summary of the run gives the
   link that opens it.
4. Merging the proposal is the approval. GitHub Pages then serves the new
   workbench and, for a published calibration, the app with its new input.
   Until then nothing on the site changes.

A run with the default settings is a recalibration of the published model:
on the same data it must reproduce the published numbers, and its summary
states the largest difference; with nothing new to file it proposes nothing.
The first such run on GitHub's servers (3 December 2026) downloaded the
archive, computed the nine models in 23 minutes, passed the comparisons of
the second implementation (259 at that version) without a difference and
reproduced the published R² values and the plan with a largest difference of
2.2e-16.

When the data grow, the same run computes everything again from the new
files. Proposals are merged one at a time: each carries its own build of the
workbench page, so after one is merged a second one that was computed before
it is run again.

### What can reach the client app

The app explains its model in words and equations. They are written for
boosted trees with a Poisson loss and for a line made of all three forecasts;
what it says about the variables is built from the groups in the results, and
it has words for each of the seven groups: with the macro-economic group in
the results it names the three series, the day they were read and the last
month a plan could know, and lists their sources. So a calibration with other
groups of variables can be published, and one with another algorithm or
another line is measured only: `magazyn promote` refuses it, and the run
refuses it before computing anything. Publishing another algorithm first
needs its own description in the app.

### The same from the command line

```bash
uv run magazyn calibrate --set "learner=glm_poisson"       # into results/_candidate, with its record
uv run python checks/verify_plan.py <M5 folder> results/_candidate --cache results/cache --record results/_candidate/record.json
uv run magazyn compare                                     # the candidate next to the calibration in use
uv run magazyn keep                                        # file the record among the measured approaches, or
uv run magazyn promote                                     # make the candidate the app's input (only one the app can describe)
uv run magazyn workbench                                   # docs/pracownia.html from the stamped records
uv run python checks/verify_workbench.py docs/pracownia.html results
```

On two CPU cores the regression takes about 4 minutes and the trees between
11 minutes (46 variables) and 25 (all 90); a change of the weekly line alone
reuses the cached forecasts and takes seconds.

## Stress test: the training sample and the bound

`checks/sample_size.py` refits the last test (the plan for the final 52 weeks,
by a model that knows nothing of them) with half, the same and twice the share
of long-horizon training rows, and measures each fit as the model returns it
and with the bound on weekly forecasts. Results in `results/sample_size.json`:

| Training rows | As returned: R² of yearly quantities | Weighted error | Weekly store error | With the bound: R² | Weighted error | Weekly store error | Weekly forecasts bounded |
|---|---|---|---|---|---|---|---|
| half the sample: 1,080,670 | 89.6% | 26.2% | 4.0% | 89.6% | 26.2% | 4.1% | 12 of 1 product |
| the pipeline's sample: 1,695,817 | 88.8% | 26.6% | 3.7% | 88.8% | 26.6% | 3.7% | none |
| twice the sample: 2,926,978 | below zero (-165.1) | 83.4% | 56.5% | 87.3% | 26.8% | 3.7% | 60 of 2 products |

The plan tested here starts on 23 May 2015 and covers 3,008 products. The size
of the sample is not what limits the model: half the rows do as well as all of
them, and with the bound the three fits give 89.6%, 88.8% and 87.3%. But the
fit with twice the rows returned one absurd forecast as it came out of the
model: 694,789 units for a product that then sold 960 (FOODS_1_204:
33 units sold in the year before, so a level close to zero, times a
multiplier of tens of thousands). One product was enough to wreck the totals
of that fit. The bound on weekly forecasts was added for this reason. It was
set once, at three times the product's highest week, and not tuned: it leaves
every forecast of the plan as it was and changes 92 tested weekly forecasts,
which raised the test R² of the yearly quantities from 86.6% to 87.3%. The
run with the pipeline's own sample reproduces the cached forecasts to the
last digit.

## Run it

```bash
# 1. the data: m5-forecasting-accuracy.zip (48 MB, CC BY 4.0) from https://zenodo.org/records/12636070
#    put the archive, or the folder with its CSV files, anywhere below or next to this folder
# 2. install and run
uv sync
uv run magazyn plan --open
```

`magazyn plan` writes

| File | What it is |
|---|---|
| `docs/index.html` | the app: one self-contained file, ready for GitHub Pages |
| `results/plan.json` | every number the app shows |
| `results/plan_products.csv` | per product: segment, last year, forecast, plan, range, expected effect |
| `results/plan_weeks.csv` | per product: the plan of each of the 52 weeks |
| `results/plan_months.csv` | per product: the plan of each calendar month in whole units, and the units sold in the same weeks a year earlier |

The first run takes about 25 minutes on two CPU cores (eight test models and
the final model); the forecasts are cached, so later runs take seconds.

Without uv: `python3 -m venv .venv && source .venv/bin/activate && pip install -e . && magazyn plan --open`
(Python 3.11 to 3.13).

```bash
uv run magazyn app                                     # rebuild the app from results/plan.json
uv run magazyn plan --store TX_1 --folds 6             # another store, fewer tests
uv run pytest                                          # local and global tests (about 5 minutes)
uv run python checks/verify_plan.py <M5 folder> results            # second implementation of the numbers
uv run python checks/verify_app.py docs/index.html results/plan.json   # the app in a real browser
uv run python checks/sample_size.py <M5 folder> results            # the stress test above (about 15 minutes)
uv run python checks/alternatives.py <M5 folder> results           # what else was tried on the tests of the choice (a minute)
uv run python checks/verify_workbench.py docs/pracownia.html results   # the workbench in a real browser
```

The app starts in Polish or English after the browser's language; the switch
is in the header (`?lang=pl` or `?lang=en` in the address forces one).

## Publish it

The app is a static page: `docs/index.html` holds its data, its typeface and
its script, and loads nothing from the network; the workbench,
`docs/pracownia.html`, is built the same way and lies next to it. GitHub Pages serves it free of
charge from this repository: Settings, Pages, Build and deployment, Source
"Deploy from a branch", branch `main`, folder `/docs`, Save. The address is
then `https://<user>.github.io/<repository>/`; this repository is served at
<https://dr-ernest-bielinis.github.io/magazyn/>. `docs/.nojekyll` tells Pages
to serve the folder as it is.

## How it is computed

| Step | Method | Source |
|---|---|---|
| Data | Daily sales summed to full Walmart weeks (Saturday to Friday); 277 weeks | Makridakis et al. (2022) |
| Model | One global model for all series; direct forecasts for horizons 1 to 52; gradient boosting with histograms, Poisson loss on sales scaled by the product's level; weekly forecasts bounded by three times the product's highest week | Friedman (2001); Pedregosa et al. (2011); Ke et al. (2017); Montero-Manso & Hyndman (2021); Ben Taieb et al. (2012); Januschowski et al. (2022) |
| Calendar effects | Ridge regression per department: season curve, SNAP days, closed day, events, weeks around major holidays | Hoerl & Kennard (1970); Fildes et al. (2022) |
| Shape of the year | Three forecasts of the weeks averaged with equal weights: the model's curve, last year's weeks on the new calendar, and the season line (a harmonic regression with calendar variables); products scaled to their department's line | Wang et al. (2023); Claeskens et al. (2016); Hyndman & Athanasopoulos (2021, section 10.5); Athanasopoulos et al. (2009) |
| Fit, training and test | Final model on all weeks; fitted values one week ahead; its yearly plans from 16 origins of the past. Test by rolling origin: 8 origins, 13 weeks apart, each planning 52 weeks it has not seen | Hyndman & Athanasopoulos (2021); Tashman (2000); Bergmeir & Benítez (2012) |
| Accuracy | R² and weighted error of yearly and monthly quantities per product, also against ordering as last year; R² and MAPE of weekly store totals | Hyndman & Koehler (2006); Kolassa (2016); Campbell & Thompson (2008) |
| Plan | Yearly quantity = rounded forecast, kept at last year's quantity within 5% or one unit | |
| Months | A plan week counts towards a calendar month with the share of its days in it; a product's yearly plan is divided over the months in whole units that add up to it (whole parts first, then the largest remainders); last year's weeks are laid out the same way | |
| Segments | ABC by revenue (80% / 95%); demand pattern by ADI 1.32 and CV² 0.49 on weekly sales | Syntetos, Boylan & Croston (2005); Teunter et al. (2010) |
| Spread of demand | Ratio actual / forecast of 21,982 tested product-years, by forecast size, 99 quantiles each | Trapero, Cardós & Kourentzes (2019) |
| Money | Expected units sold and left over for the plan and for last year's order; margin on the difference in sales, purchase cost on the difference in stock | Silver, Pyke & Thomas (2017) |
| Climate | Day length and extraterrestrial radiation | Allen et al. (1998), FAO-56 |

Full references with links are in the app, behind the question marks and in
the literature list of the method view.

## How the result is kept honest

- **No look-ahead.** A forecast made at an origin uses nothing from the origin
  on: features, training rows, a whole test, the weekly shape of a test
  (calendar effects, last year's weeks, the season line) and the bound on
  forecasts; a test enforces each of the five.
- **Fit, training and test are three numbers, never one.** The tile shows
  training and test side by side; the fit is drawn and labelled as a fit.
- **The benchmark is always next to the model**: ordering as last year reaches
  an R² of 83.1% where the model reaches 87.2%, and 58.6% against 74.7% by
  month.
- **A change is chosen on the older tests and shown on the later ones.** The
  season line was chosen on the four oldest tests; the app and this page give
  its result on the four it was not chosen on, on the last one separately, and
  the variants that scored higher and were not taken.
- **A number that flatters is left out.** The R² of the store's monthly totals
  comes out at 96%, but it is carried by the lengths of the months (per day
  the months hardly differ), so only the monthly error is reported.
- **Money is an expectation over the demand spread seen in the tests**, shown
  with its other side, and checked against what the same rule realised in the
  tested years, including where it did worse than expected.
- **One source for every number.** The app adds up published values; a browser
  check compares its tiles, lists, tables, charts and downloads with
  `plan.json` in both languages (more than 900 checks at four screen widths and
  in both colour schemes). The Excel workbook of the purchase list is
  downloaded and compared cell by cell.
- **A second implementation.** `checks/verify_plan.py` rebuilds 219 numbers and
  arrays from the raw files in its own code, without importing the package:
  the weekly sales, the bound on forecasts, the calendar regression, the three
  forecasts of the weekly shape and their comparison on the tests, the plan,
  the plan by month, the segments, the money, the accuracy by year, month and
  week on tests and on the whole past, the fit and the count of training rows.
  For a calibration that reads the macro-economic series it also computes the
  four variables again for the plan and every test (34 comparisons more).
- **The model is stress-tested, and what broke is written down.** See the
  stress test above.
- **What a group of variables adds is measured, not assumed.** Scrambling the
  event flags does not worsen the last test: recurring events are already
  visible in the sales of the same weeks a year earlier. The app says so, and
  the workbench holds the model trained without them.
- **A calibration is shown only after it was reproduced.** The record of a
  calibration is stamped by `checks/verify_plan.py --record` at zero
  differences (261 comparisons: the 219 above and 42 values of the record;
  295 for a calibration that reads the macro-economic series).
  A record without the stamp is not filed, the workbench refuses one, and so
  does the step that makes a calibration the app's input. The record of the
  calibration in use is always the one of the run that is published.
- **Approaches are compared like with like**: the same training rows, the same
  eight tested years, the same bound on forecasts. A group of variables that
  was left out is never shown to the algorithm; a test scrambles the dropped
  columns and must get the same forecast.
- **A series from outside is read as it had been published.** The
  macro-economic variables of a plan use the months published before its day,
  for every training row, every test and the plan; the files are kept with
  their checksums, and `checks/fetch_macro.py --check` compares them with
  what FRED serves (see [Macro-economic predictors](#macro-economic-predictors)).
- **The app's input changes only by approval.** A run proposes; a person
  merges. The workbench page computes nothing and holds no credentials.

The rules and the list of tests are in [TESTING.md](TESTING.md). GitHub
Actions runs the whole suite on every push, on Python 3.11, 3.12 and 3.13
(`.github/workflows/tests.yml`).

## Assumptions and limits

- The data hold sales, not demand. Where the shelf was empty a year ago, true
  demand was higher than the recorded sales; products that sold with gaps last
  year are mostly planned upwards for this reason. The app marks every
  four-week period without a sale in a product's history.
- M5 has no purchase costs. One gross margin, set by the user, turns prices
  into costs for every product.
- The money compares two yearly order quantities and counts what is left at
  the end of the year as unsold. Weekly re-ordering, shelf life and pack sizes
  are outside the plan; the tested rule cut stock reliably and lost some sales.
- Prices of the plan year are unknown; the last known price is used.
- Product names are anonymised in M5, so the app shows product codes.
- One store. The plan covers products that exist; products introduced during
  the plan year are not in it (they made 0.8% of sales in the last tested
  year and 5.0% in the one before).
- A product that takes off from almost nothing is held down by the bound on
  forecasts until its record weeks rise; a year ahead no model can tell such a
  product from one that stays small.
- The workbench does not start a run by itself: a static page cannot hold the
  credentials for that, so the click is on GitHub. Of its three algorithms only
  the published one can feed the app today; the other two are measured.
- The macro-economic group holds three national series and four variables.
  They are the series as FRED served them on the day they were read, not the
  archived releases of each month; the series that are not seasonally
  adjusted were chosen because the yearly re-estimation of seasonal factors
  does not touch them, and a later correction of a published value, if there
  was one, is not undone. There is no series for California or for the
  store's county, and none for income. The economy moved one way through
  the five years of data (on every day a plan was drawn the unemployment rate
  stood below its level of a year earlier), so a model can read these
  variables as a clock; the tests measure them as they are and the tables
  show what came out.
- The horizon is one year. The 277 weeks of data allow four tests of a second
  year ahead and one of a third; the client app assumes 52 weeks throughout.

Where the method stops short of the literature:

- **The plan is expected sales, not a stock level.** Inventory theory orders a
  quantile of demand, set by the cost of a lost sale against the cost of a unit
  left over (Silver, Pyke & Thomas 2017). M5 has no costs, lead times or stock
  levels, so the plan ends at expected sales and shows the 80% range beside
  it. The stocking step is done in the technical analysis below, on a two-week
  horizon.
- **Poisson loss, not Tweedie.** Januschowski et al. (2022) name the Tweedie
  loss of the tree libraries among the reasons trees did well on M5's
  intermittent sales. scikit-learn's histogram gradient boosting offers
  Poisson and gamma losses but no Tweedie; the model works on sales divided by
  the product's level.
- **Departments are split top-down.** Products get the line of their
  department in proportion to the model's own weekly forecasts (forecast
  proportions, Athanasopoulos et al. 2009). Optimal reconciliation (MinT,
  Wickramasuriya, Athanasopoulos & Hyndman 2019), which needs the covariance
  of the forecast errors of all series, was not tried.
- **ABC by revenue.** The classes follow the common rule (80% and 95% of
  revenue). Teunter, Babai & Syntetos (2010) show that classes built on demand
  value with one service level per class are far from cost-optimal and propose
  a cost criterion; it needs costs the data do not have.
- **Overlapping tests** (see Accuracy): eight results from 143 weeks.

## The analyses behind it

The repository also holds the technical analysis that preceded the plan, on the
same data, with a two-week horizon and weekly replenishment
(`magazyn run`, `magazyn study`, `magazyn stockouts`; report in
`docs/analiza.html` after `magazyn run`):

- six forecasting models compared by rolling origin; the capital each needs for
  the same fill rate (the selected forecasts need 15.4% less stock than a
  13-week moving average, 95% CI 13.5% to 17.2%);
- safety stock from out-of-sample forecast errors with split-conformal
  quantiles; a nominal 95% covered 94.1% in the test year;
- service levels per product chosen by a solver (multiple-choice knapsack,
  HiGHS) under a capital budget;
- how often models need retraining, after Zanotti (2026): once a year for the
  global model, every 8 weeks for ETS;
- demand hidden behind stock-outs on FreshRetailNet-50K: recovered demand is
  23.4% above recorded sales.

`checks/verify_headline.py` recomputes its headline numbers independently.

## Layout

```
src/magazyn/
  events.py, climate.py     calendar of history and plan year: events by rule, SNAP days, day length, radiation
  macro.py, assets/macro/   the macro-economic series as FRED served them, their checksums, the publication rule
  yearmodel.py              model rows without look-ahead, training set, fit, forecasts, fitted values
  yearshape.py              calendar effects, calendar change, the season line; the three forecasts of the weekly shape averaged
  orderplan.py              plan rule, spread of demand, expected and realised effect, money, the plan by month
  segments.py               ABC classes and demand patterns
  planrun.py                the plan end to end: tests, final model, bound, shape, accuracy, segments, results/plan.json
  workbench.py              records of calibrations, the comparison, the step that makes one the app's input, the workbench page
  templates/workbench.html, workbench.js    the workbench (its styles are the app's, taken at build time)
  planapp.py, templates/app.html, app.i18n.js, app.core.js, app.views.js    the app
  templates/app.xlsx.js     the purchase list as an Excel workbook, written in the browser without a library
  data.py                   M5 files -> weekly panel
  pipeline.py, forecast.py, inventory.py, optimize.py, study.py, stockouts.py, ...   the technical analysis
  cli.py                    magazyn plan | app | calibrate | compare | keep | promote | workbench | run | study | stockouts | report | check
tests/                      local and global tests; tests/data/calendar.csv is the real M5 calendar
checks/                     verify_plan.py, verify_app.py, verify_workbench.py, approaches.py, fetch_macro.py, sample_size.py,
                            alternatives.py, verify_headline.py
.github/workflows/          tests.yml (every push), recalibrate.yml (one recalibration, started by hand),
                            macro.yml (the macro-economic files against FRED, started by hand)
docs/                       the app and the workbench (GitHub Pages serves this folder)
results/                    plan.json, plan_products.csv, plan_weeks.csv, plan_months.csv, calibrations/ (the stamped records),
                            sample_size.json, alternatives.json
```

## Licences

Code: MIT (see [LICENSE](LICENSE)). Data: M5 Forecasting Accuracy dataset
(Zenodo record 12636070) and FreshRetailNet-50K (Hugging Face,
Dingdong-Inc/FreshRetailNet-50K), both CC BY 4.0. The sales and price files
are not included; `tests/data/calendar.csv` is the M5 calendar file,
unchanged, and the app in `docs/` holds weekly figures derived from the M5
files. Typefaces: Instrument Sans (the app) and Barlow (the technical
report), SIL Open Font License 1.1
(`src/magazyn/assets/fonts/OFL-InstrumentSans.txt`, `OFL-Barlow.txt`). The
macro-economic series in `src/magazyn/assets/macro` are data of the U.S.
Bureau of Labor Statistics and the U.S. Energy Information Administration,
retrieved from FRED, Federal Reserve Bank of St. Louis, which marks them
"Public Domain: Citation Requested"; they are cited in the workbench and,
when its input uses them, in the app. The app is an independent project on
public data and is not a Walmart product.
