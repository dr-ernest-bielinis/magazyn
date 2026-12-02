# Magazyn

[![tests](https://github.com/dr-ernest-bielinis/magazyn/actions/workflows/tests.yml/badge.svg)](https://github.com/dr-ernest-bielinis/magazyn/actions/workflows/tests.yml)

**Open the app: <https://dr-ernest-bielinis.github.io/magazyn/>** (Polish and English, nothing to install).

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
  and every week in which the new calendar (holidays, SNAP benefit days, the
  Christmas closure) moves sales.
- **Segments**: ABC value class by demand pattern, with advice on how to order
  each segment.
- **Products**: every product with its plan, range and history.
- **Accuracy and method**: the model on the whole past, the back-test, which
  model it is, its equations step by step, every measure explained, the
  literature.

Every number has two doors. The **i** circle says what it means for the client
and lists the products behind it. The **?** shows how it was computed, with
the equations and the sources.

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
| Order less | 920 | -110,892 | **USD 166,749 less** | USD 35,229 at risk |
| Order more | 1,377 | +108,277 | USD 90,372 more | **USD 75,245 more** |
| No change (within 5% or one unit) | 741 | | | |
| New in the plan (less than a year on sale) | 10 | | | |

*Unsold stock* is the purchase cost of goods expected to be left at the end of
the year. *Margin* is the gross margin on the difference in expected sales.
Both sides together: USD 40,016 more margin with USD 76,377 less stock.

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

The model says how much of every product sells in the year. The weeks of the
year just ended show the rhythm of the store, but on last year's calendar. The
plan line joins the two, department by department:

1. A regression of weekly sales on the season curve, SNAP days, the closed day,
   30 event flags and the weeks around the six largest holidays gives the
   calendar effects (event effects are shrunk).
2. For every week of the plan year, the effect of its calendar is divided by
   the effect of the calendar of the same week a year earlier. The ratio is
   exactly 1 where nothing differs. In 29 weeks it moves the store's plan by 1%
   or more: +14.7% in the week of 17 December 2016 (the Christmas closure moves
   to the next Walmart week) and -10.2% in the week after it.
3. Last year's weeks times that change, scaled to the model's yearly total, are
   averaged with the model's own weekly curve (equal weights, not tuned).
4. Every product keeps its own curve from the model, scaled week by week so
   that the products add up to the line of their department.

On the eight test years the mean weekly error of store sales was 4.51% for the
model alone, 4.57% for last year's weeks on the old calendar, 4.53% on the new
calendar, and 4.44% for the plan line.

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
| R², yearly quantity per product | | 95.1% | **87.3%** (83.9% to 88.8% in the eight tests) | |
| R², products with a full year of history | | | 87.2% | 83.1% |
| Weighted error, yearly quantity per product | | 21.8% | 27.2% | |
| Weighted error, products with a full year | | | 27.0% | 30.5% |
| Mean weekly error of store sales (MAPE) | 1.9% | 3.2% | 4.4% | |
| R² of weekly store sales | 96.5% | | see below | |
| Error of yearly store sales | | 0.7% | 2.2% | |

R² is reported where the plan makes its decision: units per product per year.
For the weekly sales of the whole store a year ahead the app reports the
percentage error. The weeks of one year lie only 6.4% from their own mean on
average, so a mean error of 4.4% leaves an R² of 0.31 (-0.04 to 0.54 in the
eight tests); no model forecasts the week-to-week noise of a store a year in
advance. The fit over five years reaches 96.5% because sales grow by 40% in
that time, so there is far more to explain, and the model sees the week
before.

## Stress test: the training sample and the bound

`checks/sample_size.py` refits the last test (the plan for the final 52 weeks,
by a model that knows nothing of them) with half, the same and twice the share
of long-horizon training rows, and measures each fit as the model returns it
and with the bound on weekly forecasts. Results in `results/sample_size.json`:

| Training rows | As returned: R² of yearly quantities | Weighted error | Weekly store error | With the bound: R² | Weighted error | Weekly store error | Weekly forecasts bounded |
|---|---|---|---|---|---|---|---|
| half the sample: 1,080,670 | 89.6% | 26.2% | 4.0% | 89.6% | 26.2% | 4.0% | 12 of 1 product |
| the pipeline's sample: 1,695,817 | 88.8% | 26.6% | 3.7% | 88.8% | 26.6% | 3.7% | none |
| twice the sample: 2,926,978 | below zero (-194.9) | 83.4% | 56.8% | 87.3% | 26.8% | 3.8% | 60 of 2 products |

The plan tested here starts on 23 May 2015 and covers 3,008 products. The size
of the sample is not what limits the model: half the rows do as well as all of
them, and with the bound the three fits give 89.6%, 88.8% and 87.3%. But the
fit with twice the rows returned one absurd forecast as it came out of the
model: 754,834 units for a product that then sold 960 (FOODS_1_204:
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
```

The app starts in Polish or English after the browser's language; the switch
is in the header (`?lang=pl` or `?lang=en` in the address forces one).

## Publish it

The app is a static page: `docs/index.html` holds its data, its typeface and
its script, and loads nothing from the network. GitHub Pages serves it free of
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
| Shape of the year | Last year's weeks on the new calendar averaged with the model, equal weights; products scaled to their department's line | Wang et al. (2023); Claeskens et al. (2016); Athanasopoulos et al. (2009) |
| Fit, training and test | Final model on all weeks; fitted values one week ahead; its yearly plans from 16 origins of the past. Test by rolling origin: 8 origins, 13 weeks apart, each planning 52 weeks it has not seen | Hyndman & Athanasopoulos (2021); Tashman (2000); Bergmeir & Benítez (2012) |
| Accuracy | R² and weighted error of yearly quantities per product; MAPE of weekly store totals | Hyndman & Koehler (2006); Kolassa (2016) |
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
  on: features, training rows, a whole test, the calendar effects of a test
  and the bound on forecasts; a test enforces each of the five.
- **Fit, training and test are three numbers, never one.** The tile shows
  training and test side by side; the fit is drawn and labelled as a fit.
- **The benchmark is always next to the model**: ordering as last year reaches
  an R² of 83.1% where the model reaches 87.2%.
- **Money is an expectation over the demand spread seen in the tests**, shown
  with its other side, and checked against what the same rule realised in the
  tested years, including where it did worse than expected.
- **One source for every number.** The app adds up published values; a browser
  check compares its tiles, lists, tables, charts and downloads with
  `plan.json` in both languages (more than 800 checks at four screen widths and
  in both colour schemes). The Excel workbook of the purchase list is
  downloaded and compared cell by cell.
- **A second implementation.** `checks/verify_plan.py` rebuilds 164 numbers and
  arrays from the raw files in its own code, without importing the package:
  the weekly sales, the bound on forecasts, the calendar regression, the shape
  of the year, the plan, the plan by month, the segments, the money, the
  accuracy on tests and on the whole past, the fit and the count of training
  rows.
- **The model is stress-tested, and what broke is written down.** See the
  stress test above.
- **What a group of variables adds is measured, not assumed.** Scrambling the
  event flags does not worsen the last test: recurring events are already
  visible in the sales of the same weeks a year earlier. The app says so.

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
  yearmodel.py              model rows without look-ahead, training set, fit, forecasts, fitted values
  yearshape.py              calendar effects, calendar change, last year on the new calendar averaged with the model
  orderplan.py              plan rule, spread of demand, expected and realised effect, money, the plan by month
  segments.py               ABC classes and demand patterns
  planrun.py                the plan end to end: tests, final model, bound, shape, accuracy, segments, results/plan.json
  planapp.py, templates/app.html, app.i18n.js, app.core.js, app.views.js    the app
  templates/app.xlsx.js     the purchase list as an Excel workbook, written in the browser without a library
  data.py                   M5 files -> weekly panel
  pipeline.py, forecast.py, inventory.py, optimize.py, study.py, stockouts.py, ...   the technical analysis
  cli.py                    magazyn plan | app | run | study | stockouts | report | check
tests/                      local and global tests; tests/data/calendar.csv is the real M5 calendar
checks/                     verify_plan.py, verify_app.py, sample_size.py, verify_headline.py
docs/                       the app (GitHub Pages serves this folder)
results/                    plan.json, plan_products.csv, plan_weeks.csv, plan_months.csv, sample_size.json
```

## Licences

Code: MIT (see [LICENSE](LICENSE)). Data: M5 Forecasting Accuracy dataset
(Zenodo record 12636070) and FreshRetailNet-50K (Hugging Face,
Dingdong-Inc/FreshRetailNet-50K), both CC BY 4.0. The sales and price files
are not included; `tests/data/calendar.csv` is the M5 calendar file,
unchanged, and the app in `docs/` holds weekly figures derived from the M5
files. Typefaces: Instrument Sans (the app) and Barlow (the technical
report), SIL Open Font License 1.1
(`src/magazyn/assets/fonts/OFL-InstrumentSans.txt`, `OFL-Barlow.txt`). The app
is an independent project on public data and is not a Walmart product.
