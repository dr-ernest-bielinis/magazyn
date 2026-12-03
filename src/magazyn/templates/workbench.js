"use strict";
/* Magazyn: the workbench of the model.
   The page shows the records of the calibrations measured so far and writes the settings of a new run.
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
  points: v => (missing(v) ? DASH : (v > 0 ? "+" : "") + tidy(nf(1).format(v * 100)) + NB + L("pkt proc.", "points")),
};
function plForm(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  return n === 1 ? one : (b >= 2 && b <= 4 && !(a >= 12 && a <= 14)) ? few : many;
}
const nOf = (n, pl, en) => F.int(n) + NB + L(plForm(n, ...pl), n === 1 ? en[0] : en[1]);
const nProducts = n => nOf(n, ["produkt", "produkty", "produktów"], ["product", "products"]);
const nTests = n => nOf(n, ["test", "testy", "testów"], ["test", "tests"]);
const nVariables = n => nOf(n, ["zmienna", "zmienne", "zmiennych"], ["variable", "variables"]);
const nGroups = n => nOf(n, ["grupa", "grupy", "grup"], ["group", "groups"]);
const inGroups = n => L(`w${NB}${F.int(n)}${NB}${n === 1 ? "grupie" : "grupach"}`, `in ${F.int(n)}${NB}${n === 1 ? "group" : "groups"}`);
const nWeeks = n => nOf(n, ["tydzień", "tygodnie", "tygodni"], ["week", "weeks"]);
const nApproaches = n => nOf(n, ["podejście", "podejścia", "podejść"], ["approach", "approaches"]);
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
   Every pair is [Polish, English]. */
