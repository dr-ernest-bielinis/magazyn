"use strict";
/* Magazyn: the workbench of the model.
   The page shows the records of the calibrations measured so far and writes the configuration of a new run.
   It computes nothing: every number comes from a record, and a record is an extract of results that a second
   implementation reproduced. A run is started on GitHub; merging its proposal is the approval. */
const W = JSON.parse(document.getElementById("data").textContent);
const RECORDS = W.records, OPT = W.options;
const NOW = RECORDS.find(r => r.id === W.selected);
const NB = "\u00a0", MINUS = "−", DASH = "–";
const VIEWS = ["now", "approaches", "new", "how"];

const state = {
  lang: "pl", theme: "light", view: "now", sort: "year_chosen", desc: true, question: "all",
  pick: { learner: NOW.learner, groups: [...NOW.groups], line: [...NOW.line], publish: false },
};
const L = (pl, en) => (state.lang === "pl" ? pl : en);
const pick = pair => pair[state.lang === "pl" ? 0 : 1];

/* ---------------------------------------------------------------- formats */
const formats = {};
function nf(digits) {
  const key = state.lang + digits;
  if (!formats[key]) {
    const locale = state.lang === "pl" ? "pl-PL" : "en-US";
    const opts = { minimumFractionDigits: digits, maximumFractionDigits: digits };
    try { formats[key] = new Intl.NumberFormat(locale, { ...opts, useGrouping: "always" }); }
    catch (e) { formats[key] = new Intl.NumberFormat(locale, opts); }
  }
  return formats[key];
}
const tidy = s => s.replace(/^-/, MINUS).replace(/[\u00a0\u202f]/g, NB);
const missing = v => v == null || !Number.isFinite(v);  // a value the data cannot give is shown as a dash
const F = {
  int: v => (missing(v) ? DASH : tidy(nf(0).format(Math.round(v) + 0))),
  dec: (v, d = 1) => (missing(v) ? DASH : tidy(nf(d).format(v))),
  pct: (v, d = 1) => (missing(v) ? DASH : tidy(nf(d).format(v * 100)) + "%"),
  points: v => (missing(v) ? DASH : (v > 0 ? "+" : "") + tidy(nf(1).format(v * 100)) + NB + L("pkt proc.", "pp")),
  signedDec: (v, d = 1) => (missing(v) ? DASH : (v > 0 ? "+" : "") + tidy(nf(d).format(v))),
  signedPct: (v, d = 1) => (missing(v) ? DASH : (v > 0 ? "+" : "") + tidy(nf(d).format(v * 100)) + "%"),
};
function plForm(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  return n === 1 ? one : (b >= 2 && b <= 4 && !(a >= 12 && a <= 14)) ? few : many;
}
const nOf = (n, pl, en) => F.int(n) + NB + L(plForm(n, ...pl), n === 1 ? en[0] : en[1]);
const nProducts = n => nOf(n, ["produkt", "produkty", "produktów"], ["product", "products"]);
const nFolds = n => nOf(n, ["fold", "foldy", "foldów"], ["fold", "folds"]);
const nPredictors = n => nOf(n, ["predyktor", "predyktory", "predyktorów"], ["predictor", "predictors"]);
const inGroups = n => L(`w${NB}${F.int(n)}${NB}${n === 1 ? "grupie" : "grupach"}`, `in ${F.int(n)}${NB}${n === 1 ? "group" : "groups"}`);
const nWeeks = n => nOf(n, ["tydzień", "tygodnie", "tygodni"], ["week", "weeks"]);
const nCalibrations = n => nOf(n, ["kalibracja", "kalibracje", "kalibracji"], ["calibration", "calibrations"]);
const iso = s => { const [y, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); };
const two = v => String(v).padStart(2, "0");
const dNum = d => L(`${two(d.getUTCDate())}.${two(d.getUTCMonth() + 1)}.${d.getUTCFullYear()}`,
  `${d.getUTCDate()}${NB}${NAMES.months.short[d.getUTCMonth()][1]} ${d.getUTCFullYear()}`);
const dLong = d => `${d.getUTCDate()}${NB}${L(NAMES.months.gen[d.getUTCMonth()], NAMES.months.long[d.getUTCMonth()])} ${d.getUTCFullYear()}`;
const span = (a, b) => `${dNum(iso(a))} ${DASH} ${dNum(iso(b))}`;

/* ---------------------------------------------------------------- DOM helpers */
const SVG = "http://www.w3.org/2000/svg";
const $ = id => document.getElementById(id);
function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "text") e.textContent = v; else if (k === "html") e.innerHTML = v; else if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat(3)) if (k != null && k !== false) e.append(k);
  return e;
}
function fill(el, ...kids) { el.replaceChildren(...kids.flat(3).filter(k => k != null && k !== false)); return el; }
const ICONS = {
  now: '<circle cx="10" cy="10" r="7"/><path d="m6.8 10.2 2.2 2.2 4.2-4.6"/>',
  approaches: '<path d="M3.5 16.5V9M8 16.5V4M12.5 16.5v-6M17 16.5V7"/>',
  new: '<path d="M4 6h7M15 6h1M4 14h1M9 14h7"/><circle cx="13" cy="6" r="2"/><circle cx="7" cy="14" r="2"/>',
  how: '<path d="M4 4.5h12M4 10h12M4 15.5h7"/><circle cx="15" cy="15.5" r="1.4"/>',
  close: '<path d="m5 5 10 10M15 5 5 15"/>',
  sun: '<circle cx="10" cy="10" r="3.4"/><path d="M10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M4.7 15.3l1.4-1.4M13.9 6.1l1.4-1.4"/>',
  moon: '<path d="M16.5 11.6A6.8 6.8 0 0 1 8.4 3.5a6.8 6.8 0 1 0 8.1 8.1z"/>',
  open: '<path d="M8 4.5H4.5v11h11V12M11.5 4.5h4v4M15.5 4.5 9 11"/>',
  copy: '<rect x="7" y="7" width="9.5" height="9.5" rx="2"/><path d="M13 7V5.5a2 2 0 0 0-2-2H5.5a2 2 0 0 0-2 2V11a2 2 0 0 0 2 2H7"/>',
  up: '<path d="M10 16V4.5M5.5 9 10 4.5 14.5 9"/>',
  down: '<path d="M10 4v11.5M5.5 11l4.5 4.5 4.5-4.5"/>',
  save: '<path d="M10 3.5v9M6 9l4 4 4-4M4 16.5h12"/>',
  client: '<rect x="3" y="3" width="6" height="6" rx="1.5"/><rect x="11" y="3" width="6" height="6" rx="1.5"/><rect x="3" y="11" width="6" height="6" rx="1.5"/><rect x="11" y="11" width="6" height="6" rx="1.5"/>',
};
function icon(name, size) {
  const e = document.createElementNS(SVG, "svg");
  e.setAttribute("class", "ic"); e.setAttribute("viewBox", "0 0 20 20"); e.setAttribute("aria-hidden", "true");
  e.innerHTML = ICONS[name];
  if (size) { e.style.width = size + "px"; e.style.height = size + "px"; }
  return e;
}
const para = html => h("p", { html });
const codeBox = (id, text, style) => h("div", { class: "code", id, style }, ...text.split(/(?<=[;,])/).flatMap((piece, k) => (k ? [h("wbr"), piece] : [piece])));
const head3 = text => h("h3", { text });
function table(headers, rows, leftCols = 1, cls = "plain") {
  return h("div", { class: "scroll-x" }, h("table", { class: cls },
    h("thead", {}, h("tr", {}, ...headers.map((t, j) => h("th", { class: (j < leftCols ? "l wrap " : "") + "two", text: t })))),
    h("tbody", {}, ...rows.map(r => h("tr", {}, ...r.map((c, j) => h("td", { class: j < leftCols ? "l wrap" : null }, c)))))));
}
function card(title, sub, ...body) {
  return h("section", { class: "card" },
    h("header", {}, h("div", { class: "t" }, h("h2", { text: title }), sub ? h("p", { class: "sub", html: sub }) : null)), ...body);
}