const LEARNER = {
  boosting_poisson: {
    name: ["Drzewa wzmacniane, strata Poissona", "Boosted trees, Poisson loss"],
    say: ["Kilkaset drzew decyzyjnych budowanych po kolei, każde poprawia błąd poprzednich. Uczy się mnożnika poziomu produktu ze stratą właściwą dla liczby sprzedanych sztuk; progi i zależności między zmiennymi znajduje sam.",
      "A few hundred decision trees built one after another, each correcting the error of those before it. It learns a multiplier of the product's level with the loss that suits counts of units sold; it finds thresholds and interactions by itself."],
    refs: ["gbm", "trees", "sklearn"],
  },
  boosting_squared: {
    name: ["Drzewa wzmacniane, błąd kwadratowy", "Boosted trees, squared error"],
    say: ["Te same drzewa, uczone na zwykłym błędzie kwadratowym zamiast straty Poissona. Zestawienie obu pokazuje, ile daje sama strata dopasowana do liczby sztuk.",
      "The same trees, trained on the plain squared error instead of the Poisson loss. Side by side the two show what the loss made for counts is worth on its own."],
    refs: ["gbm", "sklearn"],
  },
  glm_poisson: {
    name: ["Regresja Poissona z karą grzbietową", "Poisson regression with a ridge penalty"],
    say: ["Model liniowy na skali logarytmu: każda zmienna ma jeden współczynnik, który da się przeczytać. Prosty i przejrzysty punkt odniesienia: pokazuje, ile z trafności drzew bierze się z nieliniowości.",
      "A model that is linear on the log scale: every variable has one coefficient that can be read. A simple, transparent point of reference: it shows how much of the trees' accuracy comes from non-linearity."],
    refs: ["glm", "ridge", "sklearn"],
  },
};
const MEMBER = {
  model: { name: ["krzywa modelu", "the model's curve"], say: ["tygodnie tak, jak je przewiduje sam model", "the weeks as the model itself forecasts them"] },
  copy: { name: ["zeszły rok na nowym kalendarzu", "last year on the new calendar"], say: ["tygodnie zeszłego roku, przesunięte tam, gdzie święta i dni SNAP wypadają w roku planu", "last year's weeks, moved to where holidays and SNAP days fall in the plan year"] },
  season: { name: ["linia sezonu", "the season line"], say: ["typowy rok działu z regresji sezonu i kalendarza na całej przeszłości", "the department's typical year from the regression on season and calendar over the whole past"] },
};
const GROUP_SHORT = {
  level: ["poziom i trend", "level and trend"], assortment: ["cena i asortyment", "price and assortment"], season: ["sezon", "season"],
  climate: ["klimat", "climate"], events: ["święta i wydarzenia", "holidays and events"], calendar: ["kalendarz", "calendar"],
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
const refItem = k => h("li", {}, REFS[k][0], REFS[k][1] ? [" ", h("a", { href: REFS[k][1], target: "_blank", rel: "noopener", text: L("otwórz", "open") })] : null);
const refs = (...keys) => [head3(L("Źródła", "Sources")), h("ol", { class: "refs" }, ...keys.map(refItem))];

const learnerName = key => pick(LEARNER[key].name);
const groupName = key => pick(NAMES.group[key]);
const ALL_GROUPS = Object.keys(OPT.groups);
function groupsText(groups) {
  const out = ALL_GROUPS.filter(g => !groups.includes(g));
  if (!out.length) return L(`wszystkie grupy zmiennych (${ALL_GROUPS.length})`, `all ${ALL_GROUPS.length} groups of variables`);
  return L(`bez grup: ${out.map(g => GROUP_SHORT[g][0]).join(", ")}`, `without: ${out.map(g => GROUP_SHORT[g][1]).join(", ")}`);
}
function lineText(line) {
  if (line.length === OPT.members.length) return L(`linia tygodni: średnia ${line.length} prognoz`, `weekly line: mean of the ${line.length} forecasts`);
  return L("linia tygodni: ", "weekly line: ") + line.map(m => pick(MEMBER[m].name)).join(" + ");
}
const variablesOf = groups => groups.reduce((n, g) => n + OPT.groups[g], 0);
const codeOf = p => `learner=${p.learner};groups=${ALL_GROUPS.filter(g => p.groups.includes(g)).join(",")};line=${OPT.members.filter(m => p.line.includes(m)).join(",")}`;
// what keeps a choice out of the client app: the same two questions the pipeline asks (planrun.publishable)
const blockedOf = p => [p.learner !== OPT.client.learner && "learner", OPT.members.filter(m => p.line.includes(m)).join() !== OPT.client.line.join() && "line"].filter(Boolean);
const recordOf = code => RECORDS.find(r => r.code === code);
const isNow = r => r.id === W.selected;
const stateName = () => ({ CA: L("Kalifornia", "California"), TX: L("Teksas", "Texas"), WI: "Wisconsin" }[NOW.data.state] || NOW.data.state);
const githubRun = () => `https://github.com/${W.repository}/actions/workflows/${W.workflow}`;
const blockedText = blocked => [
  blocked.includes("learner") && L("Aplikacja klienta opisuje słowami i równaniami drzewa wzmacniane ze stratą Poissona. Inny algorytm można tu zmierzyć i porównać; jej inputem zostanie dopiero wtedy, gdy dostanie w niej własny opis.",
    "The client app explains boosted trees with a Poisson loss, in words and equations. Another algorithm can be measured and compared here; it becomes the app's input only once the app has a description of its own for it."),
  blocked.includes("line") && L("Aplikacja klienta opisuje linię tygodni jako średnią trzech prognoz. Inny skład linii można tu zmierzyć i porównać.",
    "The client app explains the weekly line as the mean of three forecasts. Another make-up of the line can be measured and compared here."),
].filter(Boolean).join(" ");

/* ---------------------------------------------------------------- measures of a record */
const CHOICE = NOW.tests.choice_folds, N_TESTS = NOW.tests.folds.length;
const choiceSpan = () => span(NOW.tests.folds[0].plan_start, NOW.tests.folds[CHOICE - 1].plan_start);
const laterSpan = () => span(NOW.tests.folds[CHOICE].plan_start, NOW.tests.folds[N_TESTS - 1].plan_start);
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
/* The table can be narrowed to one question: the approaches that differ from the one selected now in one choice only. */
const same = (a, b) => a.join() === b.join();
const QUESTIONS = {
  all: { name: () => L("Wszystkie", "All"), keep: () => true },
  learner: { name: () => L("Algorytm", "Algorithm"), keep: r => same(r.groups, NOW.groups) && same(r.line, NOW.line) },
  groups: { name: () => L("Zmienne", "Variables"), keep: r => r.learner === NOW.learner && same(r.line, NOW.line) },
  line: { name: () => L("Linia tygodni", "Weekly line"), keep: r => r.learner === NOW.learner && same(r.groups, NOW.groups) },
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
    isNow(r) && h("span", { class: "chip now" }, h("i"), L("wybrane teraz", "selected now")),
    !isNow(r) && !r.blocked.length && h("span", { class: "chip plan" }, L("może zasilić aplikację klienta", "can feed the client app")),
    !isNow(r) && r.blocked.length > 0 && h("span", { class: "chip" }, L("tylko pomiar", "measured only")),
  ];
}
function specRows(r) {
  const s = r.model.spec, m = r.model;
  const rows = [
    [L("Algorytm", "Algorithm"), learnerName(r.learner), `${s.library} ${s.version} · ${s.estimator}`],
    s.trees != null && [L("Drzewa", "Trees"), F.int(s.trees), L(`do ${s.max_leaf_nodes} liści, co najmniej ${s.min_samples_leaf} przykładów w liściu`, `up to ${s.max_leaf_nodes} leaves, at least ${s.min_samples_leaf} examples per leaf`)],
    s.trees != null && [L("Tempo uczenia", "Learning rate"), F.dec(s.learning_rate, 2), L(`regularyzacja L2: ${F.dec(s.l2_regularization, 0)}`, `L2 regularisation: ${F.dec(s.l2_regularization, 0)}`)],
    s.alpha != null && [L("Kara grzbietowa", "Ridge penalty"), F.dec(s.alpha, 3), L(`metoda: ${s.solver}, najwyżej ${s.max_iter} kroków`, `solver: ${s.solver}, at most ${s.max_iter} steps`)],
    s.tail != null && [L("Wartości skrajne", "Extreme values"), F.pct(s.tail, 1), L("tyle wierszy z każdego końca zmiennej jest ściągane do wartości brzegowej", "this share of the rows at each end of a variable is pulled in to the value at its edge")],
    [L("Strata", "Loss"), s.loss === "poisson" ? L("Poissona", "Poisson") : L("błąd kwadratowy", "squared error"), s.link === "log" ? L("łącze logarytmiczne: prognoza zawsze dodatnia", "log link: a forecast is always positive") : L("bez łącza; prognoza ujemna staje się zerem", "no link; a negative forecast becomes zero")],
    [L("Zmienne", "Variables"), F.int(m.features), inGroups(Object.keys(m.feature_groups).length)],
    [L("Dane uczące", "Training data"), F.int(m.rows), L(`wierszy z ${F.int(m.rows_possible)} możliwych; model końcowy uczy się na wszystkich ${r.data.weeks} tygodniach danych`, `rows of ${F.int(m.rows_possible)} possible; the final model learns from all ${r.data.weeks} weeks of the data`)],
    [L("Linia tygodni", "Weekly line"), L(`${r.line.length} z ${OPT.members.length} prognoz`, `${r.line.length} of ${OPT.members.length} forecasts`), r.line.map(k => pick(MEMBER[k].name)).join(" + ")],
    [L("Górna granica prognozy", "Upper bound on a forecast"), `${F.dec(m.guard.factor, 0)} × ${L("rekord tygodnia", "the record week")}`, L(`zmieniła ${F.int(m.guard.test_weeks)} z ${F.int(m.guard.test_of_weeks)} prognoz w testach, ${F.int(m.guard.plan_weeks)} w planie`, `changed ${F.int(m.guard.test_weeks)} of ${F.int(m.guard.test_of_weeks)} forecasts in the tests, ${F.int(m.guard.plan_weeks)} in the plan`)],
  ].filter(Boolean);
  return h("div", { class: "facts spec" }, ...rows.map(([name, value, note]) => h("div", {}, h("span", { text: name }), h("b", { text: value }), h("small", { text: note }))));
}
function groupsTable(r) {
  return table([L("Grupa zmiennych", "Group of variables"), L("Zmienne", "Variables"), L("Wzrost błędu po wymieszaniu", "Rise of the error when shuffled")],
    Object.entries(r.model.feature_groups).map(([g, n]) => [groupName(g), F.int(n), r.model.importance[g] && !missing(r.model.importance[g].product_week) ? (r.model.importance[g].product_week > 0 ? "+" : "") + F.pct(r.model.importance[g].product_week, 1) : DASH]));
}
const importanceNote = () => para(L("Wzrost błędu: o ile rośnie błąd prognoz ostatniego testu (produkt-tydzień), gdy wartości grupy zostaną losowo wymieszane między wierszami. Wartość bliska zeru oznacza, że model z grupy prawie nie korzysta.",
  "Rise of the error: how much the error of the last test's forecasts (product-week) grows when the values of a group are shuffled across rows. A value close to zero means the model hardly uses the group."));
function testsTable(r, against) {
  const other = against && against.id !== r.id ? against : null;
  const head = [L("Plan od", "Plan from"), L("Produkty", "Products"), L("R² roku produktu", "R² of the product-year"), other && L("wybrane teraz", "selected now"),
    L("R² tygodni sklepu", "R² of the store's weeks"), other && L("wybrane teraz", "selected now")].filter(Boolean);
  const rows = r.tests.folds.map((f, k) => [
    [h("i", { class: "mark" + (k < r.tests.choice_folds ? "" : " later") }), dNum(iso(f.plan_start))], F.int(f.n), F.pct(f.year_r2),
    other && F.pct(other.tests.folds[k].year_r2), F.pct(f.week_r2), other && F.pct(other.tests.folds[k].week_r2)].filter(c => c !== null && c !== false));
  return [table(head, rows), testsKey(r)];
}
const testsKey = r => h("div", { class: "tests-key", style: "padding-left:0;padding-top:10px" },
  h("span", {}, h("i"), L(`testy wyboru (${r.tests.choice_folds})`, `tests of the choice (${r.tests.choice_folds})`)),
  h("span", {}, h("i", { class: "later" }), L(`późniejsze testy (${r.tests.folds.length - r.tests.choice_folds})`, `later tests (${r.tests.folds.length - r.tests.choice_folds})`)));
function checksText(r) {
  const c = r.checks.verify_plan;
  return L(`Druga, niezależna implementacja policzyła wyniki od nowa z surowych plików i porównała ${F.int(c.comparisons)} liczb z zapisem: ${F.int(c.differences)} różnic.`,
    `A second, independent implementation computed the results again from the raw files and compared ${F.int(c.comparisons)} numbers with the record: ${F.int(c.differences)} differences.`);
}
function openRecord(r) {
  openDrawer({
    title: learnerName(r.learner), sub: `${groupsText(r.groups)} · ${lineText(r.line)}`,
    body: () => [
      h("div", { class: "tools-row" }, ...chips(r)),
      para(pick(LEARNER[r.learner].say)),
      r.blocked.length ? para(blockedText(r.blocked)) : null,
      head3(L("Trafność", "Accuracy")),
      table([L("Miara", "Measure"), L("Testy wyboru", "Tests of the choice"), L("Późniejsze testy", "Later tests"), L("Trening", "Training")], [
        [L("R² roku produktu", "R² of the product-year"), F.pct(r.accuracy.year.choice.chosen), F.pct(r.accuracy.year.choice.confirmed), F.pct(r.accuracy.year.train_r2)],
        [L("R² tygodni sklepu", "R² of the store's weeks"), F.pct(r.accuracy.week.choice.chosen), F.pct(r.accuracy.week.choice.confirmed), F.pct(r.accuracy.week.train_r2)],
      ]),
      para(L(`Na wszystkich testach razem (${r.tests.folds.length}): R² roku produktu ${F.pct(r.accuracy.year.test_r2)} (zamawianie jak rok wcześniej: ${F.pct(r.accuracy.year.last_year_r2)}), R² miesiąca produktu ${F.pct(r.accuracy.month.test_r2)} (trening ${F.pct(r.accuracy.month.train_r2)}), typowa pomyłka tygodnia sklepu ${F.pct(r.accuracy.week.test_mape)}, pomyłka rocznej sumy sklepu ${F.pct(r.accuracy.week.test_year_error)} (trening ${F.pct(r.accuracy.week.train_year_error)}). R² tygodni liczy się w obrębie roku, więc pomyłka rocznego poziomu obniża je od razu.`,
        `On all tests together (${r.tests.folds.length}): R² of the product-year ${F.pct(r.accuracy.year.test_r2)} (ordering as a year earlier: ${F.pct(r.accuracy.year.last_year_r2)}), R² of the product-month ${F.pct(r.accuracy.month.test_r2)} (training ${F.pct(r.accuracy.month.train_r2)}), typical error of a store week ${F.pct(r.accuracy.week.test_mape)}, error of the store's yearly total ${F.pct(r.accuracy.week.test_year_error)} (training ${F.pct(r.accuracy.week.train_year_error)}). The R² of the weeks is taken within a year, so an error of the yearly level lowers it at once.`)),
      head3(L("Test po teście", "Test by test")),
      ...testsTable(r, NOW),
      head3(L("Ustawienia", "Settings")),
      specRows(r),
      head3(L("Grupy zmiennych", "Groups of variables")),
      groupsTable(r), importanceNote(),
      head3(L("Kontrola", "Check")),
      para(checksText(r)),
      para(L(`Plan z tej kalibracji: ${F.int(r.plan.units)} szt. na rok od ${dNum(iso(r.data.plan_start))}. Przeliczono ${dNum(iso(r.generated))}, Magazyn ${r.version}.`,
        `The plan of this calibration: ${F.int(r.plan.units)} units for the year from ${dNum(iso(r.data.plan_start))}. Computed on ${dNum(iso(r.generated))}, Magazyn ${r.version}.`)),
      codeBox("recordCode", r.code),
      h("div", { class: "tools-row" }, h("button", { class: "btn primary", id: "useRecord", onclick: () => { usePick(r); closeDrawer(); go("new"); } }, L("Użyj tych ustawień w nowym przeliczeniu", "Use these settings in a new run"))),
      ...refs(...LEARNER[r.learner].refs),
    ],
  });
}
function usePick(r) { state.pick = { learner: r.learner, groups: [...r.groups], line: [...r.line], publish: false }; }