/* ---------------------------------------------------------------- files made in the browser */
function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = h("a", { href: url, download: name, style: "display:none" });
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
/* The registry as a table for further work: one row per calibration, full precision, dot decimals, comma separated. */
const CSV_COLUMNS = [
  ["id", r => r.id], ["learner", r => r.learner], ["groups", r => r.groups.join("+")], ["line", r => r.line.join("+")], ["predictors", r => r.model.features],
  ["r2_product_year_validation", r => r.accuracy.year.choice.chosen], ["r2_product_year_holdout", r => r.accuracy.year.choice.confirmed],
  ["r2_store_week_validation", r => r.accuracy.week.choice.chosen], ["r2_store_week_holdout", r => r.accuracy.week.choice.confirmed],
  ["r2_product_year_all_folds", r => r.accuracy.year.test_r2], ["wape_product_year_all_folds", r => r.accuracy.year.test_wape],
  ["r2_product_month_all_folds", r => r.accuracy.month.test_r2], ["r2_product_year_in_sample", r => r.accuracy.year.train_r2],
  ["plan_units", r => r.plan.units], ["production", r => (r.id === W.selected ? 1 : 0)], ["deployable", r => (r.blocked.length ? 0 : 1)],
  ["verified_values", r => r.checks.verify_plan.comparisons], ["mismatches", r => r.checks.verify_plan.differences],
  ["computed", r => r.generated], ["version", r => r.version], ["settings", r => r.code],
];
function registryCsv(rows) {
  const cell = v => (v == null ? "" : /[",\r\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  return [CSV_COLUMNS.map(c => c[0]), ...rows.map(r => CSV_COLUMNS.map(c => c[1](r)))].map(row => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

/* ---------------------------------------------------------------- drawer */
const drawer = $("drawer"), veil = $("veil");
let lastFocus = null;
function openDrawer(cfg) {
  if (!drawer.classList.contains("on")) lastFocus = document.activeElement;
  $("drTitle").textContent = cfg.title;
  $("drSub").textContent = cfg.sub || "";
  fill($("drBody"), ...cfg.body().flat(3).filter(Boolean));
  $("drBody").scrollTop = 0;
  drawer.classList.add("on"); veil.classList.add("on"); drawer.setAttribute("aria-hidden", "false");
  $("drClose").focus({ preventScroll: true });
}
function closeDrawer() {
  drawer.classList.remove("on"); veil.classList.remove("on"); drawer.setAttribute("aria-hidden", "true");
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus({ preventScroll: true });
}
veil.addEventListener("click", closeDrawer);
$("drClose").addEventListener("click", closeDrawer);
document.addEventListener("keydown", e => { if (e.key === "Escape" && drawer.classList.contains("on")) closeDrawer(); });

/* ---------------------------------------------------------------- names
   Every pair is [Polish, English]. The page is written for the person who calibrates the model: the terms are
   those of the trade (folds, validation, hold-out, in-sample), and a statement of an outcome is built from a record. */
const LEARNER = {
  boosting_poisson: {
    name: ["Gradient boosting drzew, strata Poissona", "Gradient-boosted trees, Poisson loss"],
    say: ["Histogramowy gradient boosting drzew z dewiancją Poissona i łączem logarytmicznym. Nieliniowości i interakcje predyktorów bez specyfikacji; stała liczba iteracji, bez wczesnego zatrzymania.",
      "Histogram-based gradient boosting of trees with the Poisson deviance and a log link. Non-linearities and interactions of the predictors need no specification; a fixed number of iterations, no early stopping."],
    refs: ["gbm", "trees", "sklearn"],
  },
  boosting_squared: {
    name: ["Gradient boosting drzew, strata kwadratowa", "Gradient-boosted trees, squared loss"],
    say: ["Te same drzewa i hiperparametry ze stratą kwadratową, bez funkcji łączącej; prognoza ujemna jest obcinana do zera. Ablacja funkcji straty.",
      "The same trees and hyperparameters with the squared loss and no link function; a negative forecast is clipped at zero. An ablation of the loss function."],
    refs: ["gbm", "sklearn"],
  },
  glm_poisson: {
    name: ["GLM Poissona z karą L2", "Poisson GLM with an L2 penalty"],
    say: ["Uogólniony model liniowy: rozkład Poissona, łącze logarytmiczne, kara grzbietowa. Predyktory liczbowe: imputacja medianą ze wskaźnikiem braku, winsoryzacja, standaryzacja; kategoryczne: kodowanie one-hot. Parametry przekształceń pochodzą wyłącznie ze zbioru uczącego. Liniowy punkt odniesienia dla drzew.",
      "A generalised linear model: Poisson distribution, log link, ridge penalty. Numeric predictors: median imputation with a missing indicator, winsorising, standardisation; categorical ones: one-hot encoding. The parameters of every transformation come from the training set only. The linear baseline for the trees."],
    refs: ["glm", "ridge", "sklearn"],
  },
};
const MEMBER = {
  model: { name: ["krzywa modelu", "model curve"],
    say: ["prognozy tygodniowe modelu zsumowane w dziale", "the model's weekly forecasts summed over the department"] },
  copy: { name: ["poprzedni rok na kalendarzu roku planu", "last year on the plan-year calendar"],
    say: ["sprzedaż działu z poprzednich 52 tygodni pomnożona przez zmianę efektów kalendarza (wydarzenia, dni SNAP, dni zamknięcia) i przeskalowana do rocznej sumy modelu",
      "the department's sales of the previous 52 weeks times the change of the calendar effects (events, SNAP days, closed days), scaled to the model's yearly total"] },
  season: { name: ["linia sezonu", "season line"],
    say: ["prognoza regresji harmonicznej ze zmiennymi kalendarza (kara grzbietowa na efektach wydarzeń), estymowanej na całej historii działu: udziały tygodni w rocznej sumie modelu",
      "the forecast of a harmonic regression with calendar variables (ridge penalty on the event effects), estimated on the department's whole history: weekly shares of the model's yearly total"] },
};
/* What every group of predictors holds; the lists follow yearmodel.GROUPS and macro.NAMES. */
const GROUP = {
  level: { short: ["poziom i trend", "level and trend"],
    say: ["poziom (średnia tygodniowa z 52 tyg.), średnie z 4, 13 i 26 tyg. oraz dwa ostatnie tygodnie względem poziomu, dynamika rok do roku (rok, kwartał), udział tygodni bez sprzedaży, współczynnik zmienności, wiek produktu, tygodnie od ostatniej sprzedaży, dynamika działu i sklepu",
      "level (weekly mean of 52 weeks), means of 4, 13 and 26 weeks and the last two weeks relative to the level, year-on-year growth (year, quarter), share of weeks without a sale, coefficient of variation, product age, weeks since the last sale, growth of the department and of the store"] },
  assortment: { short: ["cena i asortyment", "price and assortment"],
    say: ["logarytm ceny, cena względem mediany działu, dział i kategoria (zmienne kategoryczne)", "log price, price relative to the department median, department and category (categorical)"] },
  season: { short: ["sezon", "season"],
    say: ["sprzedaż w tym samym tygodniu rok wcześniej (okna 1, 3, 5 i 13 tyg.) i dwa lata wcześniej, to samo dla działu i sklepu, położenie tygodnia sprzed roku względem głównych świąt, dzień roku, harmoniczne roku, miesiąc, horyzont",
      "sales in the same week a year earlier (windows of 1, 3, 5 and 13 weeks) and two years earlier, the same for the department and the store, the position of last year's week relative to the major holidays, day of the year, yearly harmonics, month, horizon"] },
  climate: { short: ["klimat", "climate"],
    say: ["długość dnia, promieniowanie pozaziemskie i zmiana długości dnia na szerokości geograficznej sklepu (FAO-56); wielkości deterministyczne, bez prognozy pogody",
      "day length, extraterrestrial radiation and the change of day length at the store's latitude (FAO-56); deterministic quantities, no weather forecast"] },
  events: { short: ["święta i wydarzenia", "holidays and events"],
    say: ["wskaźnik każdego wydarzenia kalendarza M5, liczba wydarzeń według typu, położenie tygodnia względem głównych świąt, dni zamknięcia sklepu",
      "one indicator per event of the M5 calendar, event counts by type, the week's position relative to the major holidays, days the store is closed"] },
  calendar: { short: ["kalendarz", "calendar"],
    say: ["dni SNAP w tygodniu docelowym i w tym samym tygodniu rok wcześniej, dzień miesiąca", "SNAP days in the target week and in the same week a year earlier, day of the month"] },
  macro: { short: ["makro", "macro"],
    say: ["zmiana stopy bezrobocia rok do roku, inflacja CPI rok do roku, zmiana ceny benzyny rok do roku i kwartał do kwartału; wyłącznie wartości opublikowane przed dniem planu",
      "year-on-year change of the unemployment rate, CPI inflation year on year, change of the gasoline price year on year and quarter on quarter; only values published before the plan day"] },
};
/* The macro-economic series (names beside the titles FRED gives them) and the predictors made of them (macro.py). */
const SERIES = {
  UNRATENSA: ["stopa bezrobocia", "unemployment rate"],
  CPIAUCNS: ["wskaźnik cen konsumpcyjnych CPI-U, wszystkie pozycje", "consumer price index CPI-U, all items"],
  GASREGM: ["cena detaliczna benzyny regular", "retail price of regular gasoline"],
};
const MACRO = {
  macro_unemployment_yoy: { series: "UNRATENSA", formula: "ū[L−2..L] − ū[L−14..L−12]", show: v => F.signedDec(v * 1, 2) + NB + L("pkt proc.", "pp"),
    say: ["średnia stopa bezrobocia z trzech miesięcy do L minus ta sama średnia rok wcześniej", "mean unemployment rate of the three months to L minus the same mean a year earlier"] },
  macro_inflation_yoy: { series: "CPIAUCNS", formula: "CPI[L] / CPI[L−12] − 1", show: v => F.signedPct(v, 2),
    say: ["wskaźnik cen miesiąca L względem wskaźnika sprzed dwunastu miesięcy, minus 1", "the price index of month L over the index twelve months earlier, minus 1"] },
  macro_fuel_yoy: { series: "GASREGM", formula: "ln(P[L] / P[L−12])", show: v => F.signedDec(v, 3),
    say: ["logarytm ceny benzyny w miesiącu L względem ceny sprzed dwunastu miesięcy", "log of the gasoline price in month L over the price twelve months earlier"] },
  macro_fuel_quarter: { series: "GASREGM", formula: "ln(P̄[L−2..L] / P̄[L−5..L−3])", show: v => F.signedDec(v, 3),
    say: ["logarytm średniej ceny z trzech miesięcy do L względem średniej z trzech poprzednich", "log of the mean price of the three months to L over the mean of the three before them"] },
};
const REFS = {
  m5: ["Makridakis S., Spiliotis E., Assimakopoulos V. (2022). M5 accuracy competition: Results, findings, and conclusions. International Journal of Forecasting, 38(4), 1346–1364.", "https://doi.org/10.1016/j.ijforecast.2021.11.013"],
  gbm: ["Friedman J.H. (2001). Greedy function approximation: A gradient boosting machine. The Annals of Statistics, 29(5), 1189–1232.", "https://doi.org/10.1214/aos/1013203451"],
  sklearn: ["Pedregosa F., Varoquaux G., Gramfort A., Michel V., Thirion B., Grisel O., Blondel M., Prettenhofer P., Weiss R., Dubourg V., Vanderplas J., Passos A., Cournapeau D., Brucher M., Perrot M., Duchesnay É. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.", "https://jmlr.org/papers/v12/pedregosa11a.html"],
  trees: ["Januschowski T., Wang Y., Torkkola K., Erkkilä T., Hasson H., Gasthaus J. (2022). Forecasting with trees. International Journal of Forecasting, 38(4), 1473–1481.", "https://doi.org/10.1016/j.ijforecast.2021.10.004"],
  glm: ["Nelder J.A., Wedderburn R.W.M. (1972). Generalized linear models. Journal of the Royal Statistical Society, Series A, 135(3), 370–384.", "https://doi.org/10.2307/2344614"],
  ridge: ["Hoerl A.E., Kennard R.W. (1970). Ridge regression: Biased estimation for nonorthogonal problems. Technometrics, 12(1), 55–67.", null],
  combo: ["Wang X., Hyndman R.J., Li F., Kang Y. (2023). Forecast combinations: An over 50-year review. International Journal of Forecasting, 39(4), 1518–1547.", "https://doi.org/10.1016/j.ijforecast.2022.11.005"],
  puzzle: ["Claeskens G., Magnus J.R., Vasnev A.L., Wang W. (2016). The forecast combination puzzle: A simple theoretical explanation. International Journal of Forecasting, 32(3), 754–762.", "https://doi.org/10.1016/j.ijforecast.2015.12.005"],
  tashman: ["Tashman L.J. (2000). Out-of-sample tests of forecasting accuracy: An analysis and review. International Journal of Forecasting, 16(4), 437–450.", "https://doi.org/10.1016/S0169-2070(00)00065-0"],
  cv: ["Bergmeir C., Benítez J.M. (2012). On the use of cross-validation for time series predictor evaluation. Information Sciences, 191, 192–213.", "https://doi.org/10.1016/j.ins.2011.12.028"],
};
/* The macro-economic series are cited as FRED asks: agency, title, series, database, address, day of retrieval. */
const fredCitation = s => `${s.source}, ${s.title} [${s.id}], ${L("pobrano z", "retrieved from")} FRED, Federal Reserve Bank of St. Louis; ${s.page}, ${dLong(iso(W.macro.retrieved))}.`;
const refItem = k => h("li", {}, REFS[k][0], REFS[k][1] ? [" ", h("a", { href: REFS[k][1], target: "_blank", rel: "noopener", text: L("otwórz", "open") })] : null);
const refs = (...keys) => [head3(L("Literatura", "References")), h("ol", { class: "refs" }, ...keys.map(refItem))];

const learnerName = key => pick(LEARNER[key].name);
const upper = text => text.replace(/^./, c => c.toUpperCase());
const groupName = key => upper(pick(GROUP[key].short));
const ALL_GROUPS = Object.keys(OPT.groups), BASE_GROUPS = ALL_GROUPS.filter(g => OPT.base.includes(g));
function groupsText(groups) {
  const out = BASE_GROUPS.filter(g => !groups.includes(g)), extra = ALL_GROUPS.filter(g => !BASE_GROUPS.includes(g) && groups.includes(g));
  const plus = extra.map(g => " + " + pick(GROUP[g].short)).join("");
  if (out.length === BASE_GROUPS.length) return L("predyktory: ", "predictors: ") + extra.map(g => pick(GROUP[g].short)).join(" + ");
  if (!out.length) return L(`predyktory: ${BASE_GROUPS.length} grup bazowych`, `predictors: the ${BASE_GROUPS.length} base groups`) + plus;
  const withExtra = extra.length ? L("; dodatkowo: ", "; added: ") + extra.map(g => pick(GROUP[g].short)).join(", ") : "";
  return L(`predyktory bazowe bez: ${out.map(g => GROUP[g].short[0]).join(", ")}`, `base predictors without: ${out.map(g => GROUP[g].short[1]).join(", ")}`) + withExtra;
}
function lineText(line) {
  if (line.length === OPT.members.length) return L(`profil tygodniowy: średnia ${line.length} prognoz`, `weekly profile: mean of ${line.length} forecasts`);
  return L("profil tygodniowy: ", "weekly profile: ") + line.map(m => pick(MEMBER[m].name)).join(" + ");
}
const variablesOf = groups => groups.reduce((n, g) => n + OPT.groups[g], 0);
const codeOf = p => `learner=${p.learner};groups=${ALL_GROUPS.filter(g => p.groups.includes(g)).join(",")};line=${OPT.members.filter(m => p.line.includes(m)).join(",")}`;
// what keeps a configuration out of the client app: the questions the pipeline asks (planrun.publishable)
const blockedOf = p => [p.learner !== OPT.client.learner && "learner", OPT.members.filter(m => p.line.includes(m)).join() !== OPT.client.line.join() && "line",
  p.groups.some(g => !OPT.client.groups.includes(g)) && "variables"].filter(Boolean);
const recordOf = code => RECORDS.find(r => r.code === code);
const isNow = r => r.id === W.selected;
const stateName = () => ({ CA: L("Kalifornia", "California"), TX: L("Teksas", "Texas"), WI: "Wisconsin" }[NOW.data.state] || NOW.data.state);
const githubRun = () => `https://github.com/${W.repository}/actions/workflows/${W.workflow}`;
const blockedText = blocked => [
  blocked.includes("learner") && L("Bramka wdrożenia: aplikacja klienta dokumentuje gradient boosting ze stratą Poissona (równania, karta modelu). Inny estymator pozostaje eksperymentem do czasu dodania jego dokumentacji w aplikacji klienta.",
    "Deployment gate: the client app documents gradient boosting with the Poisson loss (equations, model card). Another estimator stays an experiment until the client app has its documentation."),
  blocked.includes("line") && L("Bramka wdrożenia: aplikacja klienta dokumentuje profil tygodniowy jako średnią trzech prognoz. Inny skład pozostaje eksperymentem.",
    "Deployment gate: the client app documents the weekly profile as the mean of three forecasts. Another composition stays an experiment."),
  blocked.includes("variables") && L("Bramka wdrożenia: aplikacja klienta nie dokumentuje jednej z wybranych grup predyktorów. Konfiguracja pozostaje eksperymentem.",
    "Deployment gate: the client app does not document one of the selected predictor groups. The configuration stays an experiment."),
].filter(Boolean).join(" ");

/* ---------------------------------------------------------------- measures of a record */
const CHOICE = NOW.tests.choice_folds, N_TESTS = NOW.tests.folds.length;
const FOLD_STEP = N_TESTS > 1 ? NOW.tests.folds[1].origin - NOW.tests.folds[0].origin : null;
const choiceSpan = () => span(NOW.tests.folds[0].plan_start, NOW.tests.folds[CHOICE - 1].plan_start);
const laterSpan = () => span(NOW.tests.folds[CHOICE].plan_start, NOW.tests.folds[N_TESTS - 1].plan_start);
const M = {  // the names of the measures, one wording everywhere
  year: () => L("R² · produkt × rok", "R² · product-year"), month: () => L("R² · produkt × miesiąc", "R² · product-month"),
  week: () => L("R² · sklep × tydzień", "R² · store-week"), valid: () => L("walidacja", "validation"), hold: () => "hold-out", inSample: () => "in-sample",
  InSample: () => "In-sample",  // at the start of a sentence or in a header
};
const COLUMNS = [
  { key: "year_chosen", get: r => r.accuracy.year.choice.chosen },
  { key: "year_later", get: r => r.accuracy.year.choice.confirmed },
  { key: "week_chosen", get: r => r.accuracy.week.choice.chosen },
  { key: "week_later", get: r => r.accuracy.week.choice.confirmed },
  { key: "month_test", get: r => r.accuracy.month.test_r2 },
  { key: "year_train", get: r => r.accuracy.year.train_r2 },
  { key: "plan", get: r => r.plan.units },
];
const column = key => COLUMNS.find(c => c.key === key);
/* The registry can be narrowed to one ablation: the calibrations that differ from production in one choice only. */
const same = (a, b) => a.join() === b.join();
const QUESTIONS = {
  all: { name: () => L("Wszystkie", "All"), keep: () => true },
  learner: { name: () => L("Algorytm", "Algorithm"), keep: r => same(r.groups, NOW.groups) && same(r.line, NOW.line) },
  groups: { name: () => L("Predyktory", "Predictors"), keep: r => r.learner === NOW.learner && same(r.line, NOW.line) },
  line: { name: () => L("Profil tygodniowy", "Weekly profile"), keep: r => r.learner === NOW.learner && same(r.groups, NOW.groups) },
};
const asked = () => RECORDS.filter(QUESTIONS[state.question].keep);
function sortedRecords() {
  const get = column(state.sort).get;
  return asked().sort((a, b) => ((get(b) ?? -Infinity) - (get(a) ?? -Infinity)) * (state.desc ? 1 : -1) || a.id.localeCompare(b.id));
}
const bestOf = (key, among = RECORDS) => among.reduce((best, r) => (column(key).get(r) > column(key).get(best) ? r : best), among[0]);
const approach = r => `${learnerName(r.learner)}; ${groupsText(r.groups)}; ${lineText(r.line)}`;

/* ---------------------------------------------------------------- pieces shared by the views */
function chips(r) {
  return [
    isNow(r) && h("span", { class: "chip now" }, h("i"), L("produkcja", "production")),
    !isNow(r) && !r.blocked.length && h("span", { class: "chip plan" }, L("wdrażalna", "deployable")),
    !isNow(r) && r.blocked.length > 0 && h("span", { class: "chip" }, L("eksperyment", "experiment")),
  ];
}
function specRows(r) {
  const s = r.model.spec, m = r.model, mono = text => h("code", { text });
  const params = s.trees != null
    ? [`max_iter=${s.trees}`, `learning_rate=${s.learning_rate}`, `max_leaf_nodes=${s.max_leaf_nodes}`, `min_samples_leaf=${s.min_samples_leaf}`, `l2_regularization=${s.l2_regularization}`, `max_bins=${s.max_bins}`, `random_state=${s.seed}`]
    : [`alpha=${s.alpha}`, `solver=${s.solver}`, `max_iter=${s.max_iter}`];
  const rows = [
    [L("Estymator", "Estimator"), s.estimator, `${s.library} ${s.version}`],
    [L("Funkcja straty", "Loss"), s.loss === "poisson" ? L("dewiancja Poissona", "Poisson deviance") : L("błąd kwadratowy", "squared error"),
      s.link === "log" ? L("łącze logarytmiczne", "log link") : L("bez łącza; prognoza ujemna obcinana do zera", "no link; a negative forecast is clipped at zero")],
    [L("Zmienna celu", "Target"), L("sprzedaż ÷ poziom", "sales ÷ level"), L("sprzedaż tygodniowa względem średniej tygodniowej produktu z 52 tyg. przed originem; waga wiersza = poziom", "weekly sales relative to the product's weekly mean of the 52 weeks before the origin; row weight = level")],
    [L("Predyktory", "Predictors"), F.int(m.features), inGroups(Object.keys(m.feature_groups).length)],
    [L("Hiperparametry", "Hyperparameters"), mono(params.join(" · ")), null, "wide"],
    s.tail != null && [L("Winsoryzacja", "Winsorising"), `${F.pct(s.tail, 1)} / ${F.pct(1 - s.tail, 1)}`, L("kwantyle zbioru uczącego, do których ściągane są wartości skrajne", "the training-set quantiles extreme values are pulled in to")],
    [L("Zbiór uczący", "Training set"), F.int(m.rows), L(`wierszy z ${F.int(m.rows_possible)} możliwych; model końcowy: wszystkie ${nWeeks(r.data.weeks)} danych`, `rows of ${F.int(m.rows_possible)} possible; final model: all ${nWeeks(r.data.weeks)} of the data`)],
    [L("Profil tygodniowy", "Weekly profile"), L(`średnia ${r.line.length} z ${OPT.members.length} prognoz`, `mean of ${r.line.length} of ${OPT.members.length} forecasts`), r.line.map(k => pick(MEMBER[k].name)).join(" + ")],
    [L("Ograniczenie prognozy", "Forecast cap"), `${F.dec(m.guard.factor, 0)} × max`, L(`krotność najwyższej sprzedaży tygodniowej produktu przed originem; aktywne w ${F.int(m.guard.test_weeks)} z ${F.int(m.guard.test_of_weeks)} prognoz tygodniowych foldów i w ${F.int(m.guard.plan_weeks)} prognozach planu`,
      `multiple of the product's highest weekly sales before the origin; binding in ${F.int(m.guard.test_weeks)} of ${F.int(m.guard.test_of_weeks)} weekly forecasts of the folds and in ${F.int(m.guard.plan_weeks)} of the plan`)],
  ].filter(Boolean);
  return h("div", { class: "facts spec" }, ...rows.map(([name, value, note, cls]) => h("div", { class: cls }, h("span", { text: name }), h("b", {}, value), note ? h("small", {}, note) : null)));
}
const importanceOf = (r, g) => (r.model.importance[g] && !missing(r.model.importance[g].product_week) ? r.model.importance[g].product_week : null);
function groupsTable(r) {
  return table([L("Grupa predyktorów", "Predictor group"), L("Predyktory", "Predictors"), L("Ważność permutacyjna", "Permutation importance")],
    Object.entries(r.model.feature_groups).map(([g, n]) => [groupName(g), F.int(n), importanceOf(r, g) == null ? DASH : F.signedPct(importanceOf(r, g), 1)]));
}
const importanceNote = r => para(L(
  `Ważność permutacyjna: względny wzrost WAPE (produkt × tydzień) prognoz najnowszego foldu po łącznej permutacji kolumn grupy między wierszami.${r.model.macro ? " Predyktory makro są stałe w obrębie jednego planu, dlatego zamiast permutacji podstawiane są ich wartości z losowych wcześniejszych dni planu." : ""}`,
  `Permutation importance: the relative rise of the WAPE (product-week) of the most recent fold's forecasts when the columns of a group are permuted jointly across rows.${r.model.macro ? " The macro predictors are constant within one plan, so their values from random earlier plan days are substituted instead of a permutation." : ""}`));
function testsTable(r, against) {
  const other = against && against.id !== r.id ? against : null;
  const head = [L("Fold: start planu", "Fold: plan start"), L("Produkty", "Products"), M.year(), other && L("produkcja", "production"), M.week(), other && L("produkcja", "production")].filter(Boolean);
  const rows = r.tests.folds.map((f, k) => [
    [h("i", { class: "mark" + (k < r.tests.choice_folds ? "" : " later") }), dNum(iso(f.plan_start))], F.int(f.n), F.pct(f.year_r2),
    other && F.pct(other.tests.folds[k].year_r2), F.pct(f.week_r2), other && F.pct(other.tests.folds[k].week_r2)].filter(c => c !== null && c !== false));
  return [table(head, rows), testsKey(r)];
}
const testsKey = r => h("div", { class: "tests-key", style: "padding-left:0;padding-top:10px" },
  h("span", {}, h("i"), `${M.valid()} (${r.tests.choice_folds})`),
  h("span", {}, h("i", { class: "later" }), `${M.hold()} (${r.tests.folds.length - r.tests.choice_folds})`));
function checksText(r) {
  const c = r.checks.verify_plan;
  return L(`Weryfikacja: niezależna reimplementacja (numpy, pandas; bez kodu pakietu) odtworzyła z surowych plików ${F.int(c.comparisons)} wartości zapisu kalibracji. Rozbieżności: ${F.int(c.differences)}.`,
    `Verification: an independent reimplementation (numpy, pandas; none of the package's code) reproduced ${F.int(c.comparisons)} values of the calibration record from the raw files. Mismatches: ${F.int(c.differences)}.`);
}
/* The macro-economic predictors of one calibration: what entered the plan, and the range the final model learned from. */
function macroTable(r) {
  const m = r.model.macro, month = s => `${s.slice(5)}.${s.slice(0, 4)}`;
  return [
    table([L("Predyktor", "Predictor"), L(`Plan ${dNum(iso(m.plan.day))}`, `Plan of ${dNum(iso(m.plan.day))}`), L("Zakres w zbiorze uczącym", "Range in the training set")],
      m.names.map((name, j) => [h("code", { text: name }), MACRO[name].show(m.plan.values[j]), `${MACRO[name].show(m.training.low[j])} ${L("do", "to")} ${MACRO[name].show(m.training.high[j])}`])),
    para(L(`Ostatni miesiąc dostępny w dniu planu: ${month(m.plan.latest_month)} (opóźnienie publikacyjne: ${m.lag_months} mies.). Źródło: ${m.database}, stan bazy z ${dNum(iso(m.retrieved))}; serie ${m.series.map(s => s.id).join(", ")}.`,
      `The latest month available on the plan day: ${month(m.plan.latest_month)} (publication lag: ${m.lag_months} months). Source: ${m.database}, vintage of ${dNum(iso(m.retrieved))}; series ${m.series.map(s => s.id).join(", ")}.`)),
  ];
}
function accuracySummary(r) {
  const a = r.accuracy, n = r.tests.folds.length;
  return para(L(
    `Wszystkie foldy (${n}), wartości łączne: ${M.year()} ${F.pct(a.year.test_r2)}, WAPE ${F.pct(a.year.test_wape)}; ${M.month()} ${F.pct(a.month.test_r2)} (${M.inSample()} ${F.pct(a.month.train_r2)}). Sklep × tydzień: MAPE ${F.pct(a.week.test_mape)}, błąd sumy rocznej ${F.pct(a.week.test_year_error)} (${M.inSample()} ${F.pct(a.week.train_year_error)}). Benchmark naiwny (ilość z poprzednich 52 tyg.) na produktach z pełnym rokiem historii: R² ${F.pct(a.year.last_year_r2)}; model na tych samych produktach: ${F.pct(a.year.comparable_r2)}.`,
    `All folds (${n}), pooled values: ${M.year()} ${F.pct(a.year.test_r2)}, WAPE ${F.pct(a.year.test_wape)}; ${M.month()} ${F.pct(a.month.test_r2)} (${M.inSample()} ${F.pct(a.month.train_r2)}). Store-week: MAPE ${F.pct(a.week.test_mape)}, error of the yearly total ${F.pct(a.week.test_year_error)} (${M.inSample()} ${F.pct(a.week.train_year_error)}). Naive benchmark (the quantity of the previous 52 weeks) on products with a full year of history: R² ${F.pct(a.year.last_year_r2)}; the model on the same products: ${F.pct(a.year.comparable_r2)}.`));
}
function openRecord(r) {
  openDrawer({
    title: learnerName(r.learner), sub: `${groupsText(r.groups)} · ${lineText(r.line)}`,
    body: () => [
      h("div", { class: "tools-row" }, ...chips(r), h("span", { class: "chip" }, h("code", { text: r.id }))),
      para(pick(LEARNER[r.learner].say)),
      r.blocked.length ? para(blockedText(r.blocked)) : null,
      head3(L("Dokładność", "Accuracy")),
      table([L("Miara", "Measure"), upper(M.valid()), upper(M.hold()), M.InSample()], [
        [M.year(), F.pct(r.accuracy.year.choice.chosen), F.pct(r.accuracy.year.choice.confirmed), F.pct(r.accuracy.year.train_r2)],
        [M.week(), F.pct(r.accuracy.week.choice.chosen), F.pct(r.accuracy.week.choice.confirmed), F.pct(r.accuracy.week.train_r2)],
      ]),
      accuracySummary(r),
      head3(L("Foldy", "Folds")),
      ...testsTable(r, NOW),
      head3(L("Specyfikacja", "Specification")),
      specRows(r),
      head3(L("Grupy predyktorów", "Predictor groups")),
      groupsTable(r), importanceNote(r),
      r.model.macro ? [head3(L("Predyktory makroekonomiczne", "Macro-economic predictors")), ...macroTable(r)] : null,
      head3(L("Weryfikacja", "Verification")),
      para(checksText(r)),
      para(L(`Plan: ${F.int(r.plan.units)} szt. na ${nWeeks(r.data.horizon)} od ${dNum(iso(r.data.plan_start))}. Obliczono ${dNum(iso(r.generated))}, Magazyn ${r.version}.`,
        `Plan: ${F.int(r.plan.units)} units over ${nWeeks(r.data.horizon)} from ${dNum(iso(r.data.plan_start))}. Computed on ${dNum(iso(r.generated))}, Magazyn ${r.version}.`)),
      codeBox("recordCode", r.code),
      h("div", { class: "tools-row" },
        h("button", { class: "btn primary", id: "useRecord", onclick: () => { usePick(r); closeDrawer(); go("new"); } }, L("Wczytaj konfigurację do nowej kalibracji", "Load the configuration into a new calibration")),
        h("button", { class: "btn", id: "recordJson", onclick: () => download(`${r.id}.json`, JSON.stringify(r, null, 1) + "\n", "application/json") }, icon("save"), h("span", { text: L("Zapis kalibracji (JSON)", "Calibration record (JSON)") }))),
      ...refs(...LEARNER[r.learner].refs),
    ],
  });
}
function usePick(r) { state.pick = { learner: r.learner, groups: [...r.groups], line: [...r.line], publish: false }; }

/* ================================================================ view: production */
function tile(name, value, what, more) {
  return h("div", { class: "kpi" }, h("div", { class: "top" }, h("div", { class: "name" }, h("i", { class: "dot-plan" }), name)),
    h("div", { class: "val num", text: value }), h("div", { class: "what", text: what }), h("div", { class: "more", html: more }));
}
const foldsText = r => L(
  `Ocena krocząca (rolling origin): ${nFolds(r.tests.folds.length)}${FOLD_STEP ? ` co ${nWeeks(FOLD_STEP)}` : ""}, horyzont ${nWeeks(r.data.horizon)}. Osobny model na fold, uczony wyłącznie na danych sprzed originu.`,
  `Rolling-origin evaluation: ${nFolds(r.tests.folds.length)}${FOLD_STEP ? `, ${nWeeks(FOLD_STEP)} apart` : ""}, horizon ${nWeeks(r.data.horizon)}. One model per fold, trained on nothing but the data before the origin.`);
function provenance(r) {
  return [
    para(checksText(r)),
    para(L(`Dane: sprzedaż sklepu Walmart ${r.data.store} (${stateName()}), zbiór M5, tygodnie ${span(r.data.first_week, r.data.last_week_end)}. SHA-256: ${r.data.files.map(f => `${f.name} ${f.sha256.slice(0, 12)}…`).join(", ")}.`,
      `Data: sales of Walmart store ${r.data.store} (${stateName()}), the M5 dataset, weeks ${span(r.data.first_week, r.data.last_week_end)}. SHA-256: ${r.data.files.map(f => `${f.name} ${f.sha256.slice(0, 12)}…`).join(", ")}.`)),
    r.model.macro && para(L(`Dane zewnętrzne: ${r.model.macro.database}, stan bazy z ${dNum(iso(r.model.macro.retrieved))}. SHA-256: ${r.model.macro.series.map(s => `${s.id} ${s.sha256.slice(0, 12)}…`).join(", ")}.`,
      `External data: ${r.model.macro.database}, vintage of ${dNum(iso(r.model.macro.retrieved))}. SHA-256: ${r.model.macro.series.map(s => `${s.id} ${s.sha256.slice(0, 12)}…`).join(", ")}.`)),
    para(L(`Środowisko: Magazyn ${r.version}, Python ${r.software.python}, scikit-learn ${r.software.scikit_learn}, numpy ${r.software.numpy}, pandas ${r.software.pandas}.`,
      `Environment: Magazyn ${r.version}, Python ${r.software.python}, scikit-learn ${r.software.scikit_learn}, numpy ${r.software.numpy}, pandas ${r.software.pandas}.`)),
  ];
}
function viewNow() {
  const r = NOW, a = r.accuracy, n = r.tests.folds.length;
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${r.data.store}`, `Model workbench · Walmart store ${r.data.store}`) }),
      h("h1", { id: "headline", text: L("Model produkcyjny", "Production model") }),
      h("p", { class: "lead", id: "lead", html: L(
        `Kalibracja <b>${r.id}</b> zasila aplikację klienta: ${learnerName(r.learner)}, ${nPredictors(r.model.features)} ${inGroups(Object.keys(r.model.feature_groups).length)}, ${lineText(r.line)}. Obliczona ${dLong(iso(r.generated))}; dane: ${nWeeks(r.data.weeks)} × ${nProducts(r.data.products)}.`,
        `Calibration <b>${r.id}</b> feeds the client app: ${learnerName(r.learner)}, ${nPredictors(r.model.features)} ${inGroups(Object.keys(r.model.feature_groups).length)}, ${lineText(r.line)}. Computed on ${dLong(iso(r.generated))}; data: ${nWeeks(r.data.weeks)} × ${nProducts(r.data.products)}.`) })),
    h("section", { class: "card" }, h("div", { class: "kpis", id: "tiles" },
      tile(M.year(), F.pct(a.year.test_r2), L(`out-of-sample, ${nFolds(n)}, wartość łączna`, `out-of-sample, ${nFolds(n)}, pooled`),
        L(`${M.InSample()} <b>${F.pct(a.year.train_r2)}</b>. Benchmark naiwny (ilość z poprzednich 52 tyg.): ${F.pct(a.year.last_year_r2)}.`, `${M.InSample()} <b>${F.pct(a.year.train_r2)}</b>. Naive benchmark (the quantity of the previous 52 weeks): ${F.pct(a.year.last_year_r2)}.`)),
      tile(M.month(), F.pct(a.month.test_r2), L("out-of-sample, miesiące kalendarzowe, wartość łączna", "out-of-sample, calendar months, pooled"),
        L(`${M.InSample()} <b>${F.pct(a.month.train_r2)}</b>. Benchmark naiwny (te same miesiące rok wcześniej): ${F.pct(a.month.last_year_r2)}.`, `${M.InSample()} <b>${F.pct(a.month.train_r2)}</b>. Naive benchmark (the same months a year earlier): ${F.pct(a.month.last_year_r2)}.`)),
      tile(M.week(), F.pct(a.week.test_r2), L("out-of-sample, w obrębie roku, średnia foldów", "out-of-sample, within the year, mean of the folds"),
        L(`${M.InSample()} <b>${F.pct(a.week.train_r2)}</b>. Pułap ex post (linia sezonu dopasowana do roku testowego): ${F.pct(a.week.hindsight_r2)}.`, `${M.InSample()} <b>${F.pct(a.week.train_r2)}</b>. Ex-post ceiling (the season line fitted to the tested year): ${F.pct(a.week.hindsight_r2)}.`)),
      tile(L("Plan", "Plan"), F.int(r.plan.units), L(`szt., ${nWeeks(r.data.horizon)} od ${dNum(iso(r.data.plan_start))}`, `units, ${nWeeks(r.data.horizon)} from ${dNum(iso(r.data.plan_start))}`),
        L(`Poniżej poprzednich 52 tyg.: <b>${nProducts(r.plan.less)}</b>; powyżej: <b>${nProducts(r.plan.more)}</b>.`, `Below the previous 52 weeks: <b>${nProducts(r.plan.less)}</b>; above: <b>${nProducts(r.plan.more)}</b>.`))),
      h("div", { class: "cta" },
        h("a", { class: "btn primary", id: "openClient", href: "index.html" }, icon("client"), L("Aplikacja klienta", "Client app")),
        h("a", { class: "btn", href: "#/approaches" }, L(`Eksperymenty (${F.int(RECORDS.length)})`, `Experiments (${F.int(RECORDS.length)})`)),
        h("a", { class: "btn", href: "#/new" }, L("Nowa kalibracja", "New calibration")))),
    card(L("Specyfikacja modelu", "Model specification"), pick(LEARNER[r.learner].say), h("div", { class: "body", id: "spec" }, specRows(r))),
    h("div", { class: "grid-2" },
      card(L("Grupy predyktorów", "Predictor groups"), L("Liczba predyktorów i ważność permutacyjna każdej grupy.", "The number of predictors and the permutation importance of every group."),
        h("div", { class: "body", id: "groups" }, groupsTable(r), h("div", { class: "prose", style: "margin-top:12px" }, importanceNote(r)))),
      card(L("Foldy", "Folds"), foldsText(r), h("div", { class: "body", id: "tests" }, ...testsTable(r)))),
    r.model.macro ? card(L("Predyktory makroekonomiczne", "Macro-economic predictors"), null, h("div", { class: "body prose", id: "macroNow" }, ...macroTable(r))) : null,
    card(L("Weryfikacja i pochodzenie", "Verification and provenance"), null, h("div", { class: "body prose", id: "provenance" }, ...provenance(r), codeBox("nowCode", r.code))),
  ];
}

/* ================================================================ view: experiments */
function leaderText() {
  const best = bestOf("year_chosen"), value = F.pct(best.accuracy.year.choice.chosen);
  if (RECORDS.length === 1) return L("Rejestr zawiera jedną kalibrację: produkcyjną. Każde uruchomienie dodaje kolejną.", "The registry holds one calibration: the production one. Every run adds another.");
  if (isNow(best)) return L(`Najwyższe ${M.year()} na foldach walidacyjnych ma kalibracja produkcyjna: ${value}.`, `The production calibration has the highest ${M.year()} on the validation folds: ${value}.`);
  // is the lead larger than the spread of the production calibration between its own folds? The words follow the numbers.
  // both from the values as they are shown (a tenth of a percentage point), so the sentence agrees with the table
  const shown = v => Math.round(v * 1000) / 1000, range = NOW.accuracy.year.test_r2_range;
  const lead = shown(best.accuracy.year.choice.chosen) - shown(NOW.accuracy.year.choice.chosen), spread = shown(range[1]) - shown(range[0]);
  if (lead < 0.0005) return L(`${M.year()} kalibracji produkcyjnej na foldach walidacyjnych (${F.pct(NOW.accuracy.year.choice.chosen)}) jest równe najwyższemu w rejestrze z dokładnością do 0,1 pkt proc.`,
    `The ${M.year()} of the production calibration on the validation folds (${F.pct(NOW.accuracy.year.choice.chosen)}) equals the highest in the registry to 0.1 pp.`);
  const verdict = lead < spread
    ? L(`Przewaga ${F.points(lead).replace("+", "")} jest mniejsza niż rozrzut R² kalibracji produkcyjnej między foldami (${F.points(spread).replace("+", "")}).`, `The lead of ${F.points(lead).replace("+", "")} is smaller than the spread of the production calibration's R² across folds (${F.points(spread).replace("+", "")}).`)
    : L(`Przewaga ${F.points(lead).replace("+", "")} jest większa niż rozrzut R² kalibracji produkcyjnej między foldami (${F.points(spread).replace("+", "")}).`, `The lead of ${F.points(lead).replace("+", "")} is larger than the spread of the production calibration's R² across folds (${F.points(spread).replace("+", "")}).`);
  return L(`Najwyższe ${M.year()} na foldach walidacyjnych: ${approach(best)} (${value}); produkcja: ${F.pct(NOW.accuracy.year.choice.chosen)}. ${verdict}`,
    `Highest ${M.year()} on the validation folds: ${approach(best)} (${value}); production: ${F.pct(NOW.accuracy.year.choice.chosen)}. ${verdict}`);
}
function sortHead(key, label, extra = "") {
  const on = state.sort === key;
  return h("th", { class: "two " + extra }, h("button", { "data-sort": key, "aria-sort": on ? (state.desc ? "descending" : "ascending") : null,
    onclick: () => { state.desc = on ? !state.desc : true; state.sort = key; render(); } }, label, on ? icon(state.desc ? "down" : "up", 14) : null));
}
function viewApproaches() {
  const shown = sortedRecords();
  const tops = Object.fromEntries(["year_chosen", "week_chosen"].map(key => [key, bestOf(key, shown).id]));
  const cell = (r, key, extra = "") => h("td", { class: `${extra} ${tops[key] === r.id && shown.length > 1 ? "top" : ""}`.trim(), text: key === "plan" ? F.int(column(key).get(r)) : F.pct(column(key).get(r)) });
  const questionText = {
    all: L("Pełny rejestr.", "The full registry."),
    learner: L("Ablacja algorytmu: predyktory i profil tygodniowy jak w produkcji.", "Ablation of the algorithm: predictors and weekly profile as in production."),
    groups: L("Ablacja predyktorów: algorytm i profil tygodniowy jak w produkcji.", "Ablation of the predictors: algorithm and weekly profile as in production."),
    line: L("Ablacja profilu tygodniowego: model jak w produkcji.", "Ablation of the weekly profile: the model as in production."),
  }[state.question];
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${NOW.data.store}`, `Model workbench · Walmart store ${NOW.data.store}`) }),
      h("h1", { text: L("Eksperymenty", "Experiments") }),
      h("p", { class: "lead", id: "leader", text: leaderText() })),
    h("div", { class: "advice", id: "rule", html: L(
      `<b>Protokół selekcji.</b> Kryterium: średnie R² <b>foldów walidacyjnych</b> (${CHOICE} najstarsze originy, start planu ${choiceSpan()}). <b>Foldy hold-out</b> (start planu ${laterSpan()}) nie uczestniczą w selekcji; raportują błąd generalizacji wybranej konfiguracji. Selekcja po foldach hold-out jest przeuczeniem do zbioru testowego.`,
      `<b>Selection protocol.</b> Criterion: the mean R² of the <b>validation folds</b> (the ${CHOICE} oldest origins, plan start ${choiceSpan()}). The <b>hold-out folds</b> (plan start ${laterSpan()}) take no part in selection; they report the generalisation error of the selected configuration. Selecting on the hold-out folds is overfitting to the test set.`) }),
    h("section", { class: "card" },
      h("header", {}, h("div", { class: "t" }, h("h2", { id: "shownCount", text: nCalibrations(shown.length) }),
        h("p", { class: "sub", id: "questionText", text: `${questionText} ${L(`R²: out-of-sample, horyzont ${nWeeks(NOW.data.horizon)}. Wiersz otwiera kartę kalibracji, nagłówek kolumny sortuje.`, `R²: out-of-sample, horizon ${nWeeks(NOW.data.horizon)}. A row opens the calibration card, a column header sorts.`)}` })),
        h("div", { class: "board-tools" },
          h("div", { class: "seg", id: "questions", role: "group", "aria-label": L("Zakres porównania", "Scope of the comparison") },
            ...Object.entries(QUESTIONS).map(([key, q]) => h("button", { "data-question": key, "aria-pressed": String(state.question === key), onclick: () => { state.question = key; state.sort = key === "line" ? "week_chosen" : "year_chosen"; state.desc = true; render(); },
              text: `${q.name()} ${RECORDS.filter(q.keep).length}` }))),
          h("button", { class: "btn", id: "exportCsv", onclick: () => download(`magazyn-${NOW.data.store}-calibrations.csv`, registryCsv(sortedRecords()), "text/csv;charset=utf-8") }, icon("save"), h("span", { text: "CSV" })))),
      h("div", { class: "body flush" }, h("div", { class: "scroll-x" }, h("table", { id: "board" },
        h("thead", {},
          h("tr", {}, h("th", { class: "l", rowspan: "2", text: L("Kalibracja", "Calibration") }),
            h("th", { class: "group sep", colspan: "2", text: M.year() }),
            h("th", { class: "group sep", colspan: "2", text: M.week() }),
            h("th", { class: "group sep", text: M.month() }),
            h("th", { class: "group sep", text: M.InSample() }),
            h("th", { class: "group sep", text: L("Plan", "Plan") })),
          h("tr", {}, sortHead("year_chosen", M.valid(), "sep"), sortHead("year_later", M.hold()),
            sortHead("week_chosen", M.valid(), "sep"), sortHead("week_later", M.hold()),
            sortHead("month_test", L("wszystkie foldy", "all folds"), "sep"), sortHead("year_train", M.year(), "sep"),
            sortHead("plan", L("szt.", "units"), "sep"))),
        h("tbody", {}, ...shown.map(r => h("tr", { class: "click" + (isNow(r) ? " now" : ""), "data-id": r.id, tabindex: "0", onclick: () => openRecord(r), onkeydown: e => { if (e.key === "Enter") openRecord(r); } },
          h("td", { class: "name" }, h("b", { text: learnerName(r.learner) }), h("span", { text: groupsText(r.groups) }), h("span", { text: lineText(r.line) }), ...chips(r), h("span", { class: "chip id" }, h("code", { text: r.id }))),
          cell(r, "year_chosen", "sep"), cell(r, "year_later"), cell(r, "week_chosen", "sep"), cell(r, "week_later"), cell(r, "month_test", "sep"), cell(r, "year_train", "sep"), cell(r, "plan", "sep")))))))),
    h("div", { class: "prose" }, para(L(
      `Pogrubienie: maksimum na foldach walidacyjnych wśród pokazanych kalibracji. ${M.week()} jest liczone w obrębie roku testowego (52 obserwacje na fold, średnia foldów); wartość ujemna oznacza wynik gorszy od stałej równej średniej roku. In-sample: model końcowy na originach, które widział; nie jest miarą jakości planu.`,
      `Bold: the maximum on the validation folds among the calibrations shown. ${M.week()} is computed within the tested year (52 observations per fold, mean of the folds); a negative value is worse than a constant equal to the yearly mean. In-sample: the final model on origins it has seen; not a measure of the plan's quality.`))),
  ];
}

/* ================================================================ view: new calibration */
function toggle(list, key, all) {
  const next = list.includes(key) ? list.filter(k => k !== key) : all.filter(k => k === key || list.includes(k));
  return next.length ? next : list;  // the last one stays: a model needs a predictor, a profile needs a forecast
}
function copyText(text, button, label) {
  const done = () => { button.lastChild.textContent = L("Skopiowano", "Copied"); setTimeout(() => { if (document.contains(button)) button.lastChild.textContent = label; }, 1800); };
  const fallback = () => { const area = h("textarea", { style: "position:fixed;opacity:0" }); area.value = text; document.body.append(area); area.select(); try { document.execCommand("copy"); } catch (e) { /* the text stays selectable in the box */ } area.remove(); done(); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
}
function option(type, name, checked, title, count, say, onchange, id) {
  return h("label", { class: "opt" + (checked ? " on" : "") },
    h("input", { type, name, checked, id, onchange }), h("b", { text: title }), h("span", { class: "n", text: count || "" }), h("p", { text: say }));
}
function viewNew() {
  const p = state.pick, code = codeOf(p), blocked = blockedOf(p), known = recordOf(code);
  if (blocked.length) p.publish = false;
  const set = change => { Object.assign(p, change); render(); };
  const copyLabel = L("Kopiuj konfigurację", "Copy the configuration");
  const command = `gh workflow run ${W.workflow} -R ${W.repository} -f settings="${code}" -f publish=${p.publish}`;
  const verdict = known
    ? h("div", { class: "verdict", id: "known" }, h("b", { text: isNow(known) ? L(`Konfiguracja produkcyjna (kalibracja ${known.id}).`, `The production configuration (calibration ${known.id}).`) : L(`Konfiguracja zmierzona (kalibracja ${known.id}).`, `Configuration already measured (calibration ${known.id}).`) }), " ",
      L(`${M.year()}: ${M.valid()} ${F.pct(known.accuracy.year.choice.chosen)}, ${M.hold()} ${F.pct(known.accuracy.year.choice.confirmed)}. Uruchomienie na tych samych danych odtwarza te wartości; na nowych danych tworzy nową kalibrację.`,
        `${M.year()}: ${M.valid()} ${F.pct(known.accuracy.year.choice.chosen)}, ${M.hold()} ${F.pct(known.accuracy.year.choice.confirmed)}. A run on the same data reproduces these values; on new data it creates a new calibration.`), " ",
      h("button", { class: "btn quiet", id: "seeKnown", onclick: () => openRecord(known) }, L("Karta kalibracji", "Calibration card")))
    : h("div", { class: "verdict", id: "unknown" }, h("b", { text: L("Konfiguracja niezmierzona.", "Configuration not measured yet.") }), " ",
      L("Uruchomienie oceni ją na tych samych foldach co pozostałe i doda kalibrację do rejestru.", "A run evaluates it on the same folds as the others and adds the calibration to the registry."));
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${NOW.data.store}`, `Model workbench · Walmart store ${NOW.data.store}`) }),
      h("h1", { text: L("Nowa kalibracja", "New calibration") }),
      h("p", { class: "lead", text: L(`Konfiguracja: algorytm, grupy predyktorów, skład profilu tygodniowego. Obliczenia: GitHub Actions, workflow ${W.workflow}. Wdrożenie: scalenie pull requestu.`,
        `Configuration: algorithm, predictor groups, composition of the weekly profile. Compute: GitHub Actions, workflow ${W.workflow}. Deployment: merging the pull request.`) })),
    h("div", { class: "builder" },
      h("div", { class: "picks" },
        card(L("Algorytm", "Algorithm"), L("Estymator i funkcja straty. Zbiór uczący, zmienna celu i foldy są wspólne dla wszystkich algorytmów.", "Estimator and loss. The training set, the target and the folds are shared by all algorithms."),
          h("div", { class: "body" }, h("div", { class: "opts", id: "learners" }, ...OPT.learners.map(key =>
            option("radio", "learner", p.learner === key, learnerName(key), key === NOW.learner ? L("produkcja", "production") : "", pick(LEARNER[key].say), () => set({ learner: key }), "learner-" + key))))),
        card(L("Predyktory", "Predictors"), L(`${nPredictors(variablesOf(p.groups))} ${inGroups(p.groups.length)}. Wartość przy grupie: ważność permutacyjna w kalibracji produkcyjnej.`, `${nPredictors(variablesOf(p.groups))} ${inGroups(p.groups.length)}. The value beside a group: its permutation importance in the production calibration.`),
          h("div", { class: "body" }, h("div", { class: "opts", id: "groupsPick" }, ...ALL_GROUPS.map(g =>
            option("checkbox", "group", p.groups.includes(g), groupName(g), importanceOf(NOW, g) == null ? "" : F.signedPct(importanceOf(NOW, g), 1),
              `${nPredictors(OPT.groups[g])}: ${pick(GROUP[g].say)}.`, () => set({ groups: toggle(p.groups, g, ALL_GROUPS) }), "group-" + g))),
            h("p", { class: "hint", style: "margin-top:10px", text: L("Wymagana co najmniej jedna grupa. Poziom produktu skaluje zmienną celu niezależnie od wyboru grup.", "At least one group is required. The product's level scales the target whatever groups are selected.") }))),
        card(L("Profil tygodniowy", "Weekly profile"), L("Ilość roczną produktu wyznacza model. Profil tygodniowy działu jest średnią arytmetyczną wybranych prognoz; produkty są skalowane do profilu działu.", "The model sets a product's yearly quantity. The weekly profile of a department is the arithmetic mean of the selected forecasts; products are scaled to the department's profile."),
          h("div", { class: "body" }, h("div", { class: "opts", id: "linePick" }, ...OPT.members.map(m =>
            option("checkbox", "member", p.line.includes(m), upper(pick(MEMBER[m].name)), "", upper(pick(MEMBER[m].say)) + ".", () => set({ line: toggle(p.line, m, OPT.members) }), "member-" + m)))))),
      h("section", { class: "card run", id: "run" },
        h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Uruchomienie", "Run") }),
          h("p", { class: "sub", id: "pickText", text: `${learnerName(p.learner)}; ${groupsText(p.groups)}; ${lineText(p.line)}` }))),
        h("div", { class: "body stack" },
          verdict,
          h("div", { class: "opts", id: "mode" },
            option("radio", "mode", !p.publish, L("Eksperyment", "Experiment"), "publish=false", L("Kalibracja trafia do rejestru. Produkcja bez zmian.", "The calibration is added to the registry. Production stays as it is."), () => set({ publish: false }), "mode-measure"),
            h("label", { class: "opt" + (p.publish ? " on" : "") + (blocked.length ? " off" : "") },
              h("input", { type: "radio", name: "mode", id: "mode-publish", checked: p.publish, disabled: blocked.length > 0, onchange: () => set({ publish: true }) }),
              h("b", { text: L("Kandydat na produkcję", "Production candidate") }), h("span", { class: "n", text: "publish=true" }),
              h("p", { id: "publishNote", text: blocked.length ? blockedText(blocked) : L("Pull request zawiera nowy input aplikacji klienta i porównanie z kalibracją produkcyjną. Wdrożenie następuje po scaleniu.", "The pull request carries the client app's new input and a comparison against the production calibration. Deployment follows the merge.") }))),
          h("div", {}, h("div", { class: "hint", style: "margin-bottom:6px", text: L("Parametr „settings” workflow", "Workflow input “settings”") }), codeBox("code", code)),
          h("ol", { class: "path", id: "steps" },
            h("li", {}, h("b", { text: L("Konfiguracja", "Configuration") }),
              h("button", { class: "btn", id: "copy", onclick: e => copyText(code, e.currentTarget, copyLabel) }, icon("copy"), h("span", { text: copyLabel }))),
            h("li", {}, h("b", { text: "GitHub Actions" }),
              h("p", { html: L(`<b>Run workflow</b>: pole „settings” = konfiguracja, pole „publish” ${p.publish ? "zaznaczone" : "puste"}.`, `<b>Run workflow</b>: field “settings” = the configuration, field “publish” ${p.publish ? "ticked" : "empty"}.`) }),
              h("a", { class: "btn primary", id: "github", href: githubRun(), target: "_blank", rel: "noopener" }, icon("open"), h("span", { text: L("Otwórz workflow na GitHubie", "Open the workflow on GitHub") }))),
            h("li", {}, h("b", { text: "Pull request" }),
              h("p", { text: p.publish
                ? L("Przebieg: pobranie danych z weryfikacją sumy kontrolnej, kalibracja, weryfikacja niezależną reimplementacją, pull request z porównaniem do kalibracji produkcyjnej. Scalenie wdraża kalibrację: aplikacja klienta otrzymuje nowy input.", "The run: data download with a checksum, calibration, verification by the independent reimplementation, a pull request with a comparison against the production calibration. Merging deploys the calibration: the client app receives its new input.")
                : L("Przebieg: pobranie danych z weryfikacją sumy kontrolnej, kalibracja, weryfikacja niezależną reimplementacją, pull request z zapisem kalibracji. Scalenie dodaje ją do rejestru.", "The run: data download with a checksum, calibration, verification by the independent reimplementation, a pull request with the calibration record. Merging adds it to the registry.") }))),
          h("details", {}, h("summary", { class: "hint", style: "cursor:pointer", text: "GitHub CLI" }), codeBox("command", command, "margin-top:8px"))))),
  ];
}

/* ================================================================ view: methodology */
function macroCard() {
  const m = W.macro, short = sha => sha.slice(0, 12) + "…";
  return card(L("Dane zewnętrzne: predyktory makroekonomiczne", "External data: macro-economic predictors"),
    L(`Źródło: ${m.database}. Stan bazy z ${dNum(iso(m.retrieved))}; prawa: „${m.terms}”.`, `Source: ${m.database}. Vintage of ${dNum(iso(m.retrieved))}; rights: “${m.terms}”.`),
    h("div", { class: "body prose", id: "macro" },
      table([L("Seria", "Series"), L("Zawartość", "Content"), L("Wydawca · publikacja", "Publisher · release"), L("Jednostka · częstotliwość", "Units · frequency"), L("Zakres", "Range"), "SHA-256"],
        m.series.map(s => [h("a", { href: s.page, target: "_blank", rel: "noopener", text: s.id }), `${pick(SERIES[s.id])} (${s.title})`, `${s.source} · ${s.release}`, `${s.units} · ${s.frequency}`,
          `${s.first.slice(0, 7)} ${DASH} ${s.last.slice(0, 7)}`, h("code", { text: short(s.sha256) })]), 6),
      para(L(`<b>Reguła publikacji.</b> Wartość miesiąca m jest dostępna od pierwszego dnia miesiąca m + ${m.lag_months}: jedna reguła dla wszystkich serii, po bezpiecznej stronie kalendarzy publikacji. Dla planu sporządzanego w dniu D ostatni dostępny miesiąc to L = miesiąc(D) − ${m.lag_months}. Każdy fold i plan końcowy czytają wyłącznie miesiące do L.`,
        `<b>Publication rule.</b> The value of month m is available from the first day of month m + ${m.lag_months}: one rule for all series, on the safe side of the release calendars. For a plan drawn on day D the latest available month is L = month(D) − ${m.lag_months}. Every fold and the final plan read months up to L only.`)),
      table([L("Predyktor", "Predictor"), L("Seria", "Series"), L("Definicja", "Definition"), L("Opis", "Description")],
        m.names.map(name => [h("code", { text: name }), MACRO[name].series, h("code", { text: MACRO[name].formula }), pick(MACRO[name].say)]), 4),
      para(L("<b>Własności.</b> Predyktory są zmianami, nie poziomami, i są stałe w obrębie jednego planu: wspólne dla produktów i horyzontów. Serie niewyrównane sezonowo, ponieważ wyrównanie sezonowe jest przeliczane wstecz. Pliki odpowiadają stanowi bazy z dnia pobrania, nie wydaniom archiwalnym: ewentualna późniejsza korekta wartości opublikowanej nie jest odtwarzana. Plik niezgodny z zapisaną sumą kontrolną jest odrzucany.",
        "<b>Properties.</b> The predictors are changes, not levels, and are constant within one plan: shared by products and horizons. The series are not seasonally adjusted, because seasonal adjustment is recomputed backwards. The files are the vintage of the retrieval day, not archived releases: a later correction of a published value is not reconstructed. A file that does not match its recorded checksum is refused.")),
      h("ol", { class: "refs", id: "macroRefs" }, ...m.series.map(s => h("li", {}, fredCitation(s))))));
}
function viewHow() {
  const r = NOW;
  const steps = [
    [L("Dane", "Data"), L(`Pliki M5 z Zenodo; weryfikacja sumy kontrolnej archiwum. Zakres: sklep ${r.data.store}, ${nProducts(r.data.products)}, pełne tygodnie ${span(r.data.first_week, r.data.last_week_end)} (${F.int(r.data.weeks)}). Nowe tygodnie w danych oznaczają rekalibrację tym samym workflow.`,
      `The M5 files from Zenodo; the checksum of the archive is verified. Scope: store ${r.data.store}, ${nProducts(r.data.products)}, the full weeks ${span(r.data.first_week, r.data.last_week_end)} (${F.int(r.data.weeks)}). New weeks in the data mean a recalibration by the same workflow.`)],
    [L("Ocena out-of-sample", "Out-of-sample evaluation"), L(`${foldsText(r)} Predyktory, efekty kalendarza i ograniczenie prognozy korzystają wyłącznie z danych sprzed originu.`,
      `${foldsText(r)} Predictors, calendar effects and the forecast cap use nothing but the data before the origin.`)],
    [L("Model końcowy i plan", "Final model and plan"), L(`Model końcowy jest uczony na wszystkich ${nWeeks(r.data.weeks)} danych i wyznacza plan na ${nWeeks(r.data.horizon)} po końcu danych. Ilość roczna produktu pochodzi z modelu, rozkład na tygodnie z profilu tygodniowego działu.`,
      `The final model is trained on all ${nWeeks(r.data.weeks)} of the data and sets the plan for the ${nWeeks(r.data.horizon)} after the end of the data. A product's yearly quantity comes from the model, its split over the weeks from the department's weekly profile.`)],
    [L("Weryfikacja", "Verification"), L("Niezależna reimplementacja (numpy, pandas; bez kodu pakietu) odtwarza wyniki z surowych plików i prognoz modelu, wartość po wartości. Zapis kalibracji otrzymuje znacznik weryfikacji wyłącznie przy zerze rozbieżności; zapis bez znacznika nie trafia do rejestru ani do aplikacji klienta.",
      "An independent reimplementation (numpy, pandas; none of the package's code) reproduces the results from the raw files and the model's forecasts, value by value. A calibration record is stamped only at zero mismatches; a record without the stamp reaches neither the registry nor the client app.")],
    [L("Pull request", "Pull request"), L("Workflow nie zapisuje na gałęzi main. Wynikiem jest gałąź z zapisem kalibracji i pull request z porównaniem do kalibracji produkcyjnej.", "The workflow does not write to the main branch. Its result is a branch with the calibration record and a pull request with a comparison against the production calibration.")],
    [L("Wdrożenie", "Deployment"), L("Scalenie pull requestu publikuje stronę: rejestr otrzymuje nową kalibrację, a w trybie kandydata na produkcję aplikacja klienta otrzymuje nowy input. Każdy pull request zawiera własną kompilację tej strony, dlatego po scaleniu jednego wcześniej obliczone wymagają ponownego uruchomienia.",
      "Merging the pull request publishes the site: the registry receives the new calibration and, for a production candidate, the client app receives its new input. Every pull request carries its own build of this page, so after one is merged those computed before it need a new run.")],
  ];
  const rules = [
    [L("Selekcja na foldach walidacyjnych", "Selection on the validation folds"), L(`Konfiguracje porównuje się na najstarszych foldach (${CHOICE}). Foldy hold-out (${N_TESTS - CHOICE}) raportują błąd generalizacji i nie są kryterium.`, `Configurations are compared on the oldest folds (${CHOICE}). The hold-out folds (${N_TESTS - CHOICE}) report the generalisation error and are not a criterion.`)],
    [L("In-sample nie jest miarą jakości", "In-sample is not a measure of quality"), L("Wartości in-sample (model końcowy na originach, które widział) są raportowane obok out-of-sample jako miara przeuczenia. Jakość planu opisują wyłącznie wartości out-of-sample.", "In-sample values (the final model on origins it has seen) are reported beside the out-of-sample ones as a measure of overfitting. Only out-of-sample values describe the quality of the plan.")],
    [L("Próg zmiany modelu produkcyjnego", "Threshold for changing the production model"), L(`${M.year()} kalibracji produkcyjnej zmienia się między foldami od ${F.pct(r.accuracy.year.test_r2_range[0])} do ${F.pct(r.accuracy.year.test_r2_range[1])}. Foldy nakładają się w czasie, a każde kolejne porównanie na tych samych latach zwiększa ryzyko selekcji przypadkowej. Przewaga mniejsza niż ten rozrzut nie uzasadnia zmiany.`,
      `The ${M.year()} of the production calibration ranges across folds from ${F.pct(r.accuracy.year.test_r2_range[0])} to ${F.pct(r.accuracy.year.test_r2_range[1])}. The folds overlap in time, and every further comparison on the same years raises the risk of selecting by chance. A lead smaller than this spread does not justify a change.`)],
    [L("Wagi równe", "Equal weights"), L("Profil tygodniowy jest średnią arytmetyczną wybranych prognoz. Wagi nie są estymowane.", "The weekly profile is the arithmetic mean of the selected forecasts. No weight is estimated.")],
    [L("Wspólny zbiór uczący", "One training set"), L("Każdy algorytm i każdy zestaw predyktorów uczy się na tych samych wierszach (losowanie zależy wyłącznie od originu) i jest oceniany na tych samych foldach. Różnica wyniku jest różnicą konfiguracji.", "Every algorithm and every set of predictors is trained on the same rows (the sampling depends on the origin only) and evaluated on the same folds. A difference in the result is a difference of configuration.")],
    [L("Bramka wdrożenia", "Deployment gate"), L("Inputem aplikacji klienta może zostać wyłącznie kalibracja, którą aplikacja dokumentuje zgodnie ze stanem faktycznym: estymator, funkcja straty, skład profilu tygodniowego. Pozostałe kalibracje pozostają eksperymentami.", "Only a calibration the client app documents truthfully can become its input: estimator, loss, composition of the weekly profile. The other calibrations stay experiments.")],
  ];
  const measures = [
    [M.year(), L("ilość produktu w 52 tygodniach foldu", "a product's quantity over the 52 weeks of a fold"), L("wszystkie foldy: R² łączne po produktach i foldach; walidacja i hold-out: średnia R² foldów", "all folds: R² pooled over products and folds; validation and hold-out: mean of the folds' R²")],
    [M.month(), L("ilość produktu w miesiącu kalendarzowym; tydzień wchodzi z udziałem swoich dni", "a product's quantity in a calendar month; a week counts with the share of its days"), L("R² łączne po produktach, miesiącach i foldach", "R² pooled over products, months and folds")],
    [M.week(), L("suma sprzedaży sklepu w tygodniu", "the store's total sales of a week"), L("R² w obrębie roku testowego (52 obserwacje), średnia foldów", "R² within the tested year (52 observations), mean of the folds")],
    ["WAPE", L("ilość produktu w 52 tygodniach foldu", "a product's quantity over the 52 weeks of a fold"), L("Σ|y − ŷ| / Σy łącznie po produktach i foldach", "Σ|y − ŷ| / Σy pooled over products and folds")],
    ["MAPE", L("suma sprzedaży sklepu w tygodniu, y > 0", "the store's total sales of a week, y > 0"), L("średnia |y − ŷ| / y w foldzie, średnia foldów", "mean of |y − ŷ| / y within a fold, mean of the folds")],
    [L("Błąd sumy rocznej", "Error of the yearly total"), L("suma sprzedaży sklepu w 52 tygodniach foldu", "the store's total sales over the 52 weeks of a fold"), L("|Σŷ − Σy| / Σy w foldzie, średnia foldów", "|Σŷ − Σy| / Σy within a fold, mean of the folds")],
    ["In-sample", L("te same obserwacje co out-of-sample", "the same observations as out-of-sample"), L(`model końcowy, prognoza na ${nWeeks(r.data.horizon)} z każdego originu przeszłości${FOLD_STEP ? ` co ${nWeeks(FOLD_STEP)}` : ""}`, `the final model, a forecast of ${nWeeks(r.data.horizon)} from every past origin${FOLD_STEP ? `, ${nWeeks(FOLD_STEP)} apart` : ""}`)],
    [L("Ważność permutacyjna", "Permutation importance"), L("prognozy produkt × tydzień najnowszego foldu", "product-week forecasts of the most recent fold"), L("względny wzrost WAPE po łącznej permutacji kolumn grupy między wierszami", "relative rise of the WAPE after a joint permutation of a group's columns across rows")],
  ];
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${r.data.store}`, `Model workbench · Walmart store ${r.data.store}`) }),
      h("h1", { text: L("Metodyka", "Methodology") }),
      h("p", { class: "lead", text: L("Potok kalibracji, protokół oceny, definicje miar, dane zewnętrzne i literatura. Strona jest statyczna: prezentuje zweryfikowane zapisy kalibracji i generuje konfigurację uruchomienia; obliczenia wykonuje GitHub Actions.",
        "The calibration pipeline, the evaluation protocol, the definitions of the measures, external data and references. The page is static: it presents verified calibration records and generates the configuration of a run; GitHub Actions does the computing.") })),
    card(L("Potok kalibracji", "Calibration pipeline"), null, h("ol", { class: "path", id: "pathSteps" }, ...steps.map(([title, text]) => h("li", {}, h("b", { text: title }), h("p", { text }))))),
    card(L("Protokół oceny", "Evaluation protocol"), null, h("ul", { class: "rows", id: "rules" }, ...rules.map(([title, text]) => h("li", {}, h("b", { text: title }), h("p", { text }))))),
    card(L("Definicje miar", "Definitions of the measures"), L("R² = 1 − Σ(y − ŷ)² / Σ(y − ȳ)²; wartość ujemna oznacza wynik gorszy od stałej ȳ.", "R² = 1 − Σ(y − ŷ)² / Σ(y − ȳ)²; a negative value is worse than the constant ȳ."),
      h("div", { class: "body", id: "measures" }, table([L("Miara", "Measure"), L("Obserwacja", "Observation"), L("Agregacja", "Aggregation")], measures, 3))),
    macroCard(),
    card(L("Literatura", "References"), L("Algorytmy, kombinacja prognoz i ocena out-of-sample szeregów czasowych.", "Algorithms, forecast combination and the out-of-sample evaluation of time series."),
      h("div", { class: "body" }, h("ol", { class: "refs", id: "bibliography", style: "display:grid;gap:8px" }, ...Object.keys(REFS).map(k => h("li", { style: "font-size:13px;line-height:1.5;color:var(--ink-2)" }, REFS[k][0], REFS[k][1] ? [" ", h("a", { href: REFS[k][1], target: "_blank", rel: "noopener", text: L("otwórz", "open") })] : null))))),
  ];
}

/* ================================================================ shell and routing */
const NAV = [
  ["now", () => L("Model produkcyjny", "Production model"), () => L("Produkcja", "Production")],
  ["approaches", () => L("Eksperymenty", "Experiments"), () => L("Eksperymenty", "Experiments")],
  ["new", () => L("Nowa kalibracja", "New calibration"), () => L("Nowa", "New")],
  ["how", () => L("Metodyka", "Methodology"), () => L("Metodyka", "Methods")],
];
const VIEW = { now: viewNow, approaches: viewApproaches, new: viewNew, how: viewHow };
function store(key, value) { try { if (value === undefined) return localStorage.getItem("magazyn." + key); localStorage.setItem("magazyn." + key, value); } catch (e) { /* storage is a convenience only */ } return null; }
function renderShell() {
  document.documentElement.lang = state.lang;
  document.documentElement.dataset.theme = state.theme;
  document.title = L(`Magazyn · pracownia modelu · Walmart ${NOW.data.store}`, `Magazyn · model workbench · Walmart ${NOW.data.store}`);
  $("brandSub").textContent = L("pracownia modelu", "model workbench");
  fill($("storeCard"), h("small", { text: L("Sklep", "Store") }), h("b", { text: `Walmart ${NOW.data.store}` }), h("span", { text: `${stateName()}, USA` }),
    h("span", { text: `${nProducts(NOW.data.products)} · ${nWeeks(NOW.data.weeks)}` }));
  const links = short => NAV.map(([id, long, brief]) => h("a", { href: "#/" + id, "data-view": id, "aria-current": id === state.view ? "page" : null }, icon(id), h("span", { text: short ? brief() : long() })));
  fill($("nav"), ...links(false));
  fill($("dock"), ...links(true));
  fill($("clientLink"), icon("client"), h("span", { text: L("Aplikacja klienta", "Client app") }));
  $("sideFoot").innerHTML = L(`<b>Produkcja:</b> ${NOW.id}<br><b>Dane:</b> M5, ${span(NOW.data.first_week, NOW.data.last_week_end)}<br><b>Kalibracje w rejestrze:</b> ${F.int(RECORDS.length)}`,
    `<b>Production:</b> ${NOW.id}<br><b>Data:</b> M5, ${span(NOW.data.first_week, NOW.data.last_week_end)}<br><b>Calibrations in the registry:</b> ${F.int(RECORDS.length)}`);
  $("topStore").textContent = L("pracownia modelu", "model workbench");
  $("viewTitle").textContent = NAV.find(n => n[0] === state.view)[1]();
  $("viewStore").textContent = L(`Pracownia modelu · sklep Walmart ${NOW.data.store} · ${stateName()}`, `Model workbench · Walmart store ${NOW.data.store} · ${stateName()}`);
  fill($("tools"),
    h("div", { class: "seg", role: "group", "aria-label": L("Język", "Language") },
      ...["pl", "en"].map(code => h("button", { "data-lang": code, "aria-pressed": String(state.lang === code), onclick: () => setLang(code), text: code.toUpperCase() }))),
    h("button", { class: "icon-btn", id: "theme", "aria-label": L("Zmień motyw: jasny lub ciemny", "Switch theme: light or dark"), title: L("Motyw jasny lub ciemny", "Light or dark theme"), onclick: () => { state.theme = state.theme === "dark" ? "light" : "dark"; store("theme", state.theme); renderShell(); } }, icon(state.theme === "dark" ? "sun" : "moon")));
  fill($("drClose"), icon("close"));
  $("drClose").setAttribute("aria-label", L("Zamknij", "Close"));
  $("foot").textContent = L(`Magazyn ${W.version} · pracownia modelu. Dane: publiczny zbiór M5 (sprzedaż Walmart), sklep ${NOW.data.store}, ${stateName()}. Kompilacja strony: ${dNum(iso(W.generated))}.`,
    `Magazyn ${W.version} · model workbench. Data: the public M5 dataset (Walmart sales), store ${NOW.data.store}, ${stateName()}. Page build: ${dNum(iso(W.generated))}.`);
}
function render(enter = false) {
  renderShell();
  const view = $("view");
  const focused = document.activeElement && document.activeElement.id;
  fill(view, ...VIEW[state.view]().flat(2).filter(Boolean));
  view.classList.toggle("enter", enter);
  if (focused && $(focused)) $(focused).focus({ preventScroll: true });
}
function go(view) { if (location.hash !== "#/" + view) location.hash = "#/" + view; else route(); }
function route() {
  const id = location.hash.replace(/^#\/?/, "");
  state.view = VIEWS.includes(id) ? id : "now";
  if (drawer.classList.contains("on")) closeDrawer();
  render(true);
  window.scrollTo(0, 0);
}
function setLang(code) {
  if (code === state.lang) return;
  state.lang = code;
  store("lang", code);
  if (drawer.classList.contains("on")) closeDrawer();
  render();
}
addEventListener("hashchange", route);

(function start() {
  const query = new URLSearchParams(location.search);
  const lang = query.get("lang") || store("lang") || ((navigator.language || "en").toLowerCase().startsWith("pl") ? "pl" : "en");
  state.lang = lang === "en" ? "en" : "pl";
  const theme = query.get("theme") || store("theme") || (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  state.theme = theme === "dark" ? "dark" : "light";
  route();
})();

/* For the browser tests: the page's own data and actions, so a test can compare them with the records. */
window.PRACOWNIA = { W, RECORDS, NOW, state, F, codeOf, blockedOf, recordOf, sortedRecords, asked, QUESTIONS, approach, go, setLang, openRecord, usePick, render, REFS, LEARNER, MEMBER, GROUP, MACRO, SERIES, registryCsv, CSV_COLUMNS };