/* ================================================================ view: selected now */
function tile(name, value, what, more) {
  return h("div", { class: "kpi" }, h("div", { class: "top" }, h("div", { class: "name" }, h("i", { class: "dot-plan" }), name)),
    h("div", { class: "val num", text: value }), h("div", { class: "what", text: what }), h("div", { class: "more", html: more }));
}
function viewNow() {
  const r = NOW, a = r.accuracy;
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${r.data.store}`, `The workbench of the model · Walmart store ${r.data.store}`) }),
      h("h1", { id: "headline", text: L("Ten model zasila teraz aplikację klienta", "This model feeds the client app now") }),
      h("p", { class: "lead", id: "lead", html: L(
        `<b>${learnerName(r.learner)}</b>, ${nVariables(r.model.features)} ${inGroups(Object.keys(r.model.feature_groups).length)}, linia tygodni z${NB}${r.line.length}${NB}${r.line.length === 1 ? "prognozy" : "prognoz"}. Przeliczony ${dLong(iso(r.generated))} na ${F.int(r.data.weeks)} tygodniach sprzedaży ${F.int(r.data.products)} produktów.`,
        `<b>${learnerName(r.learner)}</b>, ${nVariables(r.model.features)} ${inGroups(Object.keys(r.model.feature_groups).length)}, a weekly line made of ${r.line.length}${NB}${r.line.length === 1 ? "forecast" : "forecasts"}. Computed on ${dLong(iso(r.generated))} from ${F.int(r.data.weeks)} weeks of sales of ${F.int(r.data.products)} products.`) })),
    h("section", { class: "card" }, h("div", { class: "kpis", id: "tiles" },
      tile(L("R² roku produktu", "R² of the product-year"), F.pct(a.year.test_r2), L(`test: plany na rok naprzód (${r.tests.folds.length})`, `test: plans of a year ahead (${r.tests.folds.length})`),
        L(`Trening <b>${F.pct(a.year.train_r2)}</b>. Zamawianie jak rok wcześniej: ${F.pct(a.year.last_year_r2)}.`, `Training <b>${F.pct(a.year.train_r2)}</b>. Ordering as a year earlier: ${F.pct(a.year.last_year_r2)}.`)),
      tile(L("R² miesiąca produktu", "R² of the product-month"), F.pct(a.month.test_r2), L("test: lista zakupów na miesiąc", "test: the purchase list of a month"),
        L(`Trening <b>${F.pct(a.month.train_r2)}</b>. Te same miesiące rok wcześniej: ${F.pct(a.month.last_year_r2)}.`, `Training <b>${F.pct(a.month.train_r2)}</b>. The same months a year earlier: ${F.pct(a.month.last_year_r2)}.`)),
      tile(L("R² tygodni sklepu", "R² of the store's weeks"), F.pct(a.week.test_r2), L("test: tygodnie w obrębie roku", "test: the weeks within a year"),
        L(`Trening <b>${F.pct(a.week.train_r2)}</b>. Granica wiedzy po fakcie: ${F.pct(a.week.hindsight_r2)}.`, `Training <b>${F.pct(a.week.train_r2)}</b>. The limit of hindsight: ${F.pct(a.week.hindsight_r2)}.`)),
      tile(L("Plan", "The plan"), F.int(r.plan.units), L(`sztuk na rok od ${dNum(iso(r.data.plan_start))} (${nWeeks(r.data.horizon)})`, `units for the year from ${dNum(iso(r.data.plan_start))} (${nWeeks(r.data.horizon)})`),
        L(`Mniej niż rok wcześniej: <b>${nProducts(r.plan.less)}</b>, więcej: <b>${nProducts(r.plan.more)}</b>.`, `Less than a year earlier: <b>${nProducts(r.plan.less)}</b>, more: <b>${nProducts(r.plan.more)}</b>.`))),
      h("div", { class: "cta" },
        h("a", { class: "btn primary", id: "openClient", href: "index.html" }, icon("client"), L("Otwórz aplikację klienta", "Open the client app")),
        h("a", { class: "btn", href: "#/approaches" }, L(`Porównaj z innymi (${nApproaches(RECORDS.length)})`, `Compare with the others (${nApproaches(RECORDS.length)})`)),
        h("a", { class: "btn", href: "#/new" }, L("Nowe przeliczenie", "New run")))),
    card(L("Ustawienia modelu", "Settings of the model"), pick(LEARNER[r.learner].say), h("div", { class: "body", id: "spec" }, specRows(r))),
    h("div", { class: "grid-2" },
      card(L("Grupy zmiennych", "Groups of variables"), L("Co model wie o produkcie i o tygodniu, którego dotyczy prognoza.", "What the model knows about the product and about the week being forecast."),
        h("div", { class: "body", id: "groups" }, groupsTable(r), h("div", { class: "prose", style: "margin-top:12px" }, importanceNote()))),
      card(L("Test po teście", "Test by test"), L(`Każdy test to plan na rok, którego model nie widział. Wybór podejścia opiera się na najstarszych testach (${r.tests.choice_folds}).`, `Every test is the plan of a year the model has not seen. The choice between approaches rests on the oldest tests (${r.tests.choice_folds}).`),
        h("div", { class: "body", id: "tests" }, ...testsTable(r)))),
    card(L("Kontrola i pochodzenie", "Check and provenance"), null, h("div", { class: "body prose", id: "provenance" },
      para(checksText(r)),
      para(L(`Dane: prawdziwa sprzedaż sklepu Walmart ${r.data.store} (${stateName()}) z konkursu M5, ${span(r.data.first_week, r.data.last_week_end)}. Odciski plików (SHA-256): ${r.data.files.map(f => `${f.name} ${f.sha256.slice(0, 12)}…`).join(", ")}.`,
        `Data: real sales of Walmart store ${r.data.store} (${stateName()}) from the M5 competition, ${span(r.data.first_week, r.data.last_week_end)}. File fingerprints (SHA-256): ${r.data.files.map(f => `${f.name} ${f.sha256.slice(0, 12)}…`).join(", ")}.`)),
      para(L(`Oprogramowanie: Magazyn ${r.version}, Python ${r.software.python}, scikit-learn ${r.software.scikit_learn}, numpy ${r.software.numpy}, pandas ${r.software.pandas}.`,
        `Software: Magazyn ${r.version}, Python ${r.software.python}, scikit-learn ${r.software.scikit_learn}, numpy ${r.software.numpy}, pandas ${r.software.pandas}.`)),
      codeBox("nowCode", r.code))),
  ];
}

/* ================================================================ view: approaches */
function leaderText() {
  const best = bestOf("year_chosen"), value = F.pct(best.accuracy.year.choice.chosen);
  if (RECORDS.length === 1) return L("Zmierzono na razie jedno podejście: to, które zasila aplikację klienta. Każde nowe przeliczenie dopisuje tu wiersz.", "One approach has been measured so far: the one that feeds the client app. Every new run adds a row here.");
  if (isNow(best)) return L(`Na testach wyboru najwyższe R² roku produktu ma podejście wybrane teraz: ${value}.`, `On the tests of the choice the approach selected now has the highest R² of the product-year: ${value}.`);
  // is the lead larger than the spread of the selected approach between its own tests? The words follow the numbers.
  // both from the values as they are shown (a tenth of a percentage point), so the sentence agrees with the table
  const shown = v => Math.round(v * 1000) / 1000, range = NOW.accuracy.year.test_r2_range;
  const lead = shown(best.accuracy.year.choice.chosen) - shown(NOW.accuracy.year.choice.chosen), spread = shown(range[1]) - shown(range[0]);
  if (lead < 0.0005) return L(`Na testach wyboru R² roku produktu podejścia wybranego teraz (${F.pct(NOW.accuracy.year.choice.chosen)}) jest równe najwyższemu zmierzonemu, z dokładnością do 0,1 pkt proc.`,
    `On the tests of the choice the R² of the product-year of the approach selected now (${F.pct(NOW.accuracy.year.choice.chosen)}) equals the highest one measured, to the tenth of a percentage point.`);
  const verdict = lead < spread
    ? L(`Przewaga ${F.points(lead).replace("+", "")} jest mniejsza niż rozrzut wybranego podejścia między jego testami (${F.points(spread).replace("+", "")}).`, `The lead of ${F.points(lead).replace("+", "")} is smaller than the spread of the selected approach between its own tests (${F.points(spread).replace("+", "")}).`)
    : L(`Przewaga ${F.points(lead).replace("+", "")} jest większa niż rozrzut wybranego podejścia między jego testami (${F.points(spread).replace("+", "")}).`, `The lead of ${F.points(lead).replace("+", "")} is larger than the spread of the selected approach between its own tests (${F.points(spread).replace("+", "")}).`);
  return L(`Na testach wyboru najwyższe R² roku produktu ma: ${approach(best)} (${value}); wybrane teraz: ${F.pct(NOW.accuracy.year.choice.chosen)}. ${verdict}`,
    `On the tests of the choice the highest R² of the product-year belongs to: ${approach(best)} (${value}); selected now: ${F.pct(NOW.accuracy.year.choice.chosen)}. ${verdict}`);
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
    all: L("Wszystkie zmierzone podejścia.", "Every approach measured."),
    learner: L("Te same zmienne i ta sama linia tygodni co teraz; różni się tylko algorytm.", "The same variables and the same weekly line as now; only the algorithm differs."),
    groups: L("Ten sam algorytm i ta sama linia tygodni co teraz; różnią się tylko grupy zmiennych.", "The same algorithm and the same weekly line as now; only the groups of variables differ."),
    line: L("Ten sam model co teraz; różni się tylko skład linii tygodni.", "The same model as now; only the make-up of the weekly line differs."),
  }[state.question];
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${NOW.data.store}`, `The workbench of the model · Walmart store ${NOW.data.store}`) }),
      h("h1", { text: L("Zmierzone podejścia", "The approaches measured") }),
      h("p", { class: "lead", id: "leader", text: leaderText() })),
    h("div", { class: "advice", id: "rule", html: L(
      `<b>Jak wybierać.</b> O wyborze podejścia decydują <b>testy wyboru</b>, czyli najstarsze (${CHOICE}): plany od ${choiceSpan()}. <b>Późniejsze testy</b> (plany od ${laterSpan()}) nie biorą udziału w wyborze; mówią, ile wybór jest wart na latach, których nie użyto do decyzji. Wybieranie po późniejszych testach byłoby dopasowaniem do testu.`,
      `<b>How to choose.</b> The <b>tests of the choice</b> decide between approaches: the oldest ones (${CHOICE}), plans from ${choiceSpan()}. The <b>later tests</b> (plans from ${laterSpan()}) take no part in the choice; they say what the choice is worth on years that were not used for the decision. Choosing by the later tests would be fitting to the test.`) }),
    h("section", { class: "card" },
      h("header", {}, h("div", { class: "t" }, h("h2", { id: "shownCount", text: nApproaches(shown.length) }),
        h("p", { class: "sub", id: "questionText", text: `${questionText} ${L("R² na testach: plan na rok naprzód, którego model nie widział. Kliknij wiersz, żeby zobaczyć ustawienia i każdy test osobno; kliknij nagłówek, żeby posortować.", "R² on the tests: the plan of a year ahead that the model has not seen. Click a row for the settings and every test on its own; click a header to sort.")}` })),
        h("div", { class: "seg", id: "questions", role: "group", "aria-label": L("Co porównać", "What to compare") },
          ...Object.entries(QUESTIONS).map(([key, q]) => h("button", { "data-question": key, "aria-pressed": String(state.question === key), onclick: () => { state.question = key; state.sort = key === "line" ? "week_chosen" : "year_chosen"; state.desc = true; render(); },
            text: `${q.name()} ${RECORDS.filter(q.keep).length}` })))),
      h("div", { class: "body flush" }, h("div", { class: "scroll-x" }, h("table", { id: "board" },
        h("thead", {},
          h("tr", {}, h("th", { class: "l", rowspan: "2", text: L("Podejście", "Approach") }),
            h("th", { class: "group sep", colspan: "2", text: L("R² roku produktu", "R² of the product-year") }),
            h("th", { class: "group sep", colspan: "2", text: L("R² tygodni sklepu", "R² of the store's weeks") }),
            h("th", { class: "group sep", text: L("R² miesiąca", "R² of the month") }),
            h("th", { class: "group sep", text: L("Trening", "Training") }),
            h("th", { class: "group sep", text: L("Plan", "Plan") })),
          h("tr", {}, sortHead("year_chosen", L("testy wyboru", "tests of the choice"), "sep"), sortHead("year_later", L("późniejsze testy", "later tests")),
            sortHead("week_chosen", L("testy wyboru", "tests of the choice"), "sep"), sortHead("week_later", L("późniejsze testy", "later tests")),
            sortHead("month_test", L("wszystkie testy", "all tests"), "sep"), sortHead("year_train", L("R² roku produktu", "R² of the product-year"), "sep"),
            sortHead("plan", L("sztuk", "units"), "sep"))),
        h("tbody", {}, ...shown.map(r => h("tr", { class: "click" + (isNow(r) ? " now" : ""), "data-id": r.id, tabindex: "0", onclick: () => openRecord(r), onkeydown: e => { if (e.key === "Enter") openRecord(r); } },
          h("td", { class: "name" }, h("b", { text: learnerName(r.learner) }), h("span", { text: groupsText(r.groups) }), h("span", { text: lineText(r.line) }), ...chips(r)),
          cell(r, "year_chosen", "sep"), cell(r, "year_later"), cell(r, "week_chosen", "sep"), cell(r, "week_later"), cell(r, "month_test", "sep"), cell(r, "year_train", "sep"), cell(r, "plan", "sep")))))))),
    h("div", { class: "prose" }, para(L(
      "Pogrubienie: najwyższa wartość na testach wyboru wśród pokazanych podejść. R² tygodni sklepu mówi, jak dobrze linia odtwarza wahania w obrębie roku; wartość ujemna znaczy, że stała średnia roku trafiałaby lepiej. Trening to model końcowy na latach, które widział; nigdy nie jest miarą jakości planu.",
      "Bold: the highest value on the tests of the choice among the approaches shown. The R² of the store's weeks says how well the line follows the swings within a year; a negative value means the flat yearly mean would do better. Training is the final model on years it has seen; it is never a measure of the plan's quality."))),
  ];
}

/* ================================================================ view: new run */
function toggle(list, key, all) {
  const next = list.includes(key) ? list.filter(k => k !== key) : all.filter(k => k === key || list.includes(k));
  return next.length ? next : list;  // the last one stays: a model needs a variable, a line needs a forecast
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
  const importance = g => (NOW.model.importance[g] && !missing(NOW.model.importance[g].product_week) ? NOW.model.importance[g].product_week : null);
  const copyLabel = L("Kopiuj ustawienia", "Copy the settings");
  const command = `gh workflow run ${W.workflow} -R ${W.repository} -f settings="${code}" -f publish=${p.publish}`;
  const verdict = known
    ? h("div", { class: "verdict", id: "known" }, h("b", { text: isNow(known) ? L("To ustawienia, które teraz zasilają aplikację klienta.", "These are the settings that feed the client app now.") : L("To podejście jest już zmierzone.", "This approach has already been measured.") }), " ",
      L(`R² roku produktu na testach wyboru ${F.pct(known.accuracy.year.choice.chosen)}, na późniejszych ${F.pct(known.accuracy.year.choice.confirmed)}. Nowe przeliczenie na tych samych danych odtworzy te liczby; na nowych danych da nową kalibrację.`,
        `R² of the product-year on the tests of the choice ${F.pct(known.accuracy.year.choice.chosen)}, on the later ones ${F.pct(known.accuracy.year.choice.confirmed)}. A new run on the same data reproduces these numbers; on new data it gives a new calibration.`), " ",
      h("button", { class: "btn quiet", id: "seeKnown", onclick: () => openRecord(known) }, L("Zobacz wynik", "See the result")))
    : h("div", { class: "verdict", id: "unknown" }, h("b", { text: L("Tego podejścia jeszcze nie zmierzono.", "This approach has not been measured yet.") }), " ",
      L("Przeliczenie policzy je na tych samych testach co pozostałe i dopisze wiersz do tabeli podejść.", "A run computes it on the same tests as the others and adds a row to the table of approaches."));
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${NOW.data.store}`, `The workbench of the model · Walmart store ${NOW.data.store}`) }),
      h("h1", { text: L("Nowe przeliczenie", "New run") }),
      h("p", { class: "lead", text: L("Wybierz algorytm, zmienne i skład linii tygodni. Przeliczenie uruchamiasz jednym kliknięciem na GitHubie; aplikacja klienta dostaje nowy input dopiero po Twoim zatwierdzeniu.",
        "Choose the algorithm, the variables and the make-up of the weekly line. You start the run with one click on GitHub; the client app gets its new input only after your approval.") })),
    h("div", { class: "builder" },
      h("div", { class: "picks" },
        card(L("Algorytm", "Algorithm"), L("Jak z danych o produkcie i tygodniu powstaje prognoza.", "How a forecast is made from what is known about the product and the week."),
          h("div", { class: "body" }, h("div", { class: "opts", id: "learners" }, ...OPT.learners.map(key =>
            option("radio", "learner", p.learner === key, learnerName(key), key === NOW.learner ? L("wybrany teraz", "selected now") : "", pick(LEARNER[key].say), () => set({ learner: key }), "learner-" + key))))),
        card(L("Zmienne", "Variables"), L(`${nVariables(variablesOf(p.groups))} ${inGroups(p.groups.length)}. Obok: o ile rośnie błąd modelu wybranego teraz, gdy grupę wymieszać.`, `${nVariables(variablesOf(p.groups))} ${inGroups(p.groups.length)}. On the right: how much the error of the model selected now rises when the group is shuffled.`),
          h("div", { class: "body" }, h("div", { class: "opts", id: "groupsPick" }, ...ALL_GROUPS.map(g =>
            option("checkbox", "group", p.groups.includes(g), groupName(g), importance(g) == null ? "" : (importance(g) > 0 ? "+" : "") + F.pct(importance(g), 1),
              nVariables(OPT.groups[g]), () => set({ groups: toggle(p.groups, g, ALL_GROUPS) }), "group-" + g))),
            h("p", { class: "hint", style: "margin-top:10px", text: L("Co najmniej jedna grupa zostaje zaznaczona. Poziom produktu wchodzi do prognozy zawsze: model przewiduje mnożnik tego poziomu.", "At least one group stays selected. The product's level always enters a forecast: the model predicts a multiplier of that level.") }))),
        card(L("Linia tygodni", "Weekly line"), L("Roczną ilość daje model. Linia rozkłada ją na tygodnie: jest średnią zaznaczonych prognoz, z równymi wagami.", "The model gives the yearly quantity. The line spreads it over the weeks: it is the mean of the selected forecasts, with equal weights."),
          h("div", { class: "body" }, h("div", { class: "opts", id: "linePick" }, ...OPT.members.map(m =>
            option("checkbox", "member", p.line.includes(m), pick(MEMBER[m].name).replace(/^./, c => c.toUpperCase()), "", pick(MEMBER[m].say).replace(/^./, c => c.toUpperCase()), () => set({ line: toggle(p.line, m, OPT.members) }), "member-" + m)))))),
      h("section", { class: "card run", id: "run" },
        h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Twoje przeliczenie", "Your run") }),
          h("p", { class: "sub", id: "pickText", text: `${learnerName(p.learner)}; ${groupsText(p.groups)}; ${lineText(p.line)}` }))),
        h("div", { class: "body stack" },
          verdict,
          h("div", { class: "opts", id: "mode" },
            option("radio", "mode", !p.publish, L("Tylko zmierz", "Measure only"), "", L("Wynik trafia do tabeli podejść. Aplikacja klienta się nie zmienia.", "The result goes to the table of approaches. The client app does not change."), () => set({ publish: false }), "mode-measure"),
            h("label", { class: "opt" + (p.publish ? " on" : "") + (blocked.length ? " off" : "") },
              h("input", { type: "radio", name: "mode", id: "mode-publish", checked: p.publish, disabled: blocked.length > 0, onchange: () => set({ publish: true }) }),
              h("b", { text: L("Zaproponuj jako input aplikacji klienta", "Propose as the client app's input") }), h("span", { class: "n" }),
              h("p", { id: "publishNote", text: blocked.length ? blockedText(blocked) : L("Po przeliczeniu i kontrolach powstaje propozycja zmiany. Aplikacja klienta zmienia się dopiero, gdy ją zatwierdzisz.", "After the run and its checks a proposed change is filed. The client app changes only when you approve it.") }))),
          h("div", {}, h("div", { class: "hint", style: "margin-bottom:6px", text: L("Ustawienia do wklejenia w pole „settings”", "Settings to paste into the “settings” field") }), codeBox("code", code)),
          h("ol", { class: "path", id: "steps" },
            h("li", {}, h("b", { text: L("Skopiuj ustawienia", "Copy the settings") }),
              h("button", { class: "btn", id: "copy", onclick: e => copyText(code, e.currentTarget, copyLabel) }, icon("copy"), h("span", { text: copyLabel }))),
            h("li", {}, h("b", { text: L("Uruchom na GitHubie", "Start it on GitHub") }),
              h("p", { html: L(`Przycisk <b>Run workflow</b>: wklej ustawienia w pole „settings”${p.publish ? ", zaznacz „publish”" : ", pole „publish” zostaw puste"} i potwierdź.`, `The <b>Run workflow</b> button: paste the settings into the “settings” field, ${p.publish ? "tick “publish”" : "leave “publish” empty"} and confirm.`) }),
              h("a", { class: "btn primary", id: "github", href: githubRun(), target: "_blank", rel: "noopener" }, icon("open"), h("span", { text: L("Otwórz przeliczenie na GitHubie", "Open the run on GitHub") }))),
            h("li", {}, h("b", { text: L("Zatwierdź propozycję", "Approve the proposal") }),
              h("p", { text: p.publish
                ? L("Przebieg pobiera dane, liczy model, sprawdza wynik drugą implementacją i składa propozycję z porównaniem do modelu wybranego teraz. Scalenie propozycji (Merge) to zatwierdzenie: aplikacja klienta dostaje nowy input.", "The run downloads the data, computes the model, checks the result with the second implementation and files a proposal with a comparison against the model selected now. Merging the proposal is the approval: the client app gets its new input.")
                : L("Przebieg pobiera dane, liczy model, sprawdza wynik drugą implementacją i składa propozycję z nowym wierszem tabeli podejść. Scalenie propozycji (Merge) dopisuje go tutaj.", "The run downloads the data, computes the model, checks the result with the second implementation and files a proposal with the new row of the table of approaches. Merging the proposal adds it here.") }))),
          h("details", {}, h("summary", { class: "hint", style: "cursor:pointer", text: L("To samo z terminala", "The same from a terminal") }), codeBox("command", command, "margin-top:8px"))))),
  ];
}

/* ================================================================ view: how it works */
function viewHow() {
  const r = NOW;
  const steps = [
    [L("Dane", "Data"), L(`Przebieg pobiera pliki M5 z Zenodo i sprawdza sumę kontrolną archiwum. Liczy się sprzedaż sklepu ${r.data.store}: ${nProducts(r.data.products)}, pełne tygodnie od ${span(r.data.first_week, r.data.last_week_end)} (${F.int(r.data.weeks)}). Gdy przybędą nowe tygodnie, ten sam przebieg policzy wszystko od nowa: to jest rekalibracja.`,
      `The run downloads the M5 files from Zenodo and verifies the checksum of the archive. What counts is the sales of store ${r.data.store}: ${nProducts(r.data.products)}, the full weeks of ${span(r.data.first_week, r.data.last_week_end)} (${F.int(r.data.weeks)}). When new weeks arrive, the same run computes everything again: that is a recalibration.`)],
    [L("Testy", "Tests"), L(`Testów jest ${N_TESTS}. W każdym osobny model uczy się tylko na tygodniach sprzed startu planu i przewiduje rok (${nWeeks(r.data.horizon)}), którego nie widział. Żadna zmienna, żaden współczynnik i żadna granica nie korzysta z niczego po starcie.`,
      `There are ${N_TESTS} tests. In each a separate model learns only from the weeks before the plan starts and forecasts a year (${nWeeks(r.data.horizon)}) it has not seen. No variable, no coefficient and no bound uses anything from the start on.`)],
    [L("Model końcowy i plan", "The final model and the plan"), L(`Model końcowy uczy się na wszystkich ${F.int(r.data.weeks)} tygodniach i daje plan na rok po końcu danych (${nWeeks(r.data.horizon)}). Roczną ilość daje model; linia tygodni rozkłada ją na tygodnie.`,
      `The final model learns from all ${F.int(r.data.weeks)} weeks and gives the plan of the year after the end of the data (${nWeeks(r.data.horizon)}). The model gives the yearly quantity; the weekly line spreads it over the weeks.`)],
    [L("Kontrola", "Check"), L("Druga implementacja, napisana osobno i bez kodu modelu, liczy wyniki od nowa z surowych plików i porównuje je liczba po liczbie. Zapis kalibracji dostaje pieczęć tylko przy zerze różnic; bez pieczęci nie pojawi się w tej tabeli i nie trafi do aplikacji klienta.",
      "A second implementation, written separately and without the model's code, computes the results again from the raw files and compares them number by number. The record of a calibration is stamped only at zero differences; without the stamp it does not appear in this table and cannot reach the client app.")],
    [L("Propozycja", "Proposal"), L("Przebieg niczego nie zmienia na stronie. Składa propozycję (pull request) z zapisem kalibracji i zestawieniem z modelem wybranym teraz.", "The run changes nothing on the site. It files a proposal (a pull request) with the record of the calibration and a comparison against the model selected now.")],
    [L("Zatwierdzenie", "Approval"), L("Scalenie propozycji (Merge) to Twoja decyzja. Po niej strona buduje się sama: ta pracownia dostaje nowy wiersz, a przy propozycji inputu aplikacja klienta dostaje nowe wyniki. Propozycje scalaj po kolei: każda niesie własną wersję tej strony, więc po scaleniu jednej tę, która była policzona wcześniej, uruchom jeszcze raz.",
      "Merging the proposal is your decision. After it the site rebuilds itself: this workbench gets a new row and, for a proposed input, the client app gets its new results. Merge proposals one at a time: each carries its own build of this page, so after one is merged, run again the one that was computed before it.")],
  ];
  const rules = [
    [L("Wybór na starszych testach", "The choice is made on the older tests"), L(`Podejścia porównuje się na najstarszych testach (${CHOICE}). Późniejsze (${N_TESTS - CHOICE}) tylko pokazują, ile wybór jest wart.`, `Approaches are compared on the oldest tests (${CHOICE}). The later ones (${N_TESTS - CHOICE}) only show what the choice is worth.`)],
    [L("Trening to nie test", "Training is not a test"), L("Trening (model końcowy na latach, które widział) pokazujemy obok testu, żeby było widać, ile model zapamiętał. O jakości planu mówi tylko test.", "Training (the final model on years it has seen) is shown next to the test, so that what the model has memorised is visible. Only the test speaks for the quality of the plan.")],
    [L("Mała różnica to nie powód do wymiany", "A small difference is no reason to switch"), L(`R² roku produktu modelu wybranego teraz waha się między testami od ${F.pct(r.accuracy.year.test_r2_range[0])} do ${F.pct(r.accuracy.year.test_r2_range[1])}. Testy nachodzą na siebie, a każde kolejne porównanie na tych samych latach zwiększa szansę, że wygra przypadek. Różnica mniejsza niż ten rozrzut nie jest podstawą do zmiany.`,
      `The R² of the product-year of the model selected now ranges between the tests from ${F.pct(r.accuracy.year.test_r2_range[0])} to ${F.pct(r.accuracy.year.test_r2_range[1])}. The tests overlap, and every further comparison on the same years raises the odds that chance wins. A difference smaller than this spread is no ground for a change.`)],
    [L("Równe wagi", "Equal weights"), L("Linia tygodni to średnia zaznaczonych prognoz z równymi wagami. Żadnej wagi nie dobieramy do danych.", "The weekly line is the mean of the selected forecasts with equal weights. No weight is fitted to the data.")],
    [L("Te same wiersze uczące", "The same training rows"), L("Każdy algorytm i każdy zestaw zmiennych uczy się na tych samych wierszach i jest testowany na tych samych latach. Różnica w wyniku to różnica podejścia.", "Every algorithm and every set of variables learns from the same rows and is tested on the same years. A difference in the result is a difference of approach.")],
    [L("Do klienta trafia tylko to, co aplikacja umie opisać", "Only what the app can explain reaches the client"), L("Aplikacja klienta tłumaczy model słowami i równaniami. Kalibrację, której nie umie opisać zgodnie z prawdą, można zmierzyć, ale nie opublikować.", "The client app explains the model in words and equations. A calibration it cannot describe truthfully can be measured, not published.")],
  ];
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: L(`Pracownia modelu · sklep Walmart ${r.data.store}`, `The workbench of the model · Walmart store ${r.data.store}`) }),
      h("h1", { text: L("Od kliknięcia do nowego planu", "From a click to a new plan") }),
      h("p", { class: "lead", text: L("Przeliczenie działa na serwerach GitHuba, nie w przeglądarce. Ta strona pokazuje wyniki i pisze ustawienia; niczego nie liczy i niczego nie zmienia sama.", "A run works on GitHub's servers, not in the browser. This page shows results and writes settings; it computes nothing and changes nothing by itself.") })),
    card(L("Droga jednego przeliczenia", "The path of one run"), null, h("ol", { class: "path", id: "pathSteps" }, ...steps.map(([title, text]) => h("li", {}, h("b", { text: title }), h("p", { text }))))),
    card(L("Zasady, które pilnują liczb", "The rules that keep the numbers honest"), null, h("ul", { class: "rows", id: "rules" }, ...rules.map(([title, text]) => h("li", {}, h("b", { text: title }), h("p", { text }))))),
    card(L("Literatura", "Literature"), L("Publikacje, na których opierają się podejścia i sposób ich porównywania.", "The publications the approaches and their comparison rest on."),
      h("div", { class: "body" }, h("ol", { class: "refs", id: "bibliography", style: "display:grid;gap:8px" }, ...Object.keys(REFS).map(k => h("li", { style: "font-size:13px;line-height:1.5;color:var(--ink-2)" }, REFS[k][0], REFS[k][1] ? [" ", h("a", { href: REFS[k][1], target: "_blank", rel: "noopener", text: L("otwórz", "open") })] : null))))),
  ];
}

/* ================================================================ shell and routing */
const NAV = [
  ["now", () => L("Wybrane teraz", "Selected now"), () => L("Wybrane", "Selected")],
  ["approaches", () => L("Podejścia", "Approaches"), () => L("Podejścia", "Approaches")],
  ["new", () => L("Nowe przeliczenie", "New run"), () => L("Nowe", "New run")],
  ["how", () => L("Jak to działa", "How it works"), () => L("Jak działa", "How")],
];
const VIEW = { now: viewNow, approaches: viewApproaches, new: viewNew, how: viewHow };
function store(key, value) { try { if (value === undefined) return localStorage.getItem("magazyn." + key); localStorage.setItem("magazyn." + key, value); } catch (e) { /* storage is a convenience only */ } return null; }
function renderShell() {
  document.documentElement.lang = state.lang;
  document.documentElement.dataset.theme = state.theme;
  document.title = L(`Magazyn: pracownia modelu, Walmart ${NOW.data.store}`, `Magazyn: the workbench of the model, Walmart ${NOW.data.store}`);
  $("brandSub").textContent = L("pracownia modelu", "the workbench");
  fill($("storeCard"), h("small", { text: L("Sklep", "Store") }), h("b", { text: `Walmart ${NOW.data.store}` }), h("span", { text: `${stateName()}, USA` }),
    h("span", { text: `${nProducts(NOW.data.products)} · ${nWeeks(NOW.data.weeks)}` }));
  const links = short => NAV.map(([id, long, brief]) => h("a", { href: "#/" + id, "data-view": id, "aria-current": id === state.view ? "page" : null }, icon(id), h("span", { text: short ? brief() : long() })));
  fill($("nav"), ...links(false));
  fill($("dock"), ...links(true));
  fill($("clientLink"), icon("client"), h("span", { text: L("Aplikacja klienta", "The client app") }));
  $("sideFoot").innerHTML = L(`Prawdziwa sprzedaż Walmart z konkursu M5.<br><b>Dane:</b> ${span(NOW.data.first_week, NOW.data.last_week_end)}<br><b>Zmierzone podejścia:</b> ${F.int(RECORDS.length)}`,
    `Real Walmart sales from the M5 competition.<br><b>Data:</b> ${span(NOW.data.first_week, NOW.data.last_week_end)}<br><b>Approaches measured:</b> ${F.int(RECORDS.length)}`);
  $("topStore").textContent = L("pracownia modelu", "the workbench");
  $("viewTitle").textContent = NAV.find(n => n[0] === state.view)[1]();
  $("viewStore").textContent = L(`Pracownia modelu · sklep Walmart ${NOW.data.store} · ${stateName()}`, `The workbench of the model · Walmart store ${NOW.data.store} · ${stateName()}`);
  fill($("tools"),
    h("div", { class: "seg", role: "group", "aria-label": L("Język", "Language") },
      ...["pl", "en"].map(code => h("button", { "data-lang": code, "aria-pressed": String(state.lang === code), onclick: () => setLang(code), text: code.toUpperCase() }))),
    h("button", { class: "icon-btn", id: "theme", "aria-label": L("Zmień motyw: jasny lub ciemny", "Switch theme: light or dark"), title: L("Motyw jasny lub ciemny", "Light or dark theme"), onclick: () => { state.theme = state.theme === "dark" ? "light" : "dark"; store("theme", state.theme); renderShell(); } }, icon(state.theme === "dark" ? "sun" : "moon")));
  fill($("drClose"), icon("close"));
  $("drClose").setAttribute("aria-label", L("Zamknij", "Close"));
  $("foot").textContent = L(`Pracownia modelu Magazyn działa na publicznych danych sprzedaży Walmart z konkursu M5: sklep ${NOW.data.store}, ${stateName()}. Strona zbudowana ${dNum(iso(W.generated))}, Magazyn ${W.version}.`,
    `The Magazyn workbench runs on public Walmart sales data from the M5 competition: store ${NOW.data.store}, ${stateName()}. Page built on ${dNum(iso(W.generated))}, Magazyn ${W.version}.`);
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
window.PRACOWNIA = { W, RECORDS, NOW, state, F, codeOf, blockedOf, recordOf, sortedRecords, asked, QUESTIONS, approach, go, setLang, openRecord, usePick, render, REFS, LEARNER, MEMBER };
