"use strict";
/* Magazyn: sources, explanations ("i" for the client, "?" for the method), views and the shell. */

const REFS = {
  m5: ["Makridakis S., Spiliotis E., Assimakopoulos V. (2022). M5 accuracy competition: Results, findings, and conclusions. International Journal of Forecasting, 38(4), 1346–1364.", "https://doi.org/10.1016/j.ijforecast.2021.11.013"],
  gbm: ["Friedman J.H. (2001). Greedy function approximation: A gradient boosting machine. The Annals of Statistics, 29(5), 1189–1232.", "https://doi.org/10.1214/aos/1013203451"],
  sklearn: ["Pedregosa F., Varoquaux G., Gramfort A., Michel V., Thirion B., Grisel O., Blondel M., Prettenhofer P., Weiss R., Dubourg V., Vanderplas J., Passos A., Cournapeau D., Brucher M., Perrot M., Duchesnay É. (2011). Scikit-learn: Machine learning in Python. Journal of Machine Learning Research, 12, 2825–2830.", "https://jmlr.org/papers/v12/pedregosa11a.html"],
  lgbm: ["Ke G., Meng Q., Finley T., Wang T., Chen W., Ma W., Ye Q., Liu T.-Y. (2017). LightGBM: A highly efficient gradient boosting decision tree. Advances in Neural Information Processing Systems 30, 3146–3154.", null],
  trees: ["Januschowski T., Wang Y., Torkkola K., Erkkilä T., Hasson H., Gasthaus J. (2022). Forecasting with trees. International Journal of Forecasting, 38(4), 1473–1481.", "https://doi.org/10.1016/j.ijforecast.2021.10.004"],
  global: ["Montero-Manso P., Hyndman R.J. (2021). Principles and algorithms for forecasting groups of time series: Locality and globality. International Journal of Forecasting, 37(4), 1632–1653.", "https://doi.org/10.1016/j.ijforecast.2021.03.004"],
  direct: ["Ben Taieb S., Bontempi G., Atiya A.F., Sorjamaa A. (2012). A review and comparison of strategies for multi-step ahead time series forecasting based on the NN5 forecasting competition. Expert Systems with Applications, 39(8), 7067–7083.", "https://arxiv.org/abs/1108.3259"],
  retail: ["Fildes R., Ma S., Kolassa S. (2022). Retail forecasting: Research and practice. International Journal of Forecasting, 38(4), 1283–1318.", "https://doi.org/10.1016/j.ijforecast.2019.06.004"],
  combo: ["Wang X., Hyndman R.J., Li F., Kang Y. (2023). Forecast combinations: An over 50-year review. International Journal of Forecasting, 39(4), 1518–1547.", "https://doi.org/10.1016/j.ijforecast.2022.11.005"],
  puzzle: ["Claeskens G., Magnus J.R., Vasnev A.L., Wang W. (2016). The forecast combination puzzle: A simple theoretical explanation. International Journal of Forecasting, 32(3), 754–762.", "https://doi.org/10.1016/j.ijforecast.2015.12.005"],
  topdown: ["Athanasopoulos G., Ahmed R.A., Hyndman R.J. (2009). Hierarchical forecasts for Australian domestic tourism. International Journal of Forecasting, 25(1), 146–166.", "https://econpapers.repec.org/RePEc:eee:intfor:v:25:y:2009:i:1:p:146-166"],
  ridge: ["Hoerl A.E., Kennard R.W. (1970). Ridge regression: Biased estimation for nonorthogonal problems. Technometrics, 12(1), 55–67.", null],
  fpp: ["Hyndman R.J., Athanasopoulos G. (2021). Forecasting: Principles and Practice (3rd ed.). OTexts. Section 5.3: Fitted values and residuals.", "https://otexts.com/fpp3/residuals.html"],
  dhr: ["Hyndman R.J., Athanasopoulos G. (2021). Forecasting: Principles and Practice (3rd ed.). OTexts. Section 10.5: Dynamic harmonic regression.", "https://otexts.com/fpp3/dhr.html"],
  oos: ["Campbell J.Y., Thompson S.B. (2008). Predicting excess stock returns out of sample: Can anything beat the historical average? The Review of Financial Studies, 21(4), 1509–1531.", "https://doi.org/10.1093/rfs/hhm055"],
  tashman: ["Tashman L.J. (2000). Out-of-sample tests of forecasting accuracy: An analysis and review. International Journal of Forecasting, 16(4), 437–450.", "https://doi.org/10.1016/S0169-2070(00)00065-0"],
  cv: ["Bergmeir C., Benítez J.M. (2012). On the use of cross-validation for time series predictor evaluation. Information Sciences, 191, 192–213.", "https://doi.org/10.1016/j.ins.2011.12.028"],
  measures: ["Hyndman R.J., Koehler A.B. (2006). Another look at measures of forecast accuracy. International Journal of Forecasting, 22(4), 679–688.", "https://doi.org/10.1016/j.ijforecast.2006.03.001"],
  kolassa: ["Kolassa S. (2016). Evaluating predictive count data distributions in retail sales forecasting. International Journal of Forecasting, 32(3), 788–803.", "https://doi.org/10.1016/j.ijforecast.2015.12.004"],
  trapero: ["Trapero J.R., Cardós M., Kourentzes N. (2019). Empirical safety stock estimation based on kernel and GARCH models. Omega, 84, 199–211.", "https://doi.org/10.1016/j.omega.2018.05.004"],
  sbc: ["Syntetos A.A., Boylan J.E., Croston J.D. (2005). On the categorization of demand patterns. Journal of the Operational Research Society, 56(5), 495–503.", "https://doi.org/10.1057/palgrave.jors.2601841"],
  abc: ["Teunter R.H., Babai M.Z., Syntetos A.A. (2010). ABC classification: Service levels and inventory costs. Production and Operations Management, 19(3), 343–352.", "https://doi.org/10.1111/j.1937-5956.2009.01098.x"],
  silver: ["Silver E.A., Pyke D.F., Thomas D.J. (2017). Inventory and Production Management in Supply Chains (4th ed.). CRC Press.", null],
  fao: ["Allen R.G., Pereira L.S., Raes D., Smith M. (1998). Crop evapotranspiration: Guidelines for computing crop water requirements. FAO Irrigation and Drainage Paper 56. FAO, Rome.", "https://www.fao.org/3/X0490E/X0490E00.htm"],
  unrate: ["U.S. Bureau of Labor Statistics. Unemployment Rate [UNRATENSA]. FRED, Federal Reserve Bank of St. Louis.", "https://fred.stlouisfed.org/series/UNRATENSA"],
  cpi: ["U.S. Bureau of Labor Statistics. Consumer Price Index for All Urban Consumers: All Items in U.S. City Average [CPIAUCNS]. FRED, Federal Reserve Bank of St. Louis.", "https://fred.stlouisfed.org/series/CPIAUCNS"],
  gas: ["U.S. Energy Information Administration. US Regular All Formulations Gas Price [GASREGM]. FRED, Federal Reserve Bank of St. Louis.", "https://fred.stlouisfed.org/series/GASREGM"],
  walmart: ["Wal-Mart Stores, Inc. (2017). Annual Report to Shareholders for the fiscal year ended January 31, 2017 (Exhibit 13 to Form 10-K): gross profit rate 24.9%. U.S. Securities and Exchange Commission.", "https://www.sec.gov/Archives/edgar/data/0000104169/000010416917000021/wmtars-1312017.htm"],
};
const refItem = k => h("li", {}, REFS[k][0], REFS[k][1] ? [" ", h("a", { href: REFS[k][1], target: "_blank", rel: "noopener", text: L("otwórz", "open") })] : null);
const refs = (...keys) => [head3(L("Źródła", "Sources")), h("ol", { class: "refs" }, ...keys.filter(Boolean).map(refItem))];  // a source that does not apply is passed as null

const CFG = R.meta.config, YEAR = R.model.products.year, MONTHLY = R.model.products.month, STORE = R.scopes.store, CHECK = R.money_check.summary;
const STATE_NAME = { CA: ["Kalifornia", "California"], TX: ["Teksas", "Texas"], WI: ["Wisconsin", "Wisconsin"] };
const stateName = () => (STATE_NAME[R.meta.state] ? pick(STATE_NAME[R.meta.state]) : R.meta.state);
const storeLine = () => L(`Sklep Walmart ${R.meta.store} · ${stateName()}, USA`, `Walmart store ${R.meta.store} · ${stateName()}, USA`);
const marginNote = () => L(`Kwoty przy marży brutto ${F.pct(state.margin)}; zmienisz ją w widoku Plan.`, `Amounts at a gross margin of ${F.pct(state.margin)}; change it in the Plan view.`);
const changedWeeks = key => Array.from({ length: H }, (_, w) => ({ w, change: R.scopes[key].change[w] - 1 }))
  .filter(r => Math.abs(r.change) >= 0.01).sort((a, b) => Math.abs(b.change) - Math.abs(a.change));

const usdHead = (pl, en) => h("th", { class: "two", text: L(`${pl} (USD)`, `${en} (USD)`) });
const money = v => (v == null ? DASH : F.signed(v, F.int));

/* ================================================================ lists of products ("i") */
const SORTS = {
  stock: [() => L("najwięcej mniej zapasu", "largest cut in unsold stock"), (a, b) => a.stock - b.stock],
  margin: [() => L("najwięcej marży", "most margin"), (a, b) => b.margin - a.margin],
  value: [() => L("największa wartość zmiany", "largest value of the change"), (a, b) => b.value - a.value],
  plan: [() => L("największy plan", "largest plan"), (a, b) => b.plan - a.plan],
  id: [() => L("nazwa produktu", "product name"), (a, b) => (a.id < b.id ? -1 : 1)],
};
function listPanel(ids, sortKey, csvStem) {
  const box = h("div"), local = { q: "", sort: sortKey, shown: 50 };
  const rows = ids.map(productRow);
  const ref = Math.max(1, ...rows.map(r => Math.abs(r.change || 0)));
  const paint = () => {
    const q = local.q.trim().toLowerCase();
    const list = rows.filter(r => !q || r.id.toLowerCase().includes(q)).sort(SORTS[local.sort][1]);
    const body = list.slice(0, local.shown).map(r => h("tr", { class: "click", tabindex: "0", "data-id": r.id, onclick: () => openProduct(r.i, true), onkeydown: e => { if (e.key === "Enter") openProduct(r.i, true); } },
      h("td", { class: "l id" }, r.id, h("span", { class: "dept", text: deptName(DEPTS[r.dept]) })),
      h("td", { class: "hide-s", text: r.status === 2 ? DASH : F.int(r.ly) }), h("td", { class: "future", text: r.status === 2 ? DASH : F.int(r.plan) }),
      h("td", {}, r.change == null ? DASH : h("span", { class: "delta" }, F.signed(r.change, F.int), deltaBar(r.change, ref))),
      h("td", { text: money(r.stock) }), h("td", { text: money(r.margin) })));
    fill(table, 
      h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Produkt", "Product") }), h("th", { class: "hide-s", text: L("Rok temu", "Last year") }), h("th", { class: "future", text: L("Plan", "Plan") }),
        h("th", { text: L("Zmiana (szt.)", "Change (units)") }), usdHead("Niesprzedany zapas", "Unsold stock"), usdHead("Marża", "Margin"))),
      h("tbody", {}, ...body));
    fill(more, h("span", { class: "hint", text: L(`Pokazano ${F.int(Math.min(local.shown, list.length))} z ${F.int(list.length)}`, `Showing ${F.int(Math.min(local.shown, list.length))} of ${F.int(list.length)}`) }),
      list.length > local.shown ? btn(L("Pokaż więcej", "Show more"), () => { local.shown += 100; paint(); }) : null);
  };
  const table = h("table", { class: "plain" }), more = h("div", { class: "tools-row" });
  const search = h("input", { type: "search", placeholder: L("Szukaj produktu", "Search a product"), "aria-label": L("Szukaj produktu", "Search a product"), oninput: e => { local.q = e.target.value; local.shown = 50; paint(); } });
  const sort = h("select", { "aria-label": L("Kolejność", "Order"), onchange: e => { local.sort = e.target.value; paint(); } },
    ...Object.entries(SORTS).map(([k, v]) => h("option", { value: k, selected: k === local.sort, text: v[0]() })));
  box.append(h("div", { class: "tools-row" }, search, sort, btn("CSV", () => download(fileName(csvStem), planHead(), planRows(ids)), "", "download")),
    h("div", { class: "scroll-x", style: "margin-top:12px" }, table), more);
  more.style.marginTop = "12px";
  paint();
  return box;
}
function openList(kind, keep = () => true, where = null) {
  const sum = summarize(keep), tail = where ? ` · ${where}` : "";
  const cfg = {
    less: {
      title: L("Zamów mniej", "Order less"), ids: sum.less.ids, sort: "stock", stem: "zamow-mniej",
      text: L(`Model przewiduje, że te produkty sprzedadzą się słabiej niż rok temu. Zamawiając tyle samo, co rok temu, zostaniesz z towarem, który się nie sprzeda. Plan to łącznie <b>${F.units(-sum.less.units)}</b> mniej i o <b>${F.usd(sum.less.saving)}</b> mniej w niesprzedanym zapasie. Ryzyko: gdy popyt okaże się wyższy, przepadnie część sprzedaży, oczekiwana strata marży to <b>${F.usd(-sum.less.profit)}</b>.`,
        `The model expects these products to sell less than last year. Ordering last year's quantity again would leave you with stock that does not sell. The plan is <b>${F.units(-sum.less.units)}</b> fewer in total and <b>${F.usd(sum.less.saving)}</b> less in unsold stock. The risk: if demand turns out higher, some sales are lost; the expected loss of margin is <b>${F.usd(-sum.less.profit)}</b>.`),
    },
    more: {
      title: L("Zamów więcej", "Order more"), ids: sum.more.ids, sort: "margin", stem: "zamow-wiecej",
      text: L(`Model przewiduje, że te produkty sprzedadzą się lepiej niż rok temu. Zamawiając tyle samo, co rok temu, zabraknie towaru. Plan to łącznie <b>${F.units(sum.more.units)}</b> więcej i <b>${F.usd(sum.more.profit)}</b> dodatkowej marży. Koszt: większe zamówienia to o <b>${F.usd(-sum.more.saving)}</b> więcej w niesprzedanym zapasie.`,
        `The model expects these products to sell more than last year. Ordering last year's quantity again would leave the shelf empty. The plan is <b>${F.units(sum.more.units)}</b> more in total and <b>${F.usd(sum.more.profit)}</b> of additional margin. The cost: larger orders mean <b>${F.usd(-sum.more.saving)}</b> more in unsold stock.`),
    },
    same: {
      title: L("Bez zmian", "No change"), ids: sum.same.ids, sort: "plan", stem: "bez-zmian",
      text: L(`Prognoza różni się od zeszłorocznej sprzedaży o najwyżej ${F.pct(CFG.tolerance)} albo o jedną sztukę. Taka różnica mieści się w błędzie prognozy, więc plan zostawia ilość z zeszłego roku.`,
        `The forecast differs from last year's sales by at most ${F.pct(CFG.tolerance)} or by one unit. A difference this small is within the forecast error, so the plan keeps last year's quantity.`),
    },
    fresh: {
      title: L("Nowe w planie", "New in the plan"), ids: sum.fresh, sort: "plan", stem: "nowe",
      text: L("Produkty sprzedawane krócej niż rok. Plan pochodzi z prognozy; nie ma pełnego roku, z którym można go porównać, więc nie liczymy dla nich zmiany ani pieniędzy.",
        "Products on sale for less than a year. The plan comes from the forecast; there is no full year to compare it with, so no change and no money are computed for them."),
    },
    out: {
      title: L("Poza planem", "Not planned"), ids: sum.out, sort: "id", stem: "poza-planem",
      text: L(`Produkty bez sprzedaży w ostatnich ${H} tygodniach albo w ofercie krócej niż ${R.model.min_history} tygodni. Dla nich prognoza byłaby zgadywaniem, więc plan ich nie obejmuje.`,
        `Products without a sale in the last ${H} weeks, or on offer for fewer than ${R.model.min_history} weeks. A forecast for them would be a guess, so the plan leaves them out.`),
    },
    all: {
      title: L("Wszystkie produkty w planie", "All products in the plan"), ids: sum.all, sort: "value", stem: "plan",
      text: L(`Plan obejmuje ${nProducts(sum.all.length)}: łącznie ${F.units(sum.planUnits)} na rok, o wartości ${F.usd(sum.planValue)} w cenach półkowych.`,
        `The plan covers ${nProducts(sum.all.length)}: ${F.units(sum.planUnits)} for the year in total, worth ${F.usd(sum.planValue)} at shelf prices.`),
    },
  }[kind];
  openDrawer({ kind: "i", title: `${cfg.title}: ${nProducts(cfg.ids.length)}`, sub: `${PERIOD.plan()}${tail}`, body: () => [para(cfg.text), listPanel(cfg.ids, cfg.sort, cfg.stem)] });
}

/* ================================================================ one product */
function productAdvice(r) {
  if (r.status === 2) return L(`Poza planem: bez sprzedaży w ostatnich ${H} tygodniach albo w ofercie krócej niż ${R.model.min_history} tygodni.`, `Not planned: no sale in the last ${H} weeks, or on offer for fewer than ${R.model.min_history} weeks.`);
  if (r.status === 1) return L(`Nowy produkt: zamów <b>${F.units(r.plan)}</b> na rok według prognozy. Nie ma pełnego roku do porównania.`, `A new product: order <b>${F.units(r.plan)}</b> for the year, following the forecast. There is no full year to compare with.`);
  if (r.dir < 0) return L(`Zamów <b>${F.units(r.plan)}</b> na rok: o ${F.int(-r.change)} mniej niż rok temu (${F.pct(r.pct, 0)}). W niesprzedanym zapasie zostanie o ${F.usd(-r.stock)} mniej; ryzyko utraconej marży to ${F.usd(-r.margin)}.`,
    `Order <b>${F.units(r.plan)}</b> for the year: ${F.int(-r.change)} fewer than last year (${F.pct(r.pct, 0)}). Unsold stock falls by ${F.usd(-r.stock)}; the risk in lost margin is ${F.usd(-r.margin)}.`);
  if (r.dir > 0) return L(`Zamów <b>${F.units(r.plan)}</b> na rok: o ${F.int(r.change)} więcej niż rok temu (${F.signed(r.pct, v => F.pct(v, 0))}). Dodatkowa marża: ${F.usd(r.margin)}; w niesprzedanym zapasie przybędzie ${F.usd(r.stock)}.`,
    `Order <b>${F.units(r.plan)}</b> for the year: ${F.int(r.change)} more than last year (${F.signed(r.pct, v => F.pct(v, 0))}). Additional margin: ${F.usd(r.margin)}; unsold stock grows by ${F.usd(r.stock)}.`);
  return L(`Zamów tyle, co rok temu, czyli <b>${F.units(r.plan)}</b> Prognoza (${F.dec(r.fc, 1)}) różni się o najwyżej ${F.pct(CFG.tolerance)} albo jedną sztukę.`,
    `Order the same as last year: <b>${F.units(r.plan)}</b>. The forecast (${F.dec(r.fc, 1)}) differs by at most ${F.pct(CFG.tolerance)} or one unit.`);
}
function openProduct(i, push = false) {
  const r = productRow(i), planned = r.status !== 2;
  openDrawer({
    kind: "i", title: r.id, sub: `${deptName(DEPTS[r.dept])} · ${L("segment", "segment")} ${segmentName(r.abc, r.pattern)}`,
    body: () => {
      const plot = h("div", { class: "plot" }), gaps = productGaps(i);
      requestAnimationFrame(() => productChart(plot, i));
      return [
        h("div", { class: "advice", html: productAdvice(r) }),
        facts([
          planned && [L("Rok temu", "Last year"), F.units(r.ly)],
          planned && [L("Prognoza", "Forecast"), F.dec(r.fc, 1)],
          planned && [L("Plan", "Plan"), F.units(r.plan)],
          planned && [L("Widełki 80%", "80% range"), `${F.int(r.low)}${DASH}${F.int(r.high)}`, L("tyle sprzedawało się w 8 z 10 testów", "sales fell here in 8 of 10 tests")],
          [L("Cena", "Price"), F.dec(r.price, 2) + NB + "USD"],
          planned && [L("Wartość planu", "Value of the plan"), F.usd(r.plan * r.price), L("w cenach półkowych", "at shelf prices")],
        ]),
        head3(L("Przeszłość i plan (sumy 4 tygodni)", "The past and the plan (four-week totals)")), plot,
        h("div", { class: "legend" }, h("span", {}, h("i", { class: "band", style: "background:var(--past);opacity:.78" }), L("sprzedaż z danych", "sales from the data")), h("span", {}, h("i", { class: "band", style: "background:var(--plan);opacity:1" }), L("plan", "plan")),
          gaps && gaps.empty ? h("span", {}, h("i", { class: "none" }), L("4 tygodnie bez sprzedaży", "4 weeks without a sale")) : null),
        gaps ? h("p", { class: "hint", id: "gaps", text: (gaps.week === 0
          ? L(`W sprzedaży od początku danych (${PERIOD.dataStart()}).`, `On sale since the start of the data (${PERIOD.dataStart()}).`)
          : L(`Pierwsza sprzedaż w tygodniu ${weekRange(gaps.week)}.`, `First sale in the week of ${weekRange(gaps.week)}.`)) + " " + (gaps.empty
          ? L(`Od tego czasu ${gaps.empty} z ${gaps.periods} okresów czterotygodniowych ${plForm(gaps.empty, "minął", "minęły", "minęło")} bez sprzedaży: produktu nie było na półce albo nikt go nie kupił. Dane nie mówią, który to przypadek, więc model widzi te tygodnie jako zero.`,
            `Since then ${gaps.empty} of ${gaps.periods} four-week periods passed without a sale: the product was not on the shelf, or nobody bought it. The data do not say which, so the model sees these weeks as zero.`)
          : L(`Od tego czasu bez przerw: sprzedaż w każdym z ${gaps.periods} okresów czterotygodniowych.`, `No break since then: sales in each of the ${gaps.periods} four-week periods.`)) }) : null,
        r.pattern < NAMES.patternSay.length ? [head3(L("Jak zamawiać", "How to order")),
          para(L(`Wzorzec popytu <b>${patternName(r.pattern)}</b>: ${pick(NAMES.patternSay[r.pattern])}. ${pick(NAMES.patternDo[r.pattern])}`,
            `Demand pattern <b>${patternName(r.pattern)}</b>: ${pick(NAMES.patternSay[r.pattern])}. ${pick(NAMES.patternDo[r.pattern])}`)),
          para(pick(NAMES.abcDo[r.abc]))] : null,
        planned ? h("div", { class: "tools-row" }, btn(L("Plan tygodniowy (CSV)", "Weekly plan (CSV)"), () => download(fileName(r.id + "-tygodnie"), weekHead(), weekRows([i])), "", "download")) : null,
      ];
    },
  }, push);
}

/* ================================================================ the model in words, equations and measures */
const MODEL = R.model, SPEC = MODEL.spec, TRAIN = MODEL.training, SHAPE = MODEL.shape, GUARD = MODEL.guard;
/* The model's variables come in groups, and a calibration may leave a group out: every sentence about them is built from the groups in the results. */
const N_GROUPS = Object.keys(MODEL.feature_groups).length, hasGroup = g => g in MODEL.feature_groups, CLIMATE = hasGroup("climate");
/* The macro-economic variables exist only in a calibration that chose them; what is said about them is read from the results. */
const ECONOMY = hasGroup("macro") ? MODEL.macro : null;
// a source that belongs to a group of variables is listed only when the model has the group
const SOURCE_APPLIES = { fao: CLIMATE, unrate: !!ECONOMY, cpi: !!ECONOMY, gas: !!ECONOMY };
function economyText() {
  const lag = ECONOMY.lag_months, [year, month] = ECONOMY.plan.latest_month.split("-").map(Number);
  const last = L(`${two(month)}.${year}`, `${NAMES.months.long[month - 1]} ${year}`);
  return L(`Zmienne gospodarcze opisują dzień sporządzenia planu: zmianę stopy bezrobocia rok do roku, inflację CPI rok do roku oraz zmianę ceny benzyny rok do roku i kwartał do kwartału. Pochodzą z serii U.S. Bureau of Labor Statistics i U.S. Energy Information Administration (baza FRED, stan z ${dNum(iso(ECONOMY.retrieved))}), bez wyrównania sezonowego. Do prognozy wchodzi tylko wartość opublikowana przed dniem planu: dana za miesiąc jest używana od pierwszego dnia miesiąca przypadającego ${lag} ${plForm(lag, "miesiąc", "miesiące", "miesięcy")} później. Dla tego planu ostatni taki miesiąc to ${last}. Wzrost błędu tej grupy jest w tabeli mierzony inaczej niż pozostałych: w jednym planie jej wartości są takie same we wszystkich wierszach, więc zamiast mieszania każdy wiersz dostaje wartości z losowo wybranego wcześniejszego dnia planu.`,
    `The economy variables describe the day the plan is drawn: the year-on-year change of the unemployment rate, CPI inflation year on year, and the change of the gasoline price year on year and quarter on quarter. They come from series of the U.S. Bureau of Labor Statistics and the U.S. Energy Information Administration (FRED database, as of ${dNum(iso(ECONOMY.retrieved))}), not seasonally adjusted. Only a value published before the plan day enters a forecast: a month's figure is used from the first day of the month that falls ${lag} ${lag === 1 ? "month" : "months"} later. For this plan the latest such month is ${last}. The rise of the error of this group is measured differently from the others in the table: within one plan its values are the same in every row, so instead of shuffling each row is given the values of an earlier plan day, picked at random.`);
}
const nVariables = () => `${F.int(MODEL.features)} ${L(plForm(MODEL.features, "zmienna", "zmienne", "zmiennych"), MODEL.features === 1 ? "variable" : "variables")}`;
const inGroups = () => L(`w ${N_GROUPS} ${N_GROUPS === 1 ? "grupie" : "grupach"}`, `in ${N_GROUPS} ${N_GROUPS === 1 ? "group" : "groups"}`);
function variablesText() {
  const list = pairs => pairs.filter(([g]) => hasGroup(g)).map(([, text]) => text).join(", ");
  const product = list([["level", L("poziom, trend", "level, trend")], ["assortment", L("cena", "price")], ["season", L("te same tygodnie rok i dwa lata wcześniej", "the same weeks one and two years earlier")]]);
  const week = list([["season", L("sezon", "season")], ["events", L("święta", "holidays")], ["calendar", L("dni SNAP", "SNAP days")], ["climate", L("długość dnia", "day length")]]);
  const parts = [product && L(`o produkcie (${product})`, `about the product (${product})`), week && L(`o tygodniu, którego dotyczy prognoza (${week})`, `about the week being forecast (${week})`),
    ECONOMY && L("o gospodarce w dniu planu (bezrobocie, inflacja, cena paliwa)", "about the economy on the day of the plan (unemployment, inflation, fuel price)")].filter(Boolean);
  const about = parts.length > 2 ? `${parts.slice(0, -1).join(", ")}${L(" i ", " and ")}${parts[parts.length - 1]}` : parts.join(L(" i ", " and "));
  return L(`${nVariables()}: co po tygodniu ${v("o")} wiadomo ${about}`, `${nVariables()}: what is known after week ${v("o")} ${about}`);
}
const nForecasts = n => `${F.int(n)}${NB}${L(plForm(n, "prognozę", "prognozy", "prognoz"), n === 1 ? "forecast" : "forecasts")}`;
const N_EVENTS = SHAPE.calendar_columns - 2 - SHAPE.leads.length * MAJOR.length, N_AROUND = SHAPE.leads.length * MAJOR.length;
const shareOf = (part, whole) => F.pct(part / whole, part / whole < 0.1 ? 1 : 0);
const v = name => `<i>${name}</i>`;  // a symbol of an equation named inside a sentence

/* The weekly lines of the plan compared on the tests. A sentence that states an outcome is built from the numbers. */
const LINES = SHAPE.comparison;
const r2Moved = (a, b) => (a == null || b == null ? L("nie da się policzyć", "cannot be computed")
  : b > a ? L(`wzrosło z ${F.pct(a, 1)} do ${F.pct(b, 1)}`, `rose from ${F.pct(a, 1)} to ${F.pct(b, 1)}`)
  : b < a ? L(`spadło z ${F.pct(a, 1)} do ${F.pct(b, 1)}`, `fell from ${F.pct(a, 1)} to ${F.pct(b, 1)}`)
  : L(`nie zmieniło się (${F.pct(a, 1)})`, `did not change (${F.pct(a, 1)})`));
const lineErrorsText = () => {
  const one = ["copy", "season", "model"].map(k => LINES[k].mape).filter(x => x != null), plan = LINES.plan.mape;
  if (plan == null || !one.length) return null;
  const lo = F.pct(Math.min(...one), 1), hi = F.pct(Math.max(...one), 1), span = lo === hi ? lo : `${lo}–${hi}`;
  return para(plan < Math.min(...one)
    ? L(`W testach średnia trafiała w tygodnie sklepu lepiej niż każde z trzech spojrzeń osobno: typowa pomyłka tygodnia ${F.pct(plan, 1)} wobec ${span}.`,
      `In the tests the average hit the store's weeks better than each of the three views alone: a typical weekly error of ${F.pct(plan, 1)} against ${span}.`)
    : L(`W testach typowa pomyłka tygodnia tej średniej wyniosła ${F.pct(plan, 1)}; trzy spojrzenia osobno: ${span}.`,
      `In the tests the typical weekly error of this average was ${F.pct(plan, 1)}; the three views alone: ${span}.`));
};
/* What the plan does to the squared error of ordering as last year; the wording follows the sign. */
const againstText = x => (x == null ? ""
  : x >= 0 ? L(`Plan usuwa ${F.pct(x, 1)} błędu kwadratowego zamawiania jak rok temu.`, `The plan removes ${F.pct(x, 1)} of the squared error of ordering as last year.`)
  : L(`Błąd kwadratowy planu jest o ${F.pct(-x, 1)} większy niż zamawiania jak rok temu.`, `The squared error of the plan is ${F.pct(-x, 1)} larger than that of ordering as last year.`));
/* Weekly R2 inside single departments: reported as a range, with the reason it says little there. */
const deptR2Text = () => {
  const r = DEPTS.map(k => R.scopes[k].accuracy.test.r2).filter(x => x != null);
  if (!r.length) return "";
  return L(`W pojedynczych działach to R² wynosi od ${F.pct(Math.min(...r), 0)} do ${F.pct(Math.max(...r), 0)}: tygodnie jednego roku różnią się tam tak mało, że o wyniku decyduje błąd rocznego poziomu działu, a nie kolejność tygodni. Dlatego działy ocenia błąd tygodnia i błąd roku z tabeli.`,
    `In single departments this R² runs from ${F.pct(Math.min(...r), 0)} to ${F.pct(Math.max(...r), 0)}: the weeks of one year differ so little there that the result is decided by the error of the department's yearly level, not by the order of the weeks. So departments are judged by the weekly and the yearly error of the table.`);
};
/* The tested years overlap: how many different weeks the tests cover. */
const overlapText = () => {
  const folds = MODEL.folds, n = folds.length, first = folds[0], last = folds[n - 1], weeks = last.origin + H - first.origin;
  return weeks < n * H
    ? L(`<b>Testy nachodzą na siebie.</b> ${n} testowanych lat obejmuje ${nWeeks(weeks)} od ${dNum(iso(first.plan_start))} do ${dNum(iso(last.test_end))}, a nie ${F.int(n * H)}: kolejne plany dzieli ${CFG.fold_step} tygodni. Wyniki testów nie są więc od siebie niezależne; zakres między testami pokazuje rozrzut, a nie przedział ufności.`,
      `<b>The tests overlap.</b> The ${n} tested years cover ${nWeeks(weeks)} from ${dNum(iso(first.plan_start))} to ${dNum(iso(last.test_end))}, not ${F.int(n * H)}: successive plans are ${CFG.fold_step} weeks apart. So the test results are not independent of one another; the range between the tests shows spread, not a confidence interval.`)
    : L(`${n} testowanych lat obejmuje ${nWeeks(weeks)} od ${dNum(iso(first.plan_start))} do ${dNum(iso(last.test_end))} i nie nachodzi na siebie.`, `The ${n} tested years cover ${nWeeks(weeks)} from ${dNum(iso(first.plan_start))} to ${dNum(iso(last.test_end))} and do not overlap.`);
};
/* How the make-up of the plan line was settled: on the older tests; the later ones show what the choice is worth. */
const choiceText = () => {
  const ch = LINES.choice, folds = MODEL.folds, n = folds.length;
  if (!ch || !ch.folds || ch.folds >= n) return null;
  const start = k => dNum(iso(folds[k].plan_start)), later = n - ch.folds;
  const apart = folds[n - 1].origin >= folds[ch.folds - 1].origin + H;  // the last test shares no week with the tests of the choice
  const chosen = ch.folds === 1
    ? L(`najstarszym teście (plan od ${start(0)})`, `the oldest test (plan from ${start(0)})`)
    : L(`${ch.folds} najstarszych testach (plany od ${start(0)} do ${start(ch.folds - 1)})`, `the ${ch.folds} oldest tests (plans from ${start(0)} to ${start(ch.folds - 1)})`);
  const rest = later === 1
    ? L("W późniejszym teście, który nie brał udziału w wyborze", "In the later test, which took no part in the choice")
    : L(`W ${later} późniejszych testach, które nie brały udziału w wyborze`, `In the ${later} later tests, which took no part in the choice`);
  const tail = later === 1 ? "" : apart
    ? L(` Testowane lata nachodzą na siebie, więc część późniejszych testów dzieli tygodnie z testami wyboru. Ostatni test (plan od ${start(n - 1)}) nie ma z nimi żadnego wspólnego tygodnia: tam R² ${r2Moved(ch.before.last, ch.after.last)}.`,
      ` Tested years overlap, so some of the later tests share weeks with the tests of the choice. The last test (plan from ${start(n - 1)}) shares no week with them: there R² ${r2Moved(ch.before.last, ch.after.last)}.`)
    : L(` W ostatnim teście (plan od ${start(n - 1)}) R² ${r2Moved(ch.before.last, ch.after.last)}.`, ` In the last test (plan from ${start(n - 1)}) R² ${r2Moved(ch.before.last, ch.after.last)}.`);
  return para(L(`<b>Jak wybrano skład linii.</b> To, że linię planu tworzą trzy prognozy, a nie dwie (model i kopia), rozstrzygnięto na ${chosen}: R² tygodni sklepu ${r2Moved(ch.before.chosen, ch.after.chosen)}. ${rest}, R² ${r2Moved(ch.before.confirmed, ch.after.confirmed)}.${tail}`,
    `<b>How the make-up of the line was chosen.</b> That the plan line is made of three forecasts and not two (the model and the copy) was settled on ${chosen}: the R² of the store's weeks ${r2Moved(ch.before.chosen, ch.after.chosen)}. ${rest}, R² ${r2Moved(ch.before.confirmed, ch.after.confirmed)}.${tail}`));
};
/* How far season and calendar can explain the store's weeks at all, and what is left. */
const limitText = () => {
  const hd = LINES.hindsight, res = SHAPE.residual;
  if (!hd || hd.r2 == null) return null;
  const a1 = res && res.autocorrelation["1"], a52 = res && res.autocorrelation[String(H)];
  const left = res && a1 != null && a52 != null
    ? L(` Po odjęciu sezonu i kalendarza (dopasowanie do ${F.int(res.weeks)} tygodni: R² ${F.pct(res.r2, 1)}) odchylenie tygodnia jest skorelowane z poprzednim tygodniem na poziomie ${F.dec(a1, 2)}, a z tym samym tygodniem rok wcześniej na poziomie ${F.dec(a52, 2)}.${Math.abs(a52) < 0.1 ? " Odchyleń, które nie wracają po roku, nie da się przewidzieć rok naprzód." : ""}`,
      ` With season and calendar taken out (the fit to ${F.int(res.weeks)} weeks: R² ${F.pct(res.r2, 1)}), the deviation of a week correlates with the previous week at ${F.dec(a1, 2)} and with the same week a year earlier at ${F.dec(a52, 2)}.${Math.abs(a52) < 0.1 ? " Deviations that do not come back after a year cannot be predicted a year ahead." : ""}`)
    : "";
  return para(L(`<b>Granica.</b> Linia sezonu ze współczynnikami oszacowanymi na całym okresie, razem z testowanym rokiem, daje R² ${F.pct(hd.r2, 1)} przy błędzie ${F.pct(hd.mape, 2)}. To nie jest prognoza: pokazuje, ile sezon i kalendarz wyjaśniłyby w tygodniach sklepu przy pełnej wiedzy.${left}`,
    `<b>The limit.</b> The season line with coefficients estimated on the whole period, the tested year included, gives an R² of ${F.pct(hd.r2, 1)} at an error of ${F.pct(hd.mape, 2)}. It is not a forecast: it shows how much season and calendar would explain in the store's weeks with full knowledge.${left}`));
};

/* What the plan's model is, read from the results: nothing here is typed in by hand. */
const modelFacts = () => facts([
  [L("Algorytm", "Algorithm"), L("Drzewa wzmacniane gradientowo", "Gradient-boosted trees"), L("drzewa decyzyjne budowane po kolei, każde poprawia błąd poprzednich", "decision trees built one after another, each correcting the error of those before it")],
  [L("Implementacja", "Implementation"), `${SPEC.library} ${SPEC.version}`, SPEC.estimator],
  [L("Funkcja straty", "Loss function"), L("Poissona", "Poisson"), L("z łączem logarytmicznym: prognoza jest zawsze dodatnia", "with a log link: a forecast is always positive")],
  [L("Drzewa", "Trees"), F.int(SPEC.trees), L(`do ${SPEC.max_leaf_nodes} liści, co najmniej ${SPEC.min_samples_leaf} przykładów w liściu`, `up to ${SPEC.max_leaf_nodes} leaves, at least ${SPEC.min_samples_leaf} examples per leaf`)],
  [L("Tempo uczenia", "Learning rate"), F.dec(SPEC.learning_rate, 2), L(`regularyzacja L2: ${F.dec(SPEC.l2_regularization, 0)}`, `L2 regularisation: ${F.dec(SPEC.l2_regularization, 0)}`)],
  [L("Zmienne", "Variables"), F.int(MODEL.features), L(`${inGroups()}; każda dzielona na najwyżej ${SPEC.max_bins} przedziałów`, `${inGroups()}; each cut into at most ${SPEC.max_bins} bins`)],
  [L("Zakres", "Scope"), L("Jeden model", "One model"), L(`dla ${nProducts(N)} i każdego z ${H} tygodni naprzód`, `for ${nProducts(N)} and each of the ${H} weeks ahead`)],
  [L("Uczenie", "Training"), nWeeks(TRAIN.weeks), L(`cała przeszłość, ${F.int(TRAIN.rows)} przykładów`, `the whole past, ${F.int(TRAIN.rows)} examples`)],
], "spec");

/* What the final model learned from. */
const trainingText = () => [
  para(L(`<b>Model, z którego pochodzi plan, uczył się na całej przeszłości:</b> na wszystkich ${F.int(TRAIN.weeks)}${NB}tygodniach sprzedaży, od ${PERIOD.dataStart()} do ${PERIOD.dataEnd()}. Żaden tydzień nie został odłożony na bok. Inaczej jest tylko w testach: tam osobny model celowo nie zna roku, który przewiduje.`,
    `<b>The model the plan comes from learned from the whole past:</b> all ${nWeeks(TRAIN.weeks)} of sales, from ${PERIOD.dataStart()} to ${PERIOD.dataEnd()}. No week was set aside. Only the tests differ: there a separate model is deliberately kept from the year it predicts.`)),
  para(L(`Przykład uczący to produkt, tydzień startu i liczba tygodni naprzód (od 1 do ${H}). Pierwsze ${TRAIN.first_origin} tygodni to historia, od której model zaczyna. Od ${TRAIN.first_origin + 1}. tygodnia każdy tydzień sprzedaży każdego produktu jest przykładem „tydzień naprzód”: ${F.int(TRAIN.rows_near)} przykładów, wszystkie możliwe.`,
    `A training example is a product, a start week and a number of weeks ahead (1 to ${H}). The first ${TRAIN.first_origin} weeks are the history the model starts from. From week ${TRAIN.first_origin + 1} on, every week of sales of every product is a “one week ahead” example: ${F.int(TRAIN.rows_near)} examples, all there are.`)),
  para(L(`Dla dalszych tygodni (od 2 do ${H} naprzód) ten sam tydzień sprzedaży byłby celem nawet ${H - 1} razy, za każdym razem z prawie tą samą historią. Dlatego bierzemy co ${TRAIN.origin_step}. tydzień startu i z niego losowo ${F.pct(TRAIN.long_share)} przykładów: ${F.int(TRAIN.rows_far)} z ${F.int(TRAIN.rows_far_possible)} możliwych. Razem model końcowy uczył się na ${F.int(TRAIN.rows)} przykładach.`,
    `For the weeks further ahead (2 to ${H}) the same week of sales would be a target up to ${H - 1} times, each time with almost the same history. So one start week in ${TRAIN.origin_step} is taken, and a random ${F.pct(TRAIN.long_share)} of its examples: ${F.int(TRAIN.rows_far)} of ${F.int(TRAIN.rows_far_possible)} possible. In all, the final model learned from ${F.int(TRAIN.rows)} examples.`)),
];

/* The eight steps from the data to the money, each with its equation and the meaning of its symbols. */
const EQS = {
  level: {
    title: () => L("Poziom produktu", "The level of a product"),
    say: () => L("Średnia tygodniowa sprzedaż produktu z ostatnich 52 tygodni przed dniem prognozy. Sprzedaż dzielimy przez poziom, dzięki czemu jeden model obsługuje produkty sprzedające sztukę i tysiąc sztuk tygodniowo.",
      "The mean weekly sales of the product over the last 52 weeks before the forecast day. Sales are divided by the level, which lets one model serve products that sell one unit a week and a thousand."),
    rows: () => ["L_{i,o} = \\frac{1}{n} \\sum_{t=o-n+1}^{o} y_{i,t}"],
    where: () => [
      ["y_{i,t}", L(`sprzedaż produktu ${v("i")} w tygodniu ${v("t")}, w sztukach`, `sales of product ${v("i")} in week ${v("t")}, in units`)],
      ["o", L("ostatni znany tydzień: po nim powstaje prognoza", "the last known week: the forecast is made after it")],
      ["n", L(`${H} tygodnie albo mniej, gdy produkt sprzedaje się krócej`, `${H} weeks, or fewer when the product has been selling for less`)],
    ],
  },
  model: {
    title: () => L("Model: jedna funkcja dla wszystkich produktów", "The model: one function for all products"),
    say: () => L(`Prognoza to poziom produktu razy mnożnik. Mnożnik wyznacza ${F.int(SPEC.trees)} drzew decyzyjnych zbudowanych po kolei; każde następne poprawia błąd poprzednich (wzmacnianie gradientowe). Funkcja wykładnicza sprawia, że prognoza jest zawsze dodatnia.`,
      `A forecast is the product's level times a multiplier. The multiplier comes from ${F.int(SPEC.trees)} decision trees built one after another; each corrects the error of those before it (gradient boosting). The exponential keeps every forecast positive.`),
    rows: () => ["\\hat{y}_{i,o+h} = \\min( L_{i,o} \\cdot \\exp F(x_{i,o,h}), c \\cdot \\max_{t \\le o} y_{i,t} )", "F(x) = F_0 + \\nu \\sum_{m=1}^{M} f_m(x)"],
    where: () => [
      ["\\hat{y}_{i,o+h}", L(`prognoza sprzedaży produktu ${v("i")} w tygodniu ${v("o")} + ${v("h")}, zrobiona po tygodniu ${v("o")}; ${v("h")} od 1 do ${H}`, `forecast of the sales of product ${v("i")} in week ${v("o")} + ${v("h")}, made after week ${v("o")}; ${v("h")} from 1 to ${H}`)],
      ["x_{i,o,h}", variablesText()],
      ["f_m", L(`drzewo decyzyjne numer ${v("m")}: do ${SPEC.max_leaf_nodes} liści, co najmniej ${SPEC.min_samples_leaf} przykładów w liściu`, `decision tree number ${v("m")}: up to ${SPEC.max_leaf_nodes} leaves, at least ${SPEC.min_samples_leaf} examples per leaf`)],
      ["M, \\nu", L(`liczba drzew (${F.int(SPEC.trees)}) i tempo uczenia (${F.dec(SPEC.learning_rate, 2)})`, `the number of trees (${F.int(SPEC.trees)}) and the learning rate (${F.dec(SPEC.learning_rate, 2)})`)],
      ["F_0", L("wartość początkowa: logarytm średniego mnożnika w danych uczących, ważonego poziomem produktu", "the starting value: the logarithm of the mean multiplier in the training data, weighted by the product's level")],
      ["c", L(`górna granica: prognoza tygodnia to najwyżej ${F.dec(GUARD.factor, 0)} razy rekord tygodniowej sprzedaży produktu do tygodnia ${v("o")}. Chroni przed mnożnikiem w tysiącach u produktu, który ostatnio prawie się nie sprzedawał. W planie zmieniła ${nForecasts(GUARD.plan.weeks)}, w testach ${nForecasts(GUARD.test.weeks)} z ${F.int(GUARD.test.of_weeks)}`,
        `the upper bound: a weekly forecast is at most ${F.dec(GUARD.factor, 0)} times the product's record weekly sales up to week ${v("o")}. It guards against a multiplier in the thousands for a product that has barely sold lately. It changed ${nForecasts(GUARD.plan.weeks)} of the plan and ${nForecasts(GUARD.test.weeks)} of ${F.int(GUARD.test.of_weeks)} in the tests`)],
    ],
  },
  loss: {
    title: () => L("Uczenie: funkcja straty Poissona", "Training: the Poisson loss"),
    say: () => L("Drzewa dobiera się tak, żeby suma w pierwszym wierszu była jak najmniejsza na wszystkich przykładach uczących. To strata właściwa dla liczby sprzedanych sztuk. Podziały każdego drzewa wybiera się tak, by zmniejszały ją najbardziej; wartość w liściu podaje drugi wiersz.",
      "The trees are chosen so that the sum in the first row is as small as possible over all training examples. It is the loss that suits counts of units sold. The splits of each tree are picked to reduce it most; the second row gives the value of a leaf."),
    rows: () => ["\\sum_{(i,o,h)} ( \\hat{y}_{i,o+h} - y_{i,o+h} \\ln \\hat{y}_{i,o+h} ) \\to \\min", "f_m(x) = \\frac{\\sum_{l} ( y - \\hat{y} )}{\\sum_{l} \\hat{y} + \\lambda \\bar{L}}"],
    where: () => [
      ["(i,o,h)", L(`przykład uczący: produkt, tydzień startu, tygodnie naprzód; model końcowy uczył się na ${F.int(TRAIN.rows)} przykładach ze wszystkich ${F.int(TRAIN.weeks)} tygodni`, `a training example: product, start week, weeks ahead; the final model learned from ${F.int(TRAIN.rows)} examples from all ${F.int(TRAIN.weeks)} weeks`)],
      ["l", L(`liść drzewa, do którego trafia ${v("x")}; sumy biegną po przykładach uczących z tego liścia, a ${v("ŷ")} to ich prognoza sprzed dodania drzewa (w uczeniu bez górnej granicy ${v("c")})`, `the leaf of the tree that ${v("x")} falls into; the sums run over the training examples of that leaf, and ${v("ŷ")} is their forecast before the tree is added (in training without the upper bound ${v("c")})`)],
      ["\\lambda, \\bar{L}", L(`regularyzacja (${F.dec(SPEC.l2_regularization, 0)}) i średni poziom w danych uczących: liść z małą sprzedażą dostaje ostrożniejszą poprawkę`, `the regularisation (${F.dec(SPEC.l2_regularization, 0)}) and the mean level in the training data: a leaf with few sales gets a more cautious correction`)],
    ],
  },
  calendar: {
    title: () => L("Efekty kalendarza działu", "Calendar effects of a department"),
    say: () => L("Regresja liniowa logarytmu tygodniowej sprzedaży działu, po odjęciu jej poziomu. Współczynniki świąt i wydarzeń są ściągane ku zeru (regresja grzbietowa), bo każde święto zdarza się w danych tylko kilka razy.",
      "A linear regression of the logarithm of the department's weekly sales, after its level is taken out. The coefficients of holidays and events are shrunk towards zero (ridge regression), because every holiday occurs only a few times in the data."),
    rows: () => ["\\ln S_{d,t} - \\ln M_{d,t} = \\alpha + s(\\tau_t) + c_t \\cdot \\beta + \\epsilon_t",
      `s(\\tau) = \\sum_{k=1}^{${SHAPE.fourier}} ( a_k \\sin \\frac{2 \\pi k \\tau}{${F.dec(365.25, 2)}} + b_k \\cos \\frac{2 \\pi k \\tau}{${F.dec(365.25, 2)}} )`,
      `\\kappa_{d,t} = \\exp( c_t \\cdot \\beta - c_{t-${H}} \\cdot \\beta )`],
    where: () => [
      ["S_{d,t}", L(`sprzedaż działu ${v("d")} w tygodniu ${v("t")}`, `sales of department ${v("d")} in week ${v("t")}`)],
      ["M_{d,t}", L(`średnia sprzedaż działu z ${H} tygodni wokół tygodnia ${v("t")}: usuwa poziom i trend`, `mean sales of the department over the ${H} weeks around week ${v("t")}: it removes level and trend`)],
      ["s(\\tau_t)", L(`krzywa sezonu; ${v("τ")} to dzień roku w środku tygodnia`, `the season curve; ${v("τ")} is the day of the year in the middle of the week`)],
      ["c_t", L(`kalendarz tygodnia: liczba dni SNAP, dzień zamknięcia sklepu, ${N_EVENTS} flag świąt i wydarzeń, ${N_AROUND} flag tygodni wokół ${MAJOR.length} największych świąt`, `the calendar of the week: the number of SNAP days, the day the store is closed, ${N_EVENTS} flags of holidays and events, ${N_AROUND} flags of the weeks around the ${MAJOR.length} largest holidays`)],
      ["\\beta", L(`efekty kalendarza; współczynniki świąt i wydarzeń ściągane ku zeru z siłą λ = ${F.dec(SHAPE.ridge, 0)}`, `the calendar effects; the coefficients of holidays and events are shrunk towards zero with λ = ${F.dec(SHAPE.ridge, 0)}`)],
      ["\\kappa_{d,t}", L(`zmiana kalendarza: równo 1, gdy tydzień ${v("t")} i ten sam tydzień rok wcześniej mają te same święta, dni SNAP i dni otwarcia`, `the calendar change: exactly 1 when week ${v("t")} and the same week a year earlier have the same holidays, SNAP days and opening days`)],
    ],
  },
  line: {
    title: () => L("Linia planu działu", "The plan line of a department"),
    say: () => L("Średnia trzech prognoz tygodni roku planu, każda z tą samą roczną sumą z modelu: krzywa modelu, zeszły rok przeniesiony na nowy kalendarz i linia sezonu, czyli prognoza samej regresji sezonu i kalendarza. Kopia obejmuje produkty z pełnym rokiem historii; młodsze wchodzą do niej z krzywą modelu.",
      "The average of three forecasts of the weeks of the plan year, each with the model's yearly total: the model's curve, last year moved to the new calendar, and the season line, the forecast of the regression on season and calendar alone. The copy covers the products with a full year of history; younger ones enter it with the model's curve."),
    rows: () => ["G_{d,t} = \\sum_{i \\in d} \\hat{y}_{i,t}", `C_{d,t} = S_{d,t-${H}} \\kappa_{d,t} \\cdot \\frac{\\sum_{u} G_{d,u}}{\\sum_{u} S_{d,u-${H}} \\kappa_{d,u}}`,
      "R_{d,t} = \\exp( s(\\tau_t) + c_t \\cdot \\beta ) \\cdot \\frac{\\sum_{u} G_{d,u}}{\\sum_{u} \\exp( s(\\tau_u) + c_u \\cdot \\beta )}", "P_{d,t} = \\frac{1}{3} ( G_{d,t} + C_{d,t} + R_{d,t} )"],
    where: () => [
      ["G_{d,t}", L(`krzywa modelu: suma prognoz produktów działu w tygodniu ${v("t")} roku planu`, `the model's curve: the sum of the forecasts of the department's products in week ${v("t")} of the plan year`)],
      ["C_{d,t}", L(`kopia zeszłego roku na nowym kalendarzu; sumy biegną po ${H} tygodniach ${v("u")} roku planu`, `the copy of last year on the new calendar; the sums run over the ${H} weeks ${v("u")} of the plan year`)],
      ["R_{d,t}", L(`linia sezonu: krzywa sezonu i kalendarz tygodnia ${v("t")} z regresji działu, rozłożone tak, by rok sumował się do rocznej sumy z modelu`, `the season line: the season curve and the calendar of week ${v("t")} from the department's regression, laid out so that the year adds up to the model's yearly total`)],
      ["P_{d,t}", L(`linia planu: ${SHAPE.members.length} prognozy z równymi wagami; wagi nie są dobierane. Dział bez pełnego roku historii albo bez regresji dostaje średnią z tych prognoz, które ma`, `the plan line: ${SHAPE.members.length} forecasts with equal weights; the weights are not fitted. A department without a full year of history or without a regression gets the average of the forecasts it has`)],
    ],
  },
  products: {
    title: () => L("Prognoza tygodniowa produktu", "The weekly forecast of a product"),
    say: () => L("Każdy produkt zachowuje własną krzywą z modelu, pomnożoną tydzień po tygodniu przez iloraz linii planu i krzywej modelu swojego działu. Dzięki temu produkty działu sumują się do linii planu.",
      "Every product keeps its own curve from the model, multiplied week by week by the ratio of the plan line to the model's curve of its department. This makes the products of a department add up to the plan line."),
    rows: () => ["\\tilde{y}_{i,t} = \\hat{y}_{i,t} \\cdot \\frac{P_{d,t}}{G_{d,t}}"],
    where: () => [["\\tilde{y}_{i,t}", L(`prognoza produktu ${v("i")} z działu ${v("d")} w tygodniu ${v("t")} roku planu: ta trafia do planu tygodniowego`, `forecast of product ${v("i")} of department ${v("d")} in week ${v("t")} of the plan year: the one that goes into the weekly plan`)]],
  },
  plan: {
    title: () => L("Ilość w planie", "The plan quantity"),
    say: () => L(`Prognoza roczna to suma ${H} prognoz tygodniowych. Plan to prognoza zaokrąglona do pełnych sztuk; gdy różni się od sprzedaży z zeszłego roku o najwyżej ${F.pct(CFG.tolerance)} albo jedną sztukę, zostaje ilość z zeszłego roku.`,
      `The yearly forecast is the sum of the ${H} weekly forecasts. The plan is the forecast rounded to whole units; when it differs from last year's sales by at most ${F.pct(CFG.tolerance)} or one unit, last year's quantity stays.`),
    rows: () => [`\\hat{Y}_i = \\sum_{t=1}^{${H}} \\tilde{y}_{i,t}`,
      `Q_i = B_i \\quad \\text{${L("gdy", "if")}} \\quad | [\\hat{Y}_i] - B_i | \\le \\max(1, ${F.dec(CFG.tolerance, 2)} \\cdot B_i)`,
      `Q_i = [\\hat{Y}_i] \\quad \\text{${L("w pozostałych przypadkach", "otherwise")}}`],
    where: () => [
      ["\\hat{Y}_i", L("prognoza roczna produktu; nawias kwadratowy oznacza zaokrąglenie do pełnych sztuk", "the yearly forecast of the product; square brackets mean rounding to whole units")],
      ["B_i", L(`sprzedaż produktu w ostatnich ${H} tygodniach danych: tyle zamówiłby kupiec bez modelu`, `sales of the product in the last ${H} weeks of the data: what a buyer would order without a model`)],
      ["Q_i", L("ilość w planie", "the plan quantity")],
    ],
  },
  money: {
    title: () => L("Widełki i pieniądze", "The range and the money"),
    say: () => L("Przyszły popyt nie jest znany, więc jego rozrzut wokół prognozy bierzemy z testów. Z rozrzutu wynika, ile z zamówionego towaru się sprzeda, a ile zostanie; różnica między planem a zamówieniem jak rok temu daje pieniądze.",
      "Future demand is unknown, so its spread around the forecast is taken from the tests. The spread tells how much of an order sells and how much stays; the difference between the plan and ordering as last year gives the money."),
    rows: () => [`E_i(Q) = \\frac{1}{${R.spread.n_quantiles}} \\sum_{q=1}^{${R.spread.n_quantiles}} \\min( Q, \\hat{Y}_i \\rho_q )`,
      "g_i = E_i(Q_i) - E_i(B_i) \\quad \\quad a_i = (B_i - Q_i) + g_i",
      `\\text{${L("marża", "margin")}}_i = g_i p_i m \\quad \\quad \\text{${L("zapas", "stock")}}_i = a_i p_i (1 - m)`],
    where: () => [
      ["\\rho_q", L(`${R.spread.n_quantiles} kwantyli ilorazu sprzedaż / prognoza z testów, w grupie produktów o podobnej prognozie; widełki 80% produktu to prognoza roczna razy kwantyl 10% i 90%`, `${R.spread.n_quantiles} quantiles of the ratio sales / forecast from the tests, in the group of products with a similar forecast; a product's 80% range is its yearly forecast times the 10% and 90% quantiles`)],
      ["E_i(Q)", L(`oczekiwana sprzedaż przy zamówieniu ${v("Q")}: nie sprzeda się więcej, niż zamówiono`, `expected sales with an order of ${v("Q")}: no more can sell than was ordered`)],
      ["g_i, a_i", L("dodatkowa sprzedaż i uniknięty zapas: plan wobec zamówienia jak rok temu", "additional sales and stock avoided: the plan against ordering as last year")],
      ["p_i, m", L("cena półkowa produktu i marża brutto sklepu", "the product's shelf price and the store's gross margin")],
    ],
  },
};
const EQ_ORDER = Object.keys(EQS);
/* One step: title, a sentence, the equation and its symbols. `n` numbers the step when the whole sequence is shown. */
const equation = (key, n = null) => h("div", { class: "eq-step", "data-eq": key },
  h("h4", {}, n && h("span", { class: "n", text: String(n) }), EQS[key].title()),
  h("p", { class: "say", text: EQS[key].say() }), eq(...EQS[key].rows()), where(EQS[key].where()));
const equations = (...keys) => keys.map(k => equation(k));

/* ================================================================ the measures, explained */
const ACC = STORE.accuracy, FIT = STORE.fit;
const GLOSSARY = {
  r2: {
    name: () => L("R² (współczynnik determinacji)", "R² (coefficient of determination)"),
    rows: () => ["R^2 = 1 - \\frac{\\sum ( y - \\hat{y} )^2}{\\sum ( y - \\bar{y} )^2}"],
    say: () => L("Jaka część różnic w sprzedaży została przewidziana. 100% to prognoza bez błędu, 0% to prognoza nie lepsza niż wstawienie wszędzie średniej.",
      "The share of the differences in sales that was predicted. 100% is a forecast without error; 0% is no better than putting the mean everywhere."),
    here: () => L(`Roczna ilość na produkt: uczenie ${F.pct(YEAR.train_all.r2, 1)}, test ${F.pct(YEAR.test.r2, 1)}. Miesięczna ilość na produkt: uczenie ${F.pct(MONTHLY.train_all.r2, 1)}, test ${F.pct(MONTHLY.test.r2, 1)}. Tygodniowa sprzedaż sklepu: dopasowanie w całej przeszłości ${F.pct(FIT.r2, 1)}, rok naprzód w teście ${F.pct(ACC.test.r2, 1)}.`,
      `Yearly quantity per product: training ${F.pct(YEAR.train_all.r2, 1)}, test ${F.pct(YEAR.test.r2, 1)}. Monthly quantity per product: training ${F.pct(MONTHLY.train_all.r2, 1)}, test ${F.pct(MONTHLY.test.r2, 1)}. Weekly store sales: the fit over the whole past ${F.pct(FIT.r2, 1)}, a year ahead in the test ${F.pct(ACC.test.r2, 1)}.`),
    note: () => L(`R² zależy od tego, ile jest do wyjaśnienia. Produkty różnią się roczną sprzedażą nawet tysiąckrotnie; tygodnie jednego roku odbiegają od swojej średniej przeciętnie tylko o ${F.pct(ACC.test.spread, 1)}, więc ten sam błąd (${F.pct(ACC.test.mape, 1)} tygodnia) daje tam niższe R². Linia sezonu i kalendarza dopasowana do całego okresu, razem z testowanym rokiem, daje ${F.pct(LINES.hindsight.r2, 1)}: to granica dla prognozy tygodni sklepu opartej na sezonie i kalendarzu.`,
      `R² depends on how much there is to explain. Products differ in yearly sales by factors of up to thousands; the weeks of one year lie only ${F.pct(ACC.test.spread, 1)} from their own mean on average, so the same error (${F.pct(ACC.test.mape, 1)} of a week) gives a lower R² there. The line of season and calendar fitted to the whole period, the tested year included, gives ${F.pct(LINES.hindsight.r2, 1)}: that is the limit for a forecast of the store's weeks built on season and calendar.`),
  },
  r2base: {
    name: () => L("R² względem zamawiania jak rok temu", "R² against ordering as last year"),
    rows: () => ["R^2_{B} = 1 - \\frac{\\sum ( y - \\hat{y} )^2}{\\sum ( y - B )^2}"],
    say: () => L(`Jaka część błędu zamawiania jak rok temu znika po przejściu na plan. Zwykłe R² porównuje prognozę ze średnią; to porównuje ją z ilością z zeszłego roku (${v("B")}), czyli z tym, co kupiec zamówiłby bez modelu. Zero oznacza plan nie lepszy niż zeszły rok, wartość ujemna gorszy.`,
      `The share of the error of ordering as last year that disappears with the plan. The ordinary R² compares a forecast with the mean; this one compares it with last year's quantity (${v("B")}), that is with what a buyer would order without a model. Zero means a plan no better than last year, a negative value a worse one.`),
    here: () => L(`Test, produkty z pełnym rokiem historii. Roczna ilość na produkt: ${F.pct(YEAR.comparable.r2_against_last_year, 1)}. Miesięczna ilość na produkt: ${F.pct(MONTHLY.comparable.r2_against_last_year, 1)}.`,
      `The test, products with a full year of history. Yearly quantity per product: ${F.pct(YEAR.comparable.r2_against_last_year, 1)}. Monthly quantity per product: ${F.pct(MONTHLY.comparable.r2_against_last_year, 1)}.`),
  },
  wape: {
    name: () => L("Błąd ważony (WAPE)", "Weighted error (WAPE)"),
    rows: () => ["\\frac{\\sum | y - \\hat{y} |}{\\sum y}"],
    say: () => L("Suma pomyłek w sztukach podzielona przez sumę sprzedaży. Produkty z dużą sprzedażą ważą więcej, a pomyłki w górę i w dół się nie znoszą.",
      "The sum of the errors in units divided by the sum of sales. Products with large sales weigh more, and errors up and down do not cancel."),
    here: () => L(`Roczna ilość na produkt: uczenie ${F.pct(YEAR.train_all.wape, 1)}, test ${F.pct(YEAR.test.wape, 1)}. Na 100 sprzedanych sztuk plany produktów myliły się w teście łącznie o ${F.dec(YEAR.test.wape * 100, 0)}; zamawianie jak rok temu myliło się o ${F.dec(YEAR.comparable.last_year_wape * 100, 0)}.`,
      `Yearly quantity per product: training ${F.pct(YEAR.train_all.wape, 1)}, test ${F.pct(YEAR.test.wape, 1)}. Per 100 units sold, the product plans were off by ${F.dec(YEAR.test.wape * 100, 0)} in total in the test; ordering as last year was off by ${F.dec(YEAR.comparable.last_year_wape * 100, 0)}.`),
  },
  mape: {
    name: () => L("Średni błąd procentowy (MAPE)", "Mean percentage error (MAPE)"),
    rows: () => ["\\frac{1}{n} \\sum \\frac{| y - \\hat{y} |}{y}"],
    say: () => L("Typowa pomyłka jednego tygodnia, w procentach sprzedaży tego tygodnia. Liczona dla sumy sklepu albo działu.",
      "The typical error of one week, as a percentage of that week's sales. Computed for the total of the store or of a department."),
    here: () => L(`Sklep, tydzień naprzód w całej przeszłości (dopasowanie): ${F.pct(FIT.mape, 1)}. Sklep, rok naprzód: uczenie ${F.pct(ACC.train_all.mape, 1)}, test ${F.pct(ACC.test.mape, 1)}.`,
      `Store, one week ahead over the whole past (the fit): ${F.pct(FIT.mape, 1)}. Store, a year ahead: training ${F.pct(ACC.train_all.mape, 1)}, test ${F.pct(ACC.test.mape, 1)}.`),
  },
  year: {
    name: () => L("Błąd sumy rocznej i obciążenie", "Error of the yearly total, and bias"),
    rows: () => ["\\frac{| \\sum \\hat{y} - \\sum y |}{\\sum y}"],
    say: () => L("O ile prognoza całego roku różni się od sprzedaży całego roku. Bez wartości bezwzględnej to obciążenie: znak mówi, czy prognozy są za wysokie, czy za niskie.",
      "How far the forecast of a whole year is from the sales of that year. Without the absolute value it is the bias: its sign says whether the forecasts run high or low."),
    here: () => L(`Sklep: uczenie ${F.pct(ACC.train_all.year_error, 1)}, test ${F.pct(ACC.test.year_error, 1)}. Obciążenie w teście: ${F.signed(ACC.test.bias, x => F.pct(x, 1))}, czyli prognoza roku była średnio ${ACC.test.bias < 0 ? "za niska" : "za wysoka"}.`,
      `Store: training ${F.pct(ACC.train_all.year_error, 1)}, test ${F.pct(ACC.test.year_error, 1)}. Bias in the test: ${F.signed(ACC.test.bias, x => F.pct(x, 1))}, so the forecast of the year ran ${ACC.test.bias < 0 ? "low" : "high"} on average.`),
  },
  stages: {
    name: () => L("Dopasowanie, uczenie, test", "Fit, training, test"),
    say: () => L("Trzy różne pytania do modelu. O jakości planu mówi test: tylko tam model nie znał odpowiedzi.", "Three different questions to the model. The test speaks for the quality of the plan: only there did the model not know the answer."),
    list: () => [
      L(`<b>Dopasowanie.</b> Model końcowy przewiduje następny tydzień w danych, z których się uczył: ${nWeeks(FIT.weeks)}, od ${TRAIN.first_origin + 1}. tygodnia do końca danych. Tak statystyka definiuje wartości dopasowane.`,
        `<b>Fit.</b> The final model predicts the next week in the data it learned from: ${nWeeks(FIT.weeks)}, from week ${TRAIN.first_origin + 1} to the end of the data. This is how statistics defines fitted values.`),
      L(`<b>Uczenie.</b> Model końcowy planuje rok naprzód lata, które widział: ${YEAR.train_all.origins} planów rocznych, co ${CFG.fold_step} tygodni przez całą przeszłość.`,
        `<b>Training.</b> The final model plans, a year ahead, years it has seen: ${YEAR.train_all.origins} yearly plans, ${CFG.fold_step} weeks apart across the whole past.`),
      L(`<b>Test.</b> Osobny model, który nie widział nic po dniu planu, planuje rok naprzód. ${R.model.folds.length} razy, co ${CFG.fold_step} tygodni (sprawdzian kroczący).`,
        `<b>Test.</b> A separate model that saw nothing after the plan day plans a year ahead. ${R.model.folds.length} times, ${CFG.fold_step} weeks apart (rolling origin).`),
    ],
  },
  range: {
    name: () => L("Widełki 80%", "The 80% range"),
    say: () => L("Granice, w których mieściło się 8 z 10 przetestowanych przypadków. Nie są założeniem: to kwantyle 10% i 90% ilorazu sprzedaż / prognoza z testów.",
      "The limits that held 8 of 10 tested cases. They are not an assumption: they are the 10% and 90% quantiles of the ratio sales / forecast from the tests."),
    here: () => L(`Produkty: ${F.int(YEAR.test.n)} przetestowanych par produkt-rok w ${R.spread.counts.length} grupach według wielkości prognozy. Tygodnie sklepu: osobno dla każdego kwartału roku planu.`,
      `Products: ${F.int(YEAR.test.n)} tested product-years in ${R.spread.counts.length} groups by the size of the forecast. Weeks of the store: separately for each quarter of the plan year.`),
  },
  adi: {
    name: () => L("ADI i CV² (wzorzec popytu)", "ADI and CV² (demand pattern)"),
    rows: () => [`ADI = \\frac{\\text{${L("liczba tygodni", "number of weeks")}}}{\\text{${L("liczba tygodni ze sprzedażą", "number of weeks with a sale")}}} \\quad \\quad CV^2 = \\frac{\\sigma^2}{\\mu^2}`],
    say: () => L(`ADI mówi, jak często produkt się sprzedaje (1 to co tydzień), a CV², jak bardzo wahają się ilości w tygodniach ze sprzedażą (${v("σ")} to ich odchylenie standardowe, ${v("μ")} średnia). Granice ${F.dec(R.segments.adi_cut, 2)} i ${F.dec(R.segments.cv2_cut, 2)} dzielą produkty na cztery wzorce.`,
      `ADI says how often a product sells (1 is every week); CV² says how much the quantities swing in the weeks with a sale (${v("σ")} is their standard deviation, ${v("μ")} their mean). The cut-offs ${F.dec(R.segments.adi_cut, 2)} and ${F.dec(R.segments.cv2_cut, 2)} split products into four patterns.`),
  },
  abc: {
    name: () => L("Klasy ABC", "ABC classes"),
    say: () => L(`Produkty uszeregowane od największego przychodu z ostatnich ${R.segments.window_weeks} tygodni. Klasa A to te, które razem dają pierwsze ${F.pct(R.segments.abc_cuts[0])} przychodu, B kolejne ${F.pct(R.segments.abc_cuts[1] - R.segments.abc_cuts[0])}, C resztę.`,
      `Products ranked from the largest revenue of the last ${R.segments.window_weeks} weeks. Class A holds those that together give the first ${F.pct(R.segments.abc_cuts[0])} of revenue, B the next ${F.pct(R.segments.abc_cuts[1] - R.segments.abc_cuts[0])}, C the rest.`),
  },
};
const term = key => {
  const g = GLOSSARY[key];
  return h("div", { class: "term", "data-term": key },
    h("div", { class: "what" }, h("h4", { text: g.name() }), g.rows && eq(...g.rows())),
    h("div", { class: "text" }, h("p", { html: g.say() }), g.list && dots(g.list()), g.here && h("p", { class: "here", html: g.here() }), g.note && h("p", { class: "note", html: g.note() })));
};
const glossary = (...keys) => h("div", { class: "terms" }, ...(keys.length ? keys : Object.keys(GLOSSARY)).map(term));

/* ================================================================ explanations for the client ("i") */
const INFO = {
  plan: () => openList("all"),
  accuracy: () => openDrawer({
    kind: "i", title: L("Na ile można ufać planowi", "How far the plan can be trusted"), sub: L("Sprawdzian na 8 minionych latach", "A check on 8 past years"),
    body: () => [
      para(L(`Plan sprawdziliśmy tak, jak sprawdza się prognozę pogody: cofnęliśmy się w czasie, zrobiliśmy plan na rok naprzód i porównaliśmy go z tym, co naprawdę się sprzedało. Tak ${R.model.folds.length} razy.`,
        `The plan was checked the way a weather forecast is checked: we went back in time, made a plan a year ahead and compared it with what was really sold. This was done ${R.model.folds.length} times.`)),
      dots([
        L(`<b>R² ${F.pct(YEAR.test.r2)} w teście.</b> Produkty różnią się roczną sprzedażą; plan przewiduje ${F.pct(YEAR.test.r2)} tych różnic. 100% oznaczałoby prognozę bez błędu. Zamawianie tyle, co rok temu, daje ${F.pct(YEAR.comparable.last_year_r2)}.`,
          `<b>R² ${F.pct(YEAR.test.r2)} in the test.</b> Products differ in yearly sales; the plan predicts ${F.pct(YEAR.test.r2)} of those differences. 100% would be a forecast without error. Ordering the same as last year gives ${F.pct(YEAR.comparable.last_year_r2)}.`),
        L(`<b>R² ${F.pct(YEAR.train_all.r2)} w uczeniu.</b> Model, z którego pochodzi plan, uczył się na całej przeszłości: ${nWeeks(T)}. Tak trafia w lata, które już widział. Wynik w teście jest ważniejszy: tak model zachowa się w roku, którego nie zna.`,
          `<b>R² ${F.pct(YEAR.train_all.r2)} in training.</b> The model the plan comes from learned from the whole past: ${nWeeks(T)}. This is how it does on years it has already seen. The test figure matters more: that is how the model behaves in a year it does not know.`),
        L(`<b>Miesiąc: R² ${F.pct(MONTHLY.test.r2)} w teście.</b> Tyle różnic w miesięcznej sprzedaży produktów przewiduje plan rozłożony na miesiące, z którego powstaje lista zakupów; w uczeniu ${F.pct(MONTHLY.train_all.r2)}. Sprzedaż z tych samych miesięcy rok wcześniej daje ${F.pct(MONTHLY.comparable.last_year_r2)}.`,
          `<b>Month: R² ${F.pct(MONTHLY.test.r2)} in the test.</b> This is the share of the differences in the monthly sales of products predicted by the plan laid out over months, from which the purchase list is made; in training ${F.pct(MONTHLY.train_all.r2)}. The sales of the same months a year earlier give ${F.pct(MONTHLY.comparable.last_year_r2)}.`),
        L(`<b>Błąd tygodnia ${F.pct(STORE.accuracy.test.mape, 1)}.</b> W typowym tygodniu sprzedaż całego sklepu różniła się od prognozy sprzed roku o ${F.pct(STORE.accuracy.test.mape, 1)}. Z różnic między tygodniami jednego roku plan przewidział ${F.pct(STORE.accuracy.test.r2)} (R² tygodni sklepu).`,
          `<b>Weekly error ${F.pct(STORE.accuracy.test.mape, 1)}.</b> In a typical week the sales of the whole store differed from the forecast made a year earlier by ${F.pct(STORE.accuracy.test.mape, 1)}. Of the differences between the weeks of one year the plan predicted ${F.pct(STORE.accuracy.test.r2)} (R² of the store's weeks).`),
        L(`<b>Błąd roku ${F.pct(STORE.accuracy.test.year_error, 1)}.</b> O tyle roczna sprzedaż sklepu różniła się średnio od prognozy.`,
          `<b>Yearly error ${F.pct(STORE.accuracy.test.year_error, 1)}.</b> The yearly sales of the store differed from the forecast by this much on average.`),
      ]),
      para(L("Pojedynczy produkt jest trudniejszy do trafienia niż cały sklep. Dlatego przy każdym produkcie są widełki, a w segmentach wskazówki, jak zamawiać produkty nieprzewidywalne.",
        "A single product is harder to predict than the whole store. That is why every product comes with a range, and the segments say how to order the unpredictable ones.")),
      h("div", { class: "tools-row" }, btn(L("Zobacz sprawdzian", "See the back-test"), () => { closeDrawer(); go("method"); }, "primary")),
    ],
  }),
  chart: () => openDrawer({
    kind: "i", title: L("Jak czytać wykres", "How to read the chart"), sub: `${PERIOD.data()} | ${PERIOD.plan()}`,
    body: () => [
      dots([
        L(`<b>Ciemna linia</b> to sprzedaż, która już się wydarzyła: ${nWeeks(T)} danych sklepu, od ${PERIOD.dataStart()} do ${PERIOD.dataEnd()}.`, `<b>The dark line</b> is sales that have already happened: ${nWeeks(T)} of store data, from ${PERIOD.dataStart()} to ${PERIOD.dataEnd()}.`),
        L(`<b>Cienka niebieska linia</b> w przeszłości to model: jego prognoza na następny tydzień w danych, z których się uczył. Im bliżej ciemnej linii, tym lepiej model nauczył się rytmu sklepu. Typowa różnica: ${F.pct(STORE.fit.mape, 1)} tygodniowej sprzedaży.`,
          `<b>The thin blue line</b> in the past is the model: its forecast for the next week in the data it learned from. The closer it runs to the dark line, the better the model has learned the rhythm of the store. The typical gap: ${F.pct(STORE.fit.mape, 1)} of weekly sales.`),
        L(`<b>Niebieskie pole</b> to przyszłość: ${nWeeks(H)} planu, od ${PERIOD.planStart()} do ${PERIOD.planEnd()}. Tych tygodni nie ma w danych.`, `<b>The blue field</b> is the future: ${nWeeks(H)} of the plan, from ${PERIOD.planStart()} to ${PERIOD.planEnd()}. These weeks are not in the data.`),
        L("<b>Niebieska linia</b> to plan: średnia trzech prognoz tygodni. Są to tygodnie zeszłego roku przeniesione na nowy kalendarz, typowy rok sklepu i prognoza modelu.", "<b>The blue line</b> is the plan: the average of three forecasts of the weeks. They are last year's weeks moved to the new calendar, the store's typical year and the model's forecast."),
        L("<b>Jasny pas</b> pokazuje niepewność: w testach 8 z 10 tygodni mieściło się w takim pasie.", "<b>The light band</b> shows the uncertainty: in the tests 8 weeks in 10 fell inside such a band."),
      ]),
      para(L("Najedź na wykres, żeby zobaczyć dowolny tydzień: sprzedaż i model albo plan, święta i zmianę względem zeszłego roku.", "Move over the chart to see any week: sales and the model, or the plan, holidays and the change against last year.")),
    ],
  }),
  fit: () => openDrawer({
    kind: "i", title: L("Czy model nauczył się sklepu", "Has the model learned the store"), sub: L(`Cała przeszłość: ${PERIOD.data()}`, `The whole past: ${PERIOD.data()}`),
    body: () => [
      para(L(`Model, który układa plan, uczył się na całej przeszłości sklepu: na wszystkich ${nWeeks(T)} sprzedaży. Wykres pokazuje, jak dobrze ją odtwarza.`,
        `The model that draws up the plan learned from the whole past of the store: all ${nWeeks(T)} of sales. The chart shows how well it reproduces it.`)),
      dots([
        L("<b>Ciemna linia</b> to sprzedaż z danych.", "<b>The dark line</b> is sales from the data."),
        L("<b>Niebieska linia</b> to model: dla każdego tygodnia jego prognoza zrobiona tydzień wcześniej.", "<b>The blue line</b> is the model: for every week, its forecast made a week earlier."),
        L(`<b>Szare pole</b> na początku to pierwsze ${TRAIN.first_origin} tygodni. Model potrzebuje ich jako historii, zanim zrobi pierwszą prognozę.`, `<b>The grey field</b> at the start is the first ${TRAIN.first_origin} weeks. The model needs them as history before it makes its first forecast.`),
      ]),
      para(L(`W całym sklepie linie różnią się w typowym tygodniu o ${F.pct(STORE.fit.mape, 1)}. To dobry znak, ale jeszcze nie dowód: model widział te tygodnie. Dowodem jest test poniżej, w którym model przewiduje rok, którego nie znał.`,
        `Across the store the two lines differ by ${F.pct(STORE.fit.mape, 1)} in a typical week. This is a good sign, but not yet proof: the model has seen these weeks. The proof is the test below, in which the model predicts a year it did not know.`)),
    ],
  }),
  test: () => openDrawer({
    kind: "i", title: L("Jak czytać test", "How to read the test"), sub: L("Prognoza zrobiona rok wcześniej i to, co się sprzedało", "The forecast made a year earlier and what was sold"),
    body: () => [
      para(L("Tak wyglądałby plan, gdybyśmy używali go w minionych latach. Cofnęliśmy się w czasie, model nauczył się tylko wcześniejszych tygodni i zaplanował cały następny rok.",
        "This is what the plan would have looked like in past years. We went back in time; the model learned only from the earlier weeks and planned the whole year that followed.")),
      dots([
        L("<b>Ciemna linia</b> to sprzedaż, która potem nastąpiła.", "<b>The dark line</b> is the sales that followed."),
        L("<b>Niebieska linia</b> to prognoza sprzed roku. Pionowa przerywana kreska oznacza dzień, w którym powstała następna prognoza.", "<b>The blue line</b> is the forecast made a year earlier. The dashed vertical line marks the day the next forecast was made."),
      ]),
      para(L(`W typowym tygodniu prognoza sprzed roku różniła się od sprzedaży sklepu o ${F.pct(STORE.accuracy.test.mape, 1)}. Wykres pokazuje ostatnie ${STORE.backtest.length} ${word.year(STORE.backtest.length)} danych; wszystkich testów było ${R.model.folds.length}, co ${CFG.fold_step} tygodni.`,
        `In a typical week the forecast made a year earlier differed from the store's sales by ${F.pct(STORE.accuracy.test.mape, 1)}. The chart shows the last ${STORE.backtest.length} ${word.year(STORE.backtest.length)} of the data; there were ${R.model.folds.length} tests in all, ${CFG.fold_step} weeks apart.`)),
    ],
  }),
  future: () => openDrawer({
    kind: "i", title: L("Skąd wiadomo, jak będzie wyglądał przyszły rok", "How next year's shape is known"), sub: PERIOD.plan(),
    body: () => [
      para(L("Sklep ma swój rytm: te same tygodnie roku wyglądają podobnie. Plan tygodni łączy trzy spojrzenia na ten rytm i bierze z nich średnią.", "A store has its rhythm: the same weeks of the year look alike. The weekly plan joins three views of that rhythm and takes their average.")),
      dots([
        L("<b>Zeszły rok na nowym kalendarzu.</b> Tygodnie zeszłego roku, przesunięte razem ze świętami i dniami wypłat SNAP, które wypadają teraz w innych tygodniach.", "<b>Last year on the new calendar.</b> Last year's weeks, moved together with the holidays and SNAP benefit days, which now fall in other weeks."),
        L("<b>Typowy rok.</b> Jak sprzedaż układała się o tej porze roku i przy tych samych świętach we wszystkich latach danych, nie tylko w ostatnim. Jednorazowy skok z zeszłego roku tu się nie powtarza.", "<b>The typical year.</b> How sales ran at this time of year and around the same holidays in all the years of the data, not only the last one. A one-off jump of last year is not repeated here."),
        L("<b>Prognoza modelu.</b> Tydzień po tygodniu, z trendem każdego produktu, cenami i sezonem.", "<b>The model's forecast.</b> Week by week, with each product's trend, prices and season."),
        L("<b>Poziom z modelu.</b> Ile sprzeda się w całym roku, mówi model. Trzy spojrzenia decydują tylko o tym, jak ta ilość rozkłada się na tygodnie.", "<b>The level from the model.</b> How much sells in the whole year comes from the model. The three views only decide how that quantity is spread over the weeks."),
      ]),
      lineErrorsText(),
      para(L("Trójkąty pod wykresem pokazują tygodnie, w których nowy kalendarz zmienia plan o 1% lub więcej. Kropki to tygodnie ze świętem lub wydarzeniem.", "The triangles under the chart mark the weeks in which the new calendar moves the plan by 1% or more. The dots are weeks with a holiday or an event.")),
    ],
  }),
  months: () => openDrawer({
    kind: "i", title: L("Lista zakupów na każdy miesiąc", "A purchase list for every month"), sub: L("Jak z niej korzystać", "How to use it"),
    body: () => {
      const ids = planIds(), sum = summarize();
      return [
        para(L(`Plan roczny każdego produktu jest rozłożony na miesiące kalendarzowe. Na każdy miesiąc dostajesz listę ${nProducts(ids.length)}: ile zamówić, a obok na szaro, ile sprzedało się w tych samych tygodniach rok wcześniej.`,
          `The yearly plan of every product is laid out over calendar months. For each month you get a list of ${nProducts(ids.length)}: how much to order and, next to it in grey, how much was sold in the same weeks a year earlier.`)),
        dots([
          L(`<b>Oznaczenie</b> mówi, co plan zmienia w skali roku: zamów mniej (${F.int(sum.less.ids.length)}), zamów więcej (${F.int(sum.more.ids.length)}), bez zmian (${F.int(sum.same.ids.length)}) albo nowy produkt (${F.int(sum.fresh.length)}).`,
            `<b>The marking</b> says what the plan changes over the year: order less (${F.int(sum.less.ids.length)}), order more (${F.int(sum.more.ids.length)}), no change (${F.int(sum.same.ids.length)}) or a new product (${F.int(sum.fresh.length)}).`),
          L("<b>Zmiana w miesiącu</b> może mieć inny znak niż zalecenie na rok: święta, dni SNAP i dzień zamknięcia sklepu wypadają w innych tygodniach niż rok wcześniej.",
            "<b>The change in a month</b> can have another sign than the recommendation for the year: holidays, SNAP days and the day the store is closed fall in other weeks than a year earlier."),
          L(`<b>Koszt zakupu</b> to sztuki × cena × (1 − marża), przy marży brutto ${F.pct(state.margin)} ustawionej w widoku Plan.`,
            `<b>The purchase cost</b> is units × price × (1 − margin), at the gross margin of ${F.pct(state.margin)} set in the Plan view.`),
          L(`<b>Pierwszy i ostatni miesiąc są niepełne</b>, bo rok planu trwa ${PERIOD.plan()}: ${monthPeriod(0)} i ${monthPeriod(MONTHS.length - 1)}.`,
            `<b>The first and the last month are partial</b>, because the plan year runs ${PERIOD.plan()}: ${monthPeriod(0)} and ${monthPeriod(MONTHS.length - 1)}.`),
          L("<b>W Excelu</b> każdy arkusz ma filtr w nagłówku i sumę widocznych wierszy, więc po odfiltrowaniu działu albo oznaczenia widzisz jego ilość i koszt. Arkusz Podsumowanie zbiera wszystkie miesiące.",
            "<b>In Excel</b> every sheet has a filter in its header and a total of the visible rows, so after filtering a department or a marking you see its quantity and cost. The Summary sheet collects all months."),
        ]),
        h("div", { class: "cta", style: "padding-left:0" }, btn(L("Pobierz cały rok (Excel)", "Download the whole year (Excel)"), () => downloadPurchaseList(), "primary", "download")),
      ];
    },
  }),
  segments: () => openDrawer({
    kind: "i", title: L("Po co są segmenty", "What the segments are for"), sub: L("Klasa wartości i wzorzec popytu", "Value class and demand pattern"),
    body: () => [
      para(L("Nie każdy produkt zasługuje na tyle samo uwagi i nie każdy da się zamawiać tak samo. Segment odpowiada na dwa pytania.", "Not every product deserves the same attention, and not every product can be ordered the same way. A segment answers two questions.")),
      head3(L("Ile produkt waży w przychodzie", "How much the product weighs in revenue")),
      dots(ABC.map((a, k) => `<b>${a} (${pick(NAMES.abc[k])})</b>: ${pick(NAMES.abcDo[k])}`)),
      head3(L("Jak regularnie się sprzedaje", "How regularly it sells")),
      dots(NAMES.patternSay.map((t, k) => `<b>${patternName(k)}</b>: ${pick(t)}. ${pick(NAMES.patternDo[k])}`)),
    ],
  }),
  snap: () => openDrawer({
    kind: "i", title: L("Dni SNAP", "SNAP days"), sub: L("Dlaczego początek miesiąca sprzedaje więcej", "Why the start of the month sells more"),
    body: () => [
      para(L("SNAP (Supplemental Nutrition Assistance Program) to amerykański program pomocy żywnościowej. W danych tego sklepu dni z wypłatami to pierwszych 10 dni każdego miesiąca.",
        "SNAP (Supplemental Nutrition Assistance Program) is the US food assistance programme. In this store's data the benefit days are the first 10 days of every month.")),
      para(L(`Tydzień w całości objęty wypłatami sprzedaje w całym sklepie o <b>${F.pct(STORE.effects.snap_week, 0)}</b> więcej niż tydzień bez wypłat. Najmocniej reaguje żywność. Co roku te dni wypadają w innych tygodniach, więc plan przesuwa sprzedaż za nimi.`,
        `A week fully covered by benefit days sells <b>${F.pct(STORE.effects.snap_week, 0)}</b> more across the store than a week without them. Food reacts most. Every year these days fall in other weeks, so the plan moves sales with them.`)),
      para(L("<b>Zalecenie:</b> dostawy żywności planuj tak, żeby półki były pełne w pierwszych dniach miesiąca.", "<b>Advice:</b> time the food deliveries so that the shelves are full in the first days of the month.")),
    ],
  }),
  money: () => openDrawer({
    kind: "i", title: L("Czy te kwoty się sprawdzają", "Do these amounts hold up"), sub: L("Oczekiwane i rzeczywiste w 4 ostatnich testach", "Expected and realised in the last 4 tests"),
    body: () => [
      para(L("Kwoty na ekranie to wartości oczekiwane: średnia z tego, co może się zdarzyć. Sprawdziliśmy je na przeszłości, licząc pieniądze dwa razy: przed rokiem testowym i po nim.",
        "The amounts on the screen are expected values: the average over what may happen. We checked them on the past by counting the money twice: before a test year and after it.")),
      dots([
        L(`Niesprzedany zapas: plan zmniejszył go o <b>${F.pct(CHECK.excess_cut)}</b> względem zamawiania jak rok temu. Z oczekiwanej oszczędności zrealizowało się ${F.pct(CHECK.less_saving_ratio)}.`,
          `Unsold stock: the plan cut it by <b>${F.pct(CHECK.excess_cut)}</b> against ordering as last year. ${F.pct(CHECK.less_saving_ratio)} of the expected saving was realised.`),
        L(`Dodatkowa marża z większych zamówień: zrealizowało się ${F.pct(CHECK.more_profit_ratio)} oczekiwanej.`, `Additional margin from larger orders: ${F.pct(CHECK.more_profit_ratio)} of the expected amount was realised.`),
        L(`Druga strona: utracona sprzedaż ${CHECK.missed_cut < 0 ? "wzrosła o" : "spadła o"} <b>${F.pct(Math.abs(CHECK.missed_cut))}</b>, a strata marży przy mniejszych zamówieniach wyniosła ${F.pct(CHECK.less_profit_ratio)} oczekiwanej.`,
          `The other side: lost sales ${CHECK.missed_cut < 0 ? "rose by" : "fell by"} <b>${F.pct(Math.abs(CHECK.missed_cut))}</b>, and the margin lost on smaller orders came to ${F.pct(CHECK.less_profit_ratio)} of the expected amount.`),
      ]),
      para(L("Wniosek: plan pewnie zmniejsza zapas. Mniejsze zamówienia niosą ryzyko braków, dlatego produkty z klasy A warto przejrzeć osobno, zanim zetniesz zamówienie.",
        "The conclusion: the plan reliably cuts stock. Smaller orders carry a risk of shortages, so class A products deserve a separate look before an order is cut.")),
    ],
  }),
};

/* ================================================================ how it is calculated ("?") */
const bandTable = () => simpleTable([L("Prognoza roczna (szt.)", "Yearly forecast (units)"), L("Par w teście", "Pairs tested"), L("Widełki 80% (× prognoza)", "80% range (× forecast)"), L("Sprzedaż / prognoza", "Sales / forecast")],
  R.spread.counts.map((c, b) => {
    const lo = b ? R.spread.edges[b - 1] : 0, hi = R.spread.edges[b];
    return [hi == null ? L(`od ${F.int(lo)}`, `from ${F.int(lo)}`) : `${F.int(lo)}${DASH}${F.int(hi)}`, F.int(c), `${F.dec(R.spread.low[b], 2)}${DASH}${F.dec(R.spread.high[b], 2)}`, F.dec(R.spread.bias[b], 2)];
  }));
const METHOD = {
  saving: () => openDrawer({
    kind: "q", title: L("Mniej niesprzedanego zapasu: obliczenie", "Less unsold stock: the calculation"), sub: L("Zamówienie z planu wobec zamówienia jak rok temu", "The plan's order against last year's order"),
    body: () => [
      para(L("Dla każdego produktu porównujemy dwa zamówienia na rok: ilość z planu i ilość sprzedaną rok temu. Przyszły popyt nie jest znany, więc jego rozrzut bierzemy z testów.",
        "For every product two yearly orders are compared: the plan quantity and the quantity sold last year. Future demand is unknown, so its spread is taken from the tests.")),
      para(L(`Rozrzut: iloraz sprzedaż / prognoza dla ${F.int(YEAR.test.n)} przetestowanych par produkt-rok, w ${R.spread.counts.length} grupach według wielkości prognozy, po ${R.spread.n_quantiles} kwantyli w grupie. Popyt produktu to prognoza × iloraz, każdy kwantyl jednakowo prawdopodobny.`,
        `The spread: the ratio sales / forecast of ${F.int(YEAR.test.n)} tested product-years, in ${R.spread.counts.length} groups by the size of the forecast, ${R.spread.n_quantiles} quantiles per group. A product's demand is forecast × ratio, every quantile equally likely.`)),
      formula(L("oczekiwana sprzedaż(Q) = średnia z min(Q, prognoza × iloraz)<br>niesprzedany zapas(Q) = Q − oczekiwana sprzedaż(Q)<br>uniknięty zapas = niesprzedany zapas(rok temu) − niesprzedany zapas(plan)<br><b>kwota = uniknięty zapas × cena × (1 − marża)</b>",
        "expected sales(Q) = mean of min(Q, forecast × ratio)<br>unsold stock(Q) = Q − expected sales(Q)<br>stock avoided = unsold stock(last year) − unsold stock(plan)<br><b>amount = stock avoided × price × (1 − margin)</b>")),
      head3(L("To samo w symbolach", "The same in symbols")),
      equation("money"),
      para(L("Kwota to koszt zakupu towaru, który przy zamówieniu jak rok temu zostałby na półce. Te pieniądze nie przepadają, ale są zamrożone w towarze. Cena to ostatnia cena półkowa produktu.",
        "The amount is the purchase cost of goods that would stay on the shelf with last year's order. This money is not lost, but it is tied up in goods. The price is the product's latest shelf price.")),
      bandTable(),
      ...refs("trapero", "kolassa", "silver"),
    ],
  }),
  profit: () => openDrawer({
    kind: "q", title: L("Dodatkowa marża: obliczenie", "Additional margin: the calculation"), sub: L("Zamówienie z planu wobec zamówienia jak rok temu", "The plan's order against last year's order"),
    body: () => [
      para(L("Ten sam rozrzut popytu co przy zapasie. Gdy plan zamawia więcej niż rok temu, część dodatkowego towaru się sprzeda, a część zostanie.",
        "The same spread of demand as for stock. When the plan orders more than last year, part of the additional goods sells and part stays.")),
      formula(L("dodatkowa sprzedaż = oczekiwana sprzedaż(plan) − oczekiwana sprzedaż(rok temu)<br><b>kwota = dodatkowa sprzedaż × cena × marża</b>",
        "additional sales = expected sales(plan) − expected sales(last year)<br><b>amount = additional sales × price × margin</b>")),
      head3(L("To samo w symbolach", "The same in symbols")),
      equation("money"),
      para(L("Dla produktów zamawianych mniej dodatkowa sprzedaż jest ujemna: to ryzyko braku towaru, pokazane przy zaleceniu „Zamów mniej”. Dla zamawianych więcej ujemny jest uniknięty zapas: to koszt większego zamówienia.",
        "For products ordered less the additional sales are negative: this is the risk of running short, shown with the advice “Order less”. For products ordered more the stock avoided is negative: this is the cost of the larger order.")),
      ...refs("trapero", "silver"),
    ],
  }),
  months: () => openDrawer({
    kind: "q", title: L("Miesiące z tygodni", "Months from weeks"), sub: L("Jak plan tygodniowy staje się listą na miesiąc", "How the weekly plan becomes a monthly list"),
    body: () => {
      const ids = planIds(), all = MONTHS.map((_, m) => monthTotals(m, ids));
      const plan = all.reduce((a, t) => a + t.plan, 0), last = all.reduce((a, t) => a + t.last, 0), fresh = summarize().fresh.reduce((a, i) => a + P.last_year[i], 0);
      return [
        dots([
          L("Model prognozuje tygodnie Walmartu, od soboty do piątku. Tydzień, który przechodzi przez granicę miesięcy, jest dzielony według liczby dni: tydzień 28 maja – 3 czerwca 2016 daje 4/7 majowi i 3/7 czerwcowi.",
            "The model forecasts Walmart weeks, Saturday to Friday. A week that crosses the end of a month is divided by its days: the week of 28 May to 3 June 2016 gives 4/7 to May and 3/7 to June."),
          L("Udział miesiąca w roku produktu wynika z jego opublikowanych prognoz tygodniowych (z dokładnością do 0,01 szt.).",
            "A month's share of the product's year follows from its published weekly forecasts (to 0.01 of a unit)."),
          L("Ilość w miesiącu to plan roczny × udział, w pełnych sztukach. Każdy miesiąc dostaje część całkowitą, a brakujące sztuki trafiają po jednej do miesięcy z największą resztą (przy remisie do wcześniejszego). Miesiące sumują się dokładnie do planu rocznego produktu.",
            "The quantity of a month is the yearly plan × the share, in whole units. Every month gets the whole part, and the units still missing go, one each, to the months with the largest remainders (the earlier month on a tie). The months add up exactly to the product's yearly plan."),
          L(`Rok wcześniej to sprzedaż z ${H} tygodni przed planem, tydzień po tygodniu, rozłożona na te same miesiące tą samą metodą. Suma miesięcy równa się sprzedaży produktu z zeszłego roku.`,
            `A year earlier is the sales of the ${H} weeks before the plan, week by week, laid out over the same months by the same method. The months add up to the product's sales of last year.`),
          L("Produkt bez prognozy tygodniowej (same zera) jest rozkładany według liczby dni w miesiącu.", "A product without a weekly forecast (all zeros) is spread by the number of days in each month."),
          L("Koszt zakupu = sztuki × cena półkowa × (1 − marża brutto). Koszt całego roku równa się wartości planu w cenach półkowych × (1 − marża).", "Purchase cost = units × shelf price × (1 − gross margin). The cost of the whole year equals the value of the plan at shelf prices × (1 − margin)."),
        ]),
        formula(L("udział miesiąca = Σ (dni tygodnia w miesiącu × prognoza tygodnia) / (7 × Σ prognoz tygodni)<br>ilość w miesiącu = plan roczny × udział miesiąca, w pełnych sztukach",
          "share of a month = Σ (days of the week in the month × weekly forecast) / (7 × Σ weekly forecasts)<br>quantity of a month = yearly plan × share of the month, in whole units")),
        head3(L("Sprawdzenie sum", "Checking the totals")),
        dots([
          L(`Miesiące razem: ${F.units(plan)}, tyle co plan roczny sklepu.`, `All months together: ${F.units(plan)}, the same as the store's yearly plan.`),
          L(`Rok wcześniej razem: ${F.units(last)}. W tym ${F.units(fresh)} nowych produktów, które były w sprzedaży krócej niż rok; porównanie roczne w aplikacji liczy tylko produkty z pełnym rokiem (${F.units(last - fresh)}).`,
            `A year earlier together: ${F.units(last)}. This includes ${F.units(fresh)} of new products that were on sale for less than a year; the yearly comparison in the app counts only products with a full year (${F.units(last - fresh)}).`),
        ]),
        head3(L("Trafność miesięcy w testach", "Accuracy of the months in the tests")),
        dots([
          L(`R² ilości na produkt i miesiąc: uczenie ${F.pct(MONTHLY.train_all.r2, 1)}, test ${F.pct(MONTHLY.test.r2, 1)} (${F.int(MONTHLY.test.n)} par produkt-miesiąc w ${R.model.folds.length} testach).`,
            `R² of the quantity per product and month: training ${F.pct(MONTHLY.train_all.r2, 1)}, test ${F.pct(MONTHLY.test.r2, 1)} (${F.int(MONTHLY.test.n)} product-months in ${R.model.folds.length} tests).`),
          L(`Produkty z pełnym rokiem historii: plan ${F.pct(MONTHLY.comparable.model_r2, 1)}, sprzedaż z tych samych miesięcy rok wcześniej ${F.pct(MONTHLY.comparable.last_year_r2, 1)}. ${againstText(MONTHLY.comparable.r2_against_last_year)}`,
            `Products with a full year of history: the plan ${F.pct(MONTHLY.comparable.model_r2, 1)}, the sales of the same months a year earlier ${F.pct(MONTHLY.comparable.last_year_r2, 1)}. ${againstText(MONTHLY.comparable.r2_against_last_year)}`),
          L(`Suma miesiąca całego sklepu różniła się od prognozy średnio o ${F.pct(MONTHLY.store.mape, 1)}.`, `The monthly total of the whole store differed from the forecast by ${F.pct(MONTHLY.store.mape, 1)} on average.`),
          L("Test dotyczy prognozy tygodniowej rozłożonej na miesiące według dni, przed zaokrągleniem do pełnych sztuk.", "The test covers the weekly forecast laid out over months by days, before rounding to whole units."),
        ]),
        ...refs("retail", "oos"),
      ];
    },
  }),
  planrule: () => openDrawer({
    kind: "q", title: L("Ilość w planie: reguła", "The plan quantity: the rule"), sub: L("Od prognozy do zamówienia", "From the forecast to the order"),
    body: () => [
      dots([
        L("Prognoza roczna produktu to suma jego 52 prognoz tygodniowych.", "A product's yearly forecast is the sum of its 52 weekly forecasts."),
        L(`Plan to prognoza zaokrąglona do pełnych sztuk. Gdy różni się od sprzedaży z zeszłego roku o najwyżej ${F.pct(CFG.tolerance)} albo jedną sztukę, zostaje ilość z zeszłego roku.`,
          `The plan is the forecast rounded to whole units. When it differs from last year's sales by at most ${F.pct(CFG.tolerance)} or one unit, last year's quantity stays.`),
        L(`W planie są produkty z co najmniej ${R.model.min_history} tygodniami historii i ze sprzedażą w ostatnich ${H} tygodniach: ${F.int(R.data.n_plan)} z ${F.int(N)}.`,
          `The plan holds the products with at least ${R.model.min_history} weeks of history and a sale in the last ${H} weeks: ${F.int(R.data.n_plan)} of ${F.int(N)}.`),
        L("Widełki 80% produktu: prognoza × kwantyle 10% i 90% ilorazu sprzedaż / prognoza w jego grupie wielkości.", "A product's 80% range: forecast × the 10% and 90% quantiles of the ratio sales / forecast in its size group."),
      ]),
      ...equations("products", "plan"),
      para(L("<b>Plan to oczekiwana sprzedaż, a nie poziom zapasu.</b> Teoria zapasów dodaje do oczekiwanej sprzedaży zapas bezpieczeństwa, dobrany do kosztu braku towaru i kosztu nadmiaru. Dane sklepu nie zawierają kosztów, czasów dostaw ani stanów magazynu, więc plan kończy się na oczekiwanej sprzedaży, a widełki 80% pokazują, ile może być potrzebne.",
        "<b>The plan is expected sales, not a stock level.</b> Inventory theory adds a safety stock to expected sales, sized by the cost of running out and the cost of excess. The store's data hold no costs, lead times or stock levels, so the plan ends at expected sales, and the 80% range shows how much may be needed.")),
      head3(L("Rozrzut popytu w testach", "The spread of demand in the tests")),
      bandTable(),
      ...refs("retail", "kolassa", "silver"),
    ],
  }),
  margin: () => openDrawer({
    kind: "q", title: L("Marża brutto", "Gross margin"), sub: L("Jedyna liczba, którą ustawiasz", "The one number you set"),
    body: () => [
      para(L(`Marża brutto to część ceny, która zostaje po opłaceniu towaru. Domyślnie ${F.pct(CFG.margin)}: Walmart podał w raporcie rocznym za rok obrotowy 2017 marżę brutto 24,9%.`,
        `Gross margin is the part of the price left after paying for the goods. The default is ${F.pct(CFG.margin)}: Walmart reported a gross profit rate of 24.9% in its annual report for fiscal year 2017.`)),
      para(L("Marża zmienia tylko przeliczenie sztuk na pieniądze. Plan w sztukach zostaje ten sam.", "The margin only changes how units turn into money. The plan in units stays the same.")),
      formula(L("mniej niesprzedanego zapasu = uniknięty zapas × cena × (1 − marża)<br>dodatkowa marża = dodatkowa sprzedaż × cena × marża", "less unsold stock = stock avoided × price × (1 − margin)<br>additional margin = additional sales × price × margin")),
      ...refs("walmart"),
    ],
  }),
  accuracy: () => openDrawer({
    kind: "q", title: L("Trafność: definicje i wyniki", "Accuracy: definitions and results"), sub: L(`Uczenie na całej przeszłości, ${R.model.folds.length} testów rok naprzód`, `Training on the whole past, ${R.model.folds.length} tests a year ahead`),
    body: () => [
      para(L(`<b>Test.</b> ${R.model.folds.length} razy cofamy się w czasie (co ${CFG.fold_step} tygodni) i robimy prognozę na ${H} tygodnie modelem, który znał tylko wcześniejsze tygodnie. Efekty kalendarza też są wtedy szacowane tylko z przeszłości.`,
        `<b>Test.</b> ${R.model.folds.length} times we go back in time (every ${CFG.fold_step} weeks) and forecast ${H} weeks with a model that knew only the earlier weeks. Calendar effects are then estimated from the past only as well.`)),
      para(L(`<b>Uczenie.</b> Model końcowy uczył się na wszystkich ${F.int(T)} tygodniach. Planuje rok naprzód z ${YEAR.train_all.origins} dni startu, rozłożonych co ${CFG.fold_step} tygodni na całą przeszłość. Ostatnie ${R.model.folds.length} z nich to dni testów: tam widać, ile model traci na roku, którego nie znał.`,
        `<b>Training.</b> The final model learned from all ${F.int(T)} weeks. It plans a year ahead from ${YEAR.train_all.origins} start days, ${CFG.fold_step} weeks apart across the whole past. The last ${R.model.folds.length} of them are the test days: there one sees how much the model loses on a year it did not know.`)),
      para(L("<b>Dopasowanie.</b> Model końcowy przewiduje następny tydzień w danych, z których się uczył. To linia modelu na wykresach przeszłości.",
        "<b>Fit.</b> The final model predicts the next week in the data it learned from. This is the model's line on the charts of the past.")),
      glossary("r2", "r2base", "wape", "mape", "year"),
      head3(L("Roczna ilość na produkt, plan po planie", "Yearly quantity per product, plan by plan")),
      simpleTable([L("Plan od", "Plan from"), L("Produkty", "Products"), L("R² uczenie", "R² training"), L("R² test", "R² test"), L("Błąd test", "Error test")], [
        ...YEAR.early.map((f, k) => [dNum(iso(MODEL.early[k].plan_start)), F.int(f.n), F.pct(f.train_r2, 1), DASH, DASH]),
        ...YEAR.folds.map((f, k) => [dNum(iso(MODEL.folds[k].plan_start)), F.int(f.n), F.pct(f.train_r2, 1), F.pct(f.r2, 1), F.pct(f.wape, 1)])]),
      para(L(`Testy obejmują ostatnie ${R.model.folds.length} dni startu; dla wcześniejszych jest tylko uczenie. Razem: uczenie ${F.pct(YEAR.train_all.r2, 1)} (${F.int(YEAR.train_all.n)} par produkt-rok), test ${F.pct(YEAR.test.r2, 1)} (${F.int(YEAR.test.n)} par). Na samych latach testu uczenie daje ${F.pct(YEAR.train.r2, 1)}.`,
        `The tests cover the last ${R.model.folds.length} start days; the earlier ones have training only. In all: training ${F.pct(YEAR.train_all.r2, 1)} (${F.int(YEAR.train_all.n)} product-years), test ${F.pct(YEAR.test.r2, 1)} (${F.int(YEAR.test.n)} product-years). On the test years alone, training gives ${F.pct(YEAR.train.r2, 1)}.`)),
      para(L(`<b>Wobec zamawiania jak rok temu.</b> Dla ${F.int(YEAR.comparable.n)} par produkt-rok z pełnym rokiem historii R² planu w teście wynosi ${F.pct(YEAR.comparable.model_r2, 1)}, a zamówienia jak rok temu ${F.pct(YEAR.comparable.last_year_r2, 1)}. ${againstText(YEAR.comparable.r2_against_last_year)}`,
        `<b>Against ordering as last year.</b> For the ${F.int(YEAR.comparable.n)} product-years with a full year of history the R² of the plan in the test is ${F.pct(YEAR.comparable.model_r2, 1)}, and that of ordering as last year ${F.pct(YEAR.comparable.last_year_r2, 1)}. ${againstText(YEAR.comparable.r2_against_last_year)}`)),
      head3(L("Miesięczna ilość na produkt", "Monthly quantity per product")),
      h("div", { id: "monthAccuracy" }, simpleTable([L("Prognoza", "Forecast"), "R²", L("Błąd ważony", "Weighted error")], [
        [L("uczenie: cała przeszłość", "training: the whole past"), F.pct(MONTHLY.train_all.r2, 1), F.pct(MONTHLY.train_all.wape, 1)],
        [L("uczenie: lata testu", "training: the test years"), F.pct(MONTHLY.train.r2, 1), F.pct(MONTHLY.train.wape, 1)],
        [L("test", "test"), F.pct(MONTHLY.test.r2, 1), F.pct(MONTHLY.test.wape, 1)],
        [L("test, produkty z pełnym rokiem historii", "test, products with a full year of history"), F.pct(MONTHLY.comparable.model_r2, 1), F.pct(MONTHLY.comparable.model_wape, 1)],
        [L("te same produkty: te same miesiące rok wcześniej", "the same products: the same months a year earlier"), F.pct(MONTHLY.comparable.last_year_r2, 1), F.pct(MONTHLY.comparable.last_year_wape, 1)],
      ])),
      para(L(`Miesiąc kalendarzowy; tydzień na granicy miesięcy liczy się według liczby dni, tak jak w liście zakupów. W teście jest ${F.int(MONTHLY.test.n)} par produkt-miesiąc, w uczeniu ${F.int(MONTHLY.train_all.n)}. ${againstText(MONTHLY.comparable.r2_against_last_year)} Suma miesiąca całego sklepu różniła się od prognozy średnio o ${F.pct(MONTHLY.store.mape, 1)}${MONTHLY.store.mape_range ? ` (w pojedynczych testach od ${F.pct(MONTHLY.store.mape_range[0], 1)} do ${F.pct(MONTHLY.store.mape_range[1], 1)})` : ""}.`,
        `A calendar month; a week on the border of two months counts by its days, as in the purchase list. The test holds ${F.int(MONTHLY.test.n)} product-months, training ${F.int(MONTHLY.train_all.n)}. ${againstText(MONTHLY.comparable.r2_against_last_year)} The monthly total of the whole store differed from the forecast by ${F.pct(MONTHLY.store.mape, 1)} on average${MONTHLY.store.mape_range ? ` (${F.pct(MONTHLY.store.mape_range[0], 1)} to ${F.pct(MONTHLY.store.mape_range[1], 1)} in single tests)` : ""}.`)),
      head3(L("Sklep i działy: średni błąd tygodnia", "Store and departments: mean weekly error")),
      simpleTable([L("Zakres", "Scope"), L("Dopasowanie", "Fit"), L("Uczenie", "Training"), L("Test", "Test"), L("Błąd roku: test", "Yearly error: test")],
        ["store", ...DEPTS].map(k => { const a = R.scopes[k].accuracy; return [scopeName(k), F.pct(R.scopes[k].fit.mape, 1), F.pct(a.train_all.mape, 1), F.pct(a.test.mape, 1), F.pct(a.test.year_error, 1)]; })),
      para(L("Dopasowanie: tydzień naprzód w całej przeszłości. Uczenie i test: rok naprzód. Uczenie obejmuje też pierwsze lata, gdy historia była krótka, więc w pojedynczym dziale bywa wyższe niż test z ostatnich lat.",
        "Fit: one week ahead over the whole past. Training and test: a year ahead. Training also covers the first years, when the history was short, so in a single department it can be higher than the test of the last years.")),
      para(L(`<b>R² tygodni sklepu rok naprzód:</b> uczenie ${F.pct(ACC.train_all.r2, 1)} (na samych latach testu ${F.pct(ACC.train.r2, 1)}), test ${F.pct(ACC.test.r2, 1)}${ACC.test.r2_range ? ` (w pojedynczych testach od ${F.pct(ACC.test.r2_range[0], 1)} do ${F.pct(ACC.test.r2_range[1], 1)})` : ""}. ${deptR2Text()}`,
        `<b>R² of the store's weeks a year ahead:</b> training ${F.pct(ACC.train_all.r2, 1)} (on the test years alone ${F.pct(ACC.train.r2, 1)}), test ${F.pct(ACC.test.r2, 1)}${ACC.test.r2_range ? ` (${F.pct(ACC.test.r2_range[0], 1)} to ${F.pct(ACC.test.r2_range[1], 1)} in single tests)` : ""}. ${deptR2Text()}`)),
      para(overlapText()),
      ...refs("tashman", "cv", "measures", "fpp", "oos"),
    ],
  }),
  training: () => openDrawer({
    kind: "q", title: L("Uczenie na całej przeszłości", "Training on the whole past"), sub: L("Na czym model się uczył i co pokazuje jego linia", "What the model learned from and what its line shows"),
    body: () => [
      ...trainingText(),
      head3(L("Linia modelu: wartości dopasowane", "The model's line: fitted values")),
      para(L(`Dla każdego tygodnia od ${TRAIN.first_origin + 1}. do ${F.int(T)}. linia pokazuje prognozę modelu końcowego zrobioną tydzień wcześniej. To wartości dopasowane w sensie podręcznikowym: model zna sprzedaż do poprzedniego tygodnia włącznie, a jego drzewa widziały w uczeniu także ten tydzień. Dlatego linia mierzy dopasowanie, a nie trafność; trafność mierzy test.`,
        `For every week from ${TRAIN.first_origin + 1} to ${F.int(T)} the line shows the final model's forecast made a week earlier. These are fitted values in the textbook sense: the model knows the sales up to the previous week, and its trees have also seen this week in training. So the line measures fit, not accuracy; accuracy is measured by the test.`)),
      eq("\\hat{y}_{i,t} = \\min( L_{i,t-1} \\cdot \\exp F(x_{i,t-1,1}), c \\cdot \\max_{u < t} y_{i,u} )"),
      para(L(`Sprzedaż i model sumujemy po tych samych produktach: tych, które model w danym tygodniu prognozował (w sprzedaży od co najmniej ${MODEL.min_history} tygodni). W sklepie dają one ${F.pct(STORE.fit.covered, 1)} sprzedaży. Na wykresie pozostałe produkty są doliczone do linii modelu po swojej sprzedaży, żeby obie linie dotyczyły całego asortymentu.`,
        `Sales and the model are summed over the same products: those the model forecast in that week (on sale for at least ${MODEL.min_history} weeks). In the store they make ${F.pct(STORE.fit.covered, 1)} of sales. On the chart the remaining products are added to the model's line at their sales, so that both lines cover the whole assortment.`)),
      simpleTable([L("Zakres", "Scope"), "R²", L("Średni błąd tygodnia", "Mean weekly error"), L("Obciążenie", "Bias"), L("Udział w sprzedaży", "Share of sales")],
        ["store", ...DEPTS].map(k => { const f = R.scopes[k].fit; return [scopeName(k), F.pct(f.r2, 1), F.pct(f.mape, 1), F.signed(f.bias, x => F.pct(x, 1)), F.pct(f.covered, 1)]; })),
      para(L(`Na poziomie pojedynczego produktu i tygodnia jest ${F.int(MODEL.products.week.fit.n)} wartości dopasowanych.`, `At the level of a single product and week there are ${F.int(MODEL.products.week.fit.n)} fitted values.`)),
      ...refs("fpp", "tashman"),
    ],
  }),
  shape: () => openDrawer({
    kind: "q", title: L("Jak powstaje linia przyszłości", "How the line of the future is built"), sub: L("Trzy prognozy tygodni, uśrednione z równymi wagami", "Three forecasts of the weeks, averaged with equal weights"),
    body: () => {
      const c = LINES, row = (name, key) => [name, F.pct(c[key].mape, 2), F.pct(c[key].r2, 1)];
      return [
        dots([
          L(`<b>Efekty kalendarza.</b> Dla każdego działu regresja tygodniowej sprzedaży (logarytm, względem średniej z ${H} tygodni wokół) na krzywą sezonu, liczbę dni SNAP, dzień zamknięcia, ${N_EVENTS} flag świąt i wydarzeń oraz tygodnie wokół ${MAJOR.length} największych świąt. Efekty wydarzeń są ściągane ku zeru (regresja grzbietowa, λ = ${F.dec(SHAPE.ridge, 0)}).`,
            `<b>Calendar effects.</b> For every department a regression of weekly sales (log, relative to the mean of the ${H} weeks around) on the season curve, the number of SNAP days, the closed day, ${N_EVENTS} flags of holidays and events, and the weeks around the ${MAJOR.length} largest holidays. Event effects are shrunk towards zero (ridge regression, λ = ${F.dec(SHAPE.ridge, 0)}).`),
          L("<b>Zmiana kalendarza.</b> Dla każdego tygodnia planu: efekt jego kalendarza podzielony przez efekt kalendarza tego samego tygodnia rok wcześniej. Równo 1, gdy oba tygodnie mają te same święta, dni SNAP i dni otwarcia.",
            "<b>Calendar change.</b> For every week of the plan: the effect of its calendar divided by the effect of the calendar of the same week a year earlier. Exactly 1 when both weeks have the same holidays, SNAP days and opening days."),
          L("<b>Kopia zeszłego roku.</b> Tygodniowa sprzedaż działu z zeszłego roku × zmiana kalendarza, przeskalowana do rocznej sumy z modelu.", "<b>The copy of last year.</b> Last year's weekly sales of the department × calendar change, scaled to the model's yearly total."),
          L(`<b>Linia sezonu.</b> Prognoza tej samej regresji na rok planu: krzywa sezonu (regresja harmoniczna, ${SHAPE.fourier} harmoniczne) i kalendarz każdego tygodnia, rozłożone tak, by rok sumował się do rocznej sumy z modelu. Nie korzysta z pojedynczych tygodni zeszłego roku, więc nie powtarza jego jednorazowych odchyleń. Na wykresie nazywa się „typowy rok”.`,
            `<b>The season line.</b> The forecast of the same regression for the plan year: the season curve (a harmonic regression, ${SHAPE.fourier} harmonics) and the calendar of every week, laid out so that the year adds up to the model's yearly total. It uses no single week of last year, so it does not repeat last year's one-off deviations. On the chart it is called “typical year”.`),
          L(`<b>Linia planu.</b> Średnia krzywej modelu, kopii i linii sezonu, z równymi wagami (po 1/${SHAPE.members.length}). Równe wagi to standard łączenia prognoz; żadnej wagi nie dobieramy.`,
            `<b>The plan line.</b> The average of the model's curve, the copy and the season line, with equal weights (1/${SHAPE.members.length} each). Equal weights are the standard for combining forecasts; no weight is fitted.`),
          L("<b>Produkty.</b> Każdy produkt zachowuje własną krzywą z modelu, pomnożoną tydzień po tygodniu przez linia planu / krzywa modelu swojego działu. Produkty sumują się do linii.",
            "<b>Products.</b> Every product keeps its own curve from the model, multiplied week by week by plan line / model curve of its department. The products add up to the line."),
        ]),
        head3(L("Równania", "Equations")),
        ...equations("calendar", "line", "products"),
        head3(L("Czy to działa: tygodniowa sprzedaż sklepu w testach", "Does it work: weekly store sales in the tests")),
        h("div", { id: "lines" }, simpleTable([L("Linia", "Line"), L("Średni błąd tygodnia", "Mean weekly error"), "R²"], [
          row(L("sam model", "the model alone"), "model"),
          row(L("kopia zeszłego roku, stary kalendarz", "copy of last year, old calendar"), "copy_plain"),
          row(L("kopia zeszłego roku, nowy kalendarz", "copy of last year, new calendar"), "copy"),
          row(L("linia sezonu", "the season line"), "season"),
          row(L("średnia modelu i kopii", "average of the model and the copy"), "pair"),
          row(L("linia planu: średnia trzech", "the plan line: average of the three"), "plan"),
          row(L("granica: linia sezonu znająca cały okres", "the limit: the season line knowing the whole period"), "hindsight"),
        ])),
        para(L(`Średnie z ${R.model.folds.length} testów rok naprzód. Każda linia ma tę samą roczną sumę z modelu, więc różnią się tylko rozkładem na tygodnie; R² liczone jest w obrębie testowanego roku.`,
          `Means of the ${R.model.folds.length} tests a year ahead. Every line has the same yearly total from the model, so they differ only in how it is spread over the weeks; R² is computed within the tested year.`)),
        para(L(`W ${F.int(c.moved_weeks.n)} przetestowanych tygodniach, w których kalendarz zmieniał sprzedaż o ponad 1%, błąd kopii zmienił się po przeniesieniu na nowy kalendarz z ${F.pct(c.moved_weeks.copy_plain, 2)} na ${F.pct(c.moved_weeks.copy, 2)}.`,
          `In the ${F.int(c.moved_weeks.n)} tested weeks in which the calendar moved sales by more than 1%, the error of the copy went from ${F.pct(c.moved_weeks.copy_plain, 2)} to ${F.pct(c.moved_weeks.copy, 2)} after the move to the new calendar.`)),
        choiceText(),
        limitText(),
        para(L("<b>Pas niepewności:</b> plan × kwantyle 10% i 90% ilorazu sprzedaż / prognoza z testów, osobno dla każdego kwartału horyzontu.", "<b>The uncertainty band:</b> plan × the 10% and 90% quantiles of the ratio sales / forecast from the tests, separately for each quarter of the horizon.")),
        ...refs("combo", "puzzle", "dhr", "topdown", "ridge"),
      ];
    },
  }),
  calendar: () => openDrawer({
    kind: "q", title: L("Kalendarz roku planu", "The calendar of the plan year"), sub: L("Skąd daty świąt i dni SNAP", "Where the holiday dates and SNAP days come from"),
    body: () => {
      const v = R.calendar.validation;
      return [
        para(L(`Kalendarz M5 kończy się ${dNum(iso(v.last_day))}. Dalsze daty wyznaczają reguły: stałe daty, n-ty dzień tygodnia w miesiącu, Wielkanoc zachodnia i prawosławna, kalendarz hebrajski i muzułmański. Dni SNAP w Kalifornii to pierwszych 10 dni miesiąca, a sklep jest zamknięty 25 grudnia.`,
          `The M5 calendar ends on ${dNum(iso(v.last_day))}. Later dates follow from rules: fixed dates, the n-th weekday of a month, Western and Orthodox Easter, the Hebrew and Islamic calendars. SNAP days in California are the first 10 days of a month, and the store is closed on 25 December.`)),
        para(L(`Reguły sprawdzono na kalendarzu z pliku: z ${F.int(v.events_in_file)} dat ${F.int(v.same_day)} zgadza się co do dnia, a ${F.int(v.same_week)} co do tygodnia.`,
          `The rules were checked against the calendar of the file: of ${F.int(v.events_in_file)} dates ${F.int(v.same_day)} agree to the day and ${F.int(v.same_week)} to the week.`)),
        para(L("Zmiana kalendarza dla całego sklepu to średnia zmian działów, ważona ich sprzedażą w tym samym tygodniu rok wcześniej.", "The calendar change of the whole store is the mean of the departments' changes, weighted by their sales in the same week a year earlier.")),
        head3(L("Efekt pełnego tygodnia SNAP i tygodnia z Bożym Narodzeniem", "Effect of a full SNAP week and of the Christmas week")),
        simpleTable([L("Zakres", "Scope"), L("Tydzień z 7 dniami SNAP", "Week with 7 SNAP days"), L("Tydzień z 25 grudnia", "Week with 25 December")],
          ["store", ...DEPTS].map(k => { const e = R.scopes[k].effects; return [scopeName(k), e ? F.signed(e.snap_week, x => F.pct(x, 1)) : DASH, e ? F.signed(e.christmas_week, x => F.pct(x, 1)) : DASH]; })),
        ...refs("m5", "ridge", "retail"),
      ];
    },
  }),
  segments: () => openDrawer({
    kind: "q", title: L("Segmenty: definicje", "Segments: definitions"), sub: L("Klasa ABC i wzorzec popytu", "ABC class and demand pattern"),
    body: () => {
      const g = R.segments;
      return [
        para(L(`<b>Klasa ABC.</b> Produkty posortowane malejąco według przychodu z ostatnich ${g.window_weeks} tygodni. Produkt należy do A, dopóki łączny udział większych od niego jest poniżej ${F.pct(g.abc_cuts[0])}; do B poniżej ${F.pct(g.abc_cuts[1])}; reszta to C.`,
          `<b>ABC class.</b> Products sorted by revenue of the last ${g.window_weeks} weeks, largest first. A product is A while the combined share of the larger ones is below ${F.pct(g.abc_cuts[0])}; B below ${F.pct(g.abc_cuts[1])}; the rest is C.`)),
        para(L(`<b>Wzorzec popytu</b> z tygodniowej sprzedaży ostatnich ${g.window_weeks} tygodni, według dwóch liczb:`, `<b>Demand pattern</b> from the weekly sales of the last ${g.window_weeks} weeks, by two numbers:`)),
        eq(...GLOSSARY.adi.rows()),
        simpleTable([L("Wzorzec", "Pattern"), "ADI", "CV²"], [
          [patternName(0), `< ${F.dec(g.adi_cut, 2)}`, `< ${F.dec(g.cv2_cut, 2)}`], [patternName(1), `< ${F.dec(g.adi_cut, 2)}`, `≥ ${F.dec(g.cv2_cut, 2)}`],
          [patternName(2), `≥ ${F.dec(g.adi_cut, 2)}`, `< ${F.dec(g.cv2_cut, 2)}`], [patternName(3), `≥ ${F.dec(g.adi_cut, 2)}`, `≥ ${F.dec(g.cv2_cut, 2)}`]]),
        para(L("ADI to liczba tygodni podzielona przez liczbę tygodni ze sprzedażą; σ i μ to odchylenie standardowe i średnia ilości w tygodniach ze sprzedażą.", "ADI is the number of weeks divided by the number of weeks with a sale; σ and μ are the standard deviation and the mean of the quantities in the weeks with a sale.")),
        head3(L("Trafność rocznej prognozy w segmentach (test)", "Accuracy of the yearly forecast by segment (test)")),
        simpleTable([L("Segment", "Segment"), L("Produkty", "Products"), L("Udział w przychodzie", "Share of revenue"), L("Błąd: model", "Error: model"), L("Błąd: jak rok temu", "Error: as last year")],
          g.cells.map(c => [segmentName(c.abc, c.pattern), F.int(c.n), F.pct(c.revenue_share, 1), c.test ? F.pct(c.test.model_wape, 0) : DASH, c.test ? F.pct(c.test.last_year_wape, 0) : DASH])),
        para(L("Błąd liczony dla produktów z pełnym rokiem historii; segment produktu to ten, który miał w dniu prognozy.", "The error is computed for products with a full year of history; a product's segment is the one it had on the day of the forecast.")),
        ...refs("sbc", "abc", "silver"),
      ];
    },
  }),
  money: () => openDrawer({
    kind: "q", title: L("Sprawdzian pieniędzy", "The check of the money"), sub: L("Oczekiwane wobec rzeczywistych", "Expected against realised"),
    body: () => [
      para(L(`W ${F.int(CHECK.folds_checked)} ostatnich testach rozrzut popytu wzięto wyłącznie z testów zakończonych przed dniem planu. Z niego policzono kwoty oczekiwane. Potem te same kwoty policzono ze sprzedażą, która naprawdę nastąpiła.`,
        `In the last ${F.int(CHECK.folds_checked)} tests the spread of demand was taken only from tests completed before the day of the plan. The expected amounts were computed from it. Then the same amounts were computed with the sales that really followed.`)),
      simpleTable([L("Pozycja", "Item"), L("Oczekiwane", "Expected"), L("Rzeczywiste", "Realised"), L("Rzeczywiste / oczekiwane", "Realised / expected")], [
        [L("mniej zapasu przy mniejszych zamówieniach", "less stock from smaller orders"), F.usd(CHECK.less_saving_expected), F.usd(CHECK.less_saving_realised), F.pct(CHECK.less_saving_ratio)],
        [L("marża utracona przy mniejszych zamówieniach", "margin lost on smaller orders"), F.usd(CHECK.less_profit_expected), F.usd(CHECK.less_profit_realised), F.pct(CHECK.less_profit_ratio)],
        [L("marża z większych zamówień", "margin from larger orders"), F.usd(CHECK.more_profit_expected), F.usd(CHECK.more_profit_realised), F.pct(CHECK.more_profit_ratio)],
        [L("zapas dodany przy większych zamówieniach", "stock added by larger orders"), F.usd(-CHECK.more_saving_expected), F.usd(-CHECK.more_saving_realised), F.pct(CHECK.more_saving_ratio)],
      ]),
      para(L(`Kwoty w tabeli: suma ${F.int(CHECK.folds_checked)} lat, marża ${F.pct(R.money_check.margin)}. We wszystkich ${R.model.folds.length} testach plan zmniejszył niesprzedany zapas o ${F.pct(CHECK.excess_cut)} (przy zamawianiu jak rok temu zostawało ${F.pct(CHECK.excess_last_share)} sprzedaży), a utracona sprzedaż ${CHECK.missed_cut < 0 ? "wzrosła" : "spadła"} o ${F.pct(Math.abs(CHECK.missed_cut))} (przy zamawianiu jak rok temu brakowało ${F.pct(CHECK.missed_last_share)} sprzedaży).`,
        `Amounts in the table: the total of ${F.int(CHECK.folds_checked)} years at a margin of ${F.pct(R.money_check.margin)}. Over all ${R.model.folds.length} tests the plan cut unsold stock by ${F.pct(CHECK.excess_cut)} (ordering as last year left ${F.pct(CHECK.excess_last_share)} of sales unsold), and lost sales ${CHECK.missed_cut < 0 ? "rose" : "fell"} by ${F.pct(Math.abs(CHECK.missed_cut))} (ordering as last year missed ${F.pct(CHECK.missed_last_share)} of sales).`)),
      ...refs("tashman", "trapero"),
    ],
  }),
  data: () => openDrawer({
    kind: "q", title: L("Dane", "The data"), sub: L("Prawdziwa sprzedaż sklepu Walmart", "Real sales of a Walmart store"),
    body: () => {
      const d = R.data;
      return [
        para(L(`Dane pochodzą z konkursu prognostycznego M5: dzienna sprzedaż ${F.int(d.source.series_in_file)} par produkt-sklep w ${d.source.stores_in_file.length} sklepach Walmart w Kalifornii, Teksasie i Wisconsin. Aplikacja używa sklepu <b>${R.meta.store}</b> (${stateName()}): ${nProducts(N)} w ${DEPTS.length} działach.`,
          `The data come from the M5 forecasting competition: daily sales of ${F.int(d.source.series_in_file)} product-store pairs in ${d.source.stores_in_file.length} Walmart stores in California, Texas and Wisconsin. The app uses store <b>${R.meta.store}</b> (${stateName()}): ${nProducts(N)} in ${DEPTS.length} departments.`)),
        dots([
          L(`Okres: ${PERIOD.data()}, czyli ${F.int(T)} pełnych tygodni Walmart (sobota do piątku). Końcowe dni pliku, które nie tworzą pełnego tygodnia (${d.source.days_dropped}), są pominięte.`,
            `Period: ${PERIOD.data()}, that is ${F.int(T)} full Walmart weeks (Saturday to Friday). The closing days of the file that do not make a full week (${d.source.days_dropped}) are left out.`),
          L("Ceny: tygodniowe ceny półkowe każdego produktu. Nazwy produktów i działów są w danych zanonimizowane (np. FOODS_3_090).", "Prices: weekly shelf prices of every product. Product and department names are anonymised in the data (e.g. FOODS_3_090)."),
          L(`Plan: ${PERIOD.plan()}, pierwsze ${H} tygodni, których nie ma w danych.`, `The plan: ${PERIOD.plan()}, the first ${H} weeks that are not in the data.`),
        ]),
        simpleTable([L("Plik", "File"), L("Rozmiar", "Size"), "SHA-256"], d.files.map(f => [f.name, F.dec(f.bytes / 1e6, 1) + NB + "MB", f.sha256.slice(0, 16) + "…"])),
        para(L("Źródło plików: M5 Forecasting – Accuracy, Zenodo, rekord 12636070, licencja CC BY 4.0.", "Source of the files: M5 Forecasting – Accuracy, Zenodo, record 12636070, licence CC BY 4.0.")),
        ...refs("m5"),
      ];
    },
  }),
  model: () => openDrawer({
    kind: "q", title: L("Model", "The model"), sub: L("Jaki to model, na czym się uczył i co dokładnie liczy", "Which model it is, what it learned from and what exactly it computes"),
    body: () => {
      const m = R.model;
      return [
        modelFacts(),
        head3(L("Na czym się uczył", "What it learned from")),
        ...trainingText(),
        head3(L("Równania", "Equations")),
        ...equations("level", "model", "loss"),
        head3(`${nVariables()} ${inGroups()}`),
        simpleTable([L("Grupa", "Group"), L("Zmienne", "Variables"), L("Wzrost błędu po wymieszaniu", "Rise of the error when shuffled")],
          Object.entries(m.feature_groups).map(([g, n]) => [pick(NAMES.group[g]), F.int(n), F.signed(m.importance[g] ? m.importance[g].product_week : null, v => F.pct(v, 1))])),
        para(L("Wzrost błędu: o ile rośnie błąd prognoz ostatniego testu (produkt-tydzień), gdy wartości grupy zmiennych zostaną losowo wymieszane między wierszami. Zero oznacza, że model z grupy nie korzysta.",
          "Rise of the error: how much the error of the last test's forecasts (product-week) grows when the values of a group of variables are shuffled across rows. Zero means the model does not use the group.")),
        CLIMATE && para(L("Zmienne klimatyczne to długość dnia i promieniowanie słoneczne na szerokości geograficznej Kalifornii, liczone wzorami FAO-56; nie wymagają prognozy pogody.",
          "The climate variables are day length and solar radiation at the latitude of California, computed with the FAO-56 equations; they need no weather forecast.")),
        ECONOMY && para(economyText()),
        ...refs("gbm", "sklearn", "lgbm", "trees", "global", "direct", "m5", CLIMATE && "fao", ECONOMY && "unrate", ECONOMY && "cpi", ECONOMY && "gas"),
      ];
    },
  }),
};

/* ================================================================ shared pieces of the views */
function scopeSelect(onchange, id = "scope") {
  return h("select", { id, "aria-label": L("Zakres", "Scope"), onchange: e => { state.scope = e.target.value; onchange(); } },
    ...["store", ...DEPTS].map(k => h("option", { value: k, selected: k === state.scope, text: scopeName(k) })));
}
const viewHead = (title, lead) => h("div", {}, h("div", { class: "eyebrow", text: storeLine() }), h("h1", { text: title }), lead && h("p", { class: "lead", html: lead }));
const legendItem = (cls, text) => h("span", {}, h("i", { class: cls }), text);
function topProducts(ids, key, n = 5) {
  const rows = ids.map(productRow).sort(SORTS[key][1]).slice(0, n);
  return h("div", { class: "scroll-x" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Największe pozycje", "Largest items") }), h("th", { class: "hide-s", text: L("Rok temu", "Last year") }), h("th", { class: "future", text: L("Plan", "Plan") }),
      h("th", { text: L("Zmiana (szt.)", "Change (units)") }), key === "stock" ? usdHead("Niesprzedany zapas", "Unsold stock") : usdHead("Marża", "Margin"))),
    h("tbody", {}, ...rows.map(r => h("tr", { class: "click", tabindex: "0", "data-id": r.id, onclick: () => openProduct(r.i), onkeydown: e => { if (e.key === "Enter") openProduct(r.i); } },
      h("td", { class: "l id" }, r.id, h("span", { class: "dept", text: deptName(DEPTS[r.dept]) })), h("td", { class: "hide-s", text: F.int(r.ly) }), h("td", { class: "future", text: F.int(r.plan) }),
      h("td", { text: F.signed(r.change, F.int) }), h("td", { text: money(key === "stock" ? r.stock : r.margin) }))))));
}
function openDownloads() {
  const sum = summarize();
  const item = (title, text, fn) => h("li", {}, h("b", { text: title }), btn("CSV", fn, "", "download"), h("p", { text }));
  openDrawer({
    kind: "", title: L("Pobierz plan", "Download the plan"), sub: `${R.meta.store} · ${PERIOD.plan()}`,
    body: () => [
      para(L("Pliki CSV otworzysz w Excelu; lista zakupów jest gotowym skoroszytem Excel. Kwoty przeliczone przy marży brutto ", "The CSV files open in Excel; the purchase list is a ready Excel workbook. Amounts are computed at a gross margin of ") + F.pct(state.margin) + "."),
      h("div", { class: "pick" }, h("div", {}, h("b", { text: L("Lista zakupów miesiąc po miesiącu", "Purchase list month by month") }),
        h("p", { text: L(`Skoroszyt Excel: arkusz na każdy z ${MONTHS.length} miesięcy, oznaczenia, rok wcześniej na szaro, koszt zakupu.`, `An Excel workbook: a sheet for each of the ${MONTHS.length} months, markings, the year earlier in grey, purchase cost.`) })),
        btn("Excel", () => downloadPurchaseList(), "primary", "download")),
      h("ul", { class: "rows", style: "margin:0 -20px" },
        item(L("Plan na rok", "The yearly plan"), L(`${nProducts(sum.all.length)}: ilość na rok, zmiana, widełki, zalecenie, pieniądze.`, `${nProducts(sum.all.length)}: yearly quantity, change, range, recommendation, money.`), () => download(fileName("plan"), planHead(), planRows(sum.all))),
        item(L("Plan tydzień po tygodniu", "The plan week by week"), L(`Te same produkty, ${H} kolumn tygodni.`, `The same products, ${H} weekly columns.`), () => download(fileName("plan-tygodnie"), weekHead(), weekRows(sum.all))),
        item(L("Zamów mniej", "Order less"), nProducts(sum.less.ids.length), () => download(fileName("zamow-mniej"), planHead(), planRows(sum.less.ids))),
        item(L("Zamów więcej", "Order more"), nProducts(sum.more.ids.length), () => download(fileName("zamow-wiecej"), planHead(), planRows(sum.more.ids))),
        item(L("Kalendarz roku planu", "Calendar of the plan year"), L("Plan sklepu, zmiana kalendarza, dni SNAP i wydarzenia dla każdego tygodnia.", "Store plan, calendar change, SNAP days and events for every week."), () => download(fileName("kalendarz"), calendarHead(), calendarRows()))),
    ],
  });
}

/* ================================================================ view: plan */
let live = [];
const bind = (el, fn) => { live.push(() => fn(el)); fn(el); return el; };
function viewPlan() {
  let sum = summarize();
  const refresh = () => { sum = summarize(); live.forEach(f => f()); };
  const acc = STORE.accuracy;
  const kpi = (dot, name, onInfo, onMethod, ...body) => h("div", { class: "kpi" },
    h("div", { class: "top" }, h("span", { class: "name" }, dot && h("i", { class: dot }), name), helpPair(onInfo, onMethod)), ...body);
  const plot = h("div", { class: "plot", id: "plot" }), fitNote = h("p", { class: "hint note-row", id: "fitNote" });
  const drawChart = () => {
    timelineChart(plot, state.scope, { draw: !state.drawn });
    state.drawn = true;
    const f = R.scopes[state.scope].fit;
    fill(fitNote, h("span", { html: L(`Model uczył się na całej przeszłości: <b>${nWeeks(T)}</b>. Jego linia odtwarza sprzedaż z R² <b>${F.pct(f.r2, 1)}</b> i średnim błędem tygodnia <b>${F.pct(f.mape, 1)}</b>.`,
      `The model learned from the whole past: <b>${nWeeks(T)}</b>. Its line reproduces sales with an R² of <b>${F.pct(f.r2, 1)}</b> and a mean weekly error of <b>${F.pct(f.mape, 1)}</b>.`) }), qBtn(L("Jak to policzono", "How it is calculated"), METHOD.training));
  };
  requestAnimationFrame(drawChart);
  const nChanged = changedWeeks("store").length;
  return [
    h("div", {},
      h("div", { class: "eyebrow", text: storeLine() }),
      h("h1", { id: "title", text: L(`Plan zamówień na rok ${PERIOD.plan()}`, `Order plan for the year ${PERIOD.plan()}`) }),
      bind(h("p", { class: "lead", id: "lead" }), el => { el.innerHTML = L(
        `Względem zeszłego roku zamów mniej: <b>${nProducts(sum.less.ids.length)}</b>, zamów więcej: <b>${nProducts(sum.more.ids.length)}</b>, bez zmian: <b>${nProducts(sum.same.ids.length)}</b>. W niesprzedanym zapasie zostanie o <b>${F.usd(sum.less.saving)}</b> mniej, a marża wzrośnie o <b>${F.usd(sum.more.profit)}</b>.`,
        `Compared with last year, order less: <b>${nProducts(sum.less.ids.length)}</b>, order more: <b>${nProducts(sum.more.ids.length)}</b>, no change: <b>${nProducts(sum.same.ids.length)}</b>. Unsold stock falls by <b>${F.usd(sum.less.saving)}</b> and margin grows by <b>${F.usd(sum.more.profit)}</b>.`); }),
      h("div", { class: "ribbon", id: "ribbon" },
        h("div", { class: "bar", role: "img", "aria-label": L(`Dane ${PERIOD.data()}, plan ${PERIOD.plan()}`, `Data ${PERIOD.data()}, plan ${PERIOD.plan()}`) }, h("i", { style: `width:${(100 * T / (T + H)).toFixed(2)}%` }), h("u")),
        h("div", { class: "labels" },
          h("div", {}, h("small", { text: L("Przeszłość: dane", "The past: data") }), h("b", { class: "num", text: PERIOD.data() }), h("small", { text: L(`${nWeeks(T)} sprzedaży, ${nProducts(N)}`, `${nWeeks(T)} of sales, ${nProducts(N)}`) })),
          h("div", { class: "f" }, h("small", { text: L("Przyszłość: plan", "The future: plan") }), h("b", { class: "num", text: PERIOD.plan() }), h("small", { text: L(`${nWeeks(H)}, których nie ma w danych`, `${nWeeks(H)} that are not in the data`) }))))),
    h("section", { class: "card", id: "tiles" },
      h("div", { class: "kpis" },
        kpi("dot-less", L("Zamów mniej", "Order less"), () => openList("less"), METHOD.saving,
          bind(h("div", { class: "val num", id: "lessValue" }), el => { el.textContent = F.usd(sum.less.saving); }),
          h("div", { class: "what", text: L("mniej w niesprzedanym zapasie", "less in unsold stock") }),
          bind(h("div", { class: "more" }), el => { el.innerHTML = `<b>${nProducts(sum.less.ids.length)}</b> · ${F.signed(sum.less.units, F.units)}<br>${L("ryzyko w marży", "risk in margin")}: ${F.usd(sum.less.profit)}`; })),
        kpi("dot-more", L("Zamów więcej", "Order more"), () => openList("more"), METHOD.profit,
          bind(h("div", { class: "val num", id: "moreValue" }), el => { el.textContent = F.signed(sum.more.profit, F.usd); }),
          h("div", { class: "what", text: L("dodatkowej marży", "of additional margin") }),
          bind(h("div", { class: "more" }), el => { el.innerHTML = `<b>${nProducts(sum.more.ids.length)}</b> · ${F.signed(sum.more.units, F.units)}<br>${L("więcej w zapasie", "more in stock")}: ${F.usd(-sum.more.saving)}`; })),
        kpi("dot-plan", L("Plan na rok", "Plan for the year"), INFO.plan, METHOD.planrule,
          h("div", { class: "val num", id: "planValue" }, F.int(sum.planUnits), h("small", { text: L("szt.", "units") })),
          h("div", { class: "what", text: L(`${F.signed(sum.planCmp / sum.lyUnits - 1, v => F.pct(v, 1))} do zeszłego roku`, `${F.signed(sum.planCmp / sum.lyUnits - 1, v => F.pct(v, 1))} against last year`) }),
          h("div", { class: "more", html: `<b>${nProducts(sum.all.length)}</b><br>${L("wartość w cenach półkowych", "value at shelf prices")}: ${F.bigUsd(sum.planValue)}` })),
        kpi(null, L("Trafność planu", "Plan accuracy"), INFO.accuracy, METHOD.accuracy,
          h("div", { class: "pair" },
            h("div", {}, h("b", { class: "num", id: "r2Train", text: F.pct(YEAR.train_all.r2) }), h("span", { text: L("R² uczenie", "R² training") }), h("small", { text: L("cała przeszłość", "the whole past") })),
            h("div", {}, h("b", { class: "num", id: "r2Test", text: F.pct(YEAR.test.r2) }), h("span", { text: L("R² test", "R² test") }), h("small", { text: L(`${R.model.folds.length} testów rok naprzód`, `${R.model.folds.length} tests a year ahead`) }))),
          h("div", { class: "more", html: L(`roczna ilość na produkt<br>błąd tygodnia sklepu (MAPE): <b id="mapeTrain">${F.pct(acc.train_all.mape, 1)}</b> uczenie, <b id="mapeTest">${F.pct(acc.test.mape, 1)}</b> test`,
            `yearly quantity per product<br>weekly store error (MAPE): <b id="mapeTrain">${F.pct(acc.train_all.mape, 1)}</b> training, <b id="mapeTest">${F.pct(acc.test.mape, 1)}</b> test`) }))),
      h("div", { class: "margin" },
        h("label", { for: "margin", text: L("Marża brutto sklepu", "Gross margin of the store") }),
        h("input", { type: "range", id: "margin", min: "5", max: "60", step: "1", value: String(Math.round(state.margin * 100)), oninput: e => { state.margin = +e.target.value / 100; refresh(); } }),
        bind(h("output", { class: "num", id: "marginVal", for: "margin" }), el => { el.textContent = F.pct(state.margin); }),
        qBtn(L("Jak to policzono", "How it is calculated"), METHOD.margin),
        h("span", { class: "hint", text: L("Przesuń, a kwoty przeliczą się od razu.", "Move it and the amounts update at once.") }))),
    card(L("Sprzedaż tygodniowa: przeszłość i przyszłość", "Weekly sales: the past and the future"),
      L(`Ciemna linia to sprzedaż z danych, cienka niebieska to model w tygodniach, z których się uczył. Niebieska linia na niebieskim polu to plan na kolejne ${H} tygodnie.`, `The dark line is sales from the data; the thin blue line is the model in the weeks it learned from. The blue line on the blue field is the plan for the next ${H} weeks.`),
      h("div", { class: "filters" }, scopeSelect(drawChart), helpPair(INFO.chart, METHOD.shape)),
      h("div", { class: "legend" }, legendItem("", L("sprzedaż (dane)", "sales (data)")), legendItem("fit", L("model w przeszłości", "the model in the past")), legendItem("plan", L("plan (przyszłość)", "plan (the future)")), legendItem("band", L("8 z 10 tygodni mieści się w pasie", "8 weeks in 10 fall inside the band"))),
      plot, fitNote),
    h("section", { class: "card", id: "steps" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Co zrobić teraz", "What to do now") }))),
      h("div", { class: "steps", style: "margin-top:14px;border-top:1px solid var(--line)" },
        h("div", { class: "step" }, h("span", { class: "n", text: "1" }), h("b", { text: L("Pobierz plan", "Download the plan") }), h("p", { text: L("Lista produktów z ilością na rok i na każdy tydzień.", "The list of products with the quantity for the year and for every week.") }), btn(L("Pobierz", "Download"), openDownloads, "", "download")),
        h("div", { class: "step" }, h("span", { class: "n", text: "2" }), h("b", { text: L(`Ogranicz zamówienia: ${nProducts(sum.less.ids.length)}`, `Cut the orders: ${nProducts(sum.less.ids.length)}`) }), h("p", { text: L(`Łącznie ${F.units(-sum.less.units)} mniej niż rok temu.`, `${F.units(-sum.less.units)} fewer than last year in total.`) }), btn(L("Zobacz listę", "See the list"), () => openList("less"), "", "list")),
        h("div", { class: "step" }, h("span", { class: "n", text: "3" }), h("b", { text: L(`Zwiększ zamówienia: ${nProducts(sum.more.ids.length)}`, `Raise the orders: ${nProducts(sum.more.ids.length)}`) }), h("p", { text: L(`Łącznie ${F.units(sum.more.units)} więcej niż rok temu.`, `${F.units(sum.more.units)} more than last year in total.`) }), btn(L("Zobacz listę", "See the list"), () => openList("more"), "", "list")),
        h("div", { class: "step" }, h("span", { class: "n", text: "4" }), h("b", { text: L("Sprawdź tygodnie, które wypadną inaczej", "Check the weeks that will differ") }), h("p", { text: L(`${inWeeks(nChanged)} święta i dni SNAP zmieniają plan o 1% lub więcej.`, `${inWeeks(nChanged)} holidays and SNAP days move the plan by 1% or more.`) }), btn(L("Otwórz przyszłość", "Open the future"), () => go("future"), "", "future")))),
  ];
}

/* ================================================================ view: actions */
/* The purchase list by month: totals on the page, every product in the Excel workbook. */
const capital = text => text[0].toUpperCase() + text.slice(1);
function monthsCard() {
  const ids = planIds(), rows = MONTHS.map((_, m) => ({ m, t: monthTotals(m, ids) }));
  const sum = rows.reduce((a, r) => ({ plan: a.plan + r.t.plan, last: a.last + r.t.last, cost: a.cost + r.t.costExact }), { plan: 0, last: 0, cost: 0 });
  const excel = (m, label) => btn(label, () => downloadPurchaseList(m), "quiet", "download");
  return card(L("Lista zakupów miesiąc po miesiącu", "Purchase list month by month"),
    L(`${capital(nProducts(ids.length))} z planu: ile zamówić w każdym miesiącu, a na szaro sprzedaż z tych samych tygodni rok wcześniej. W Excelu jest arkusz na każdy miesiąc.`,
      `${capital(nProducts(ids.length))} of the plan: how much to order in each month and, in grey, the units sold in the same weeks a year earlier. The Excel workbook has a sheet for every month.`),
    helpPair(INFO.months, METHOD.months),
    h("div", { class: "body flush" }, h("div", { class: "scroll-x" }, h("table", { id: "months" },
      h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Miesiąc", "Month") }), h("th", { class: "future two", text: L("Do zamówienia (szt.)", "To order (units)") }),
        h("th", { class: "two", text: L("Rok wcześniej (szt.)", "A year earlier (units)") }), h("th", { class: "two hide-s", text: L("Zmiana (szt.)", "Change (units)") }),
        h("th", { class: "two hide-s", text: L("Koszt zakupu (USD)", "Purchase cost (USD)") }), h("th", { text: L("Lista", "List") }))),
      h("tbody", {}, ...rows.map(({ m, t }) => h("tr", { "data-month": MONTHS[m].key },
        h("td", { class: "l id" }, capital(monthName(m)), h("span", { class: "dept", text: monthPeriod(m) })),
        h("td", { class: "future", text: F.int(t.plan) }), h("td", { class: "before", text: F.int(t.last) }), h("td", { class: "hide-s", text: F.signed(t.change, F.int) }),
        h("td", { class: "hide-s", text: F.int(t.cost) }), h("td", {}, excel(m, "Excel"))))),
      h("tfoot", {}, h("tr", {}, h("td", { class: "l id", text: L("Razem", "Total") }), h("td", { class: "future", text: F.int(sum.plan) }), h("td", { class: "before", text: F.int(sum.last) }),
        h("td", { class: "hide-s", text: F.signed(sum.plan - sum.last, F.int) }), h("td", { class: "hide-s", text: F.int(sum.cost / COST_UNIT) }), h("td", {})))))),
    h("div", { class: "cta" }, btn(L("Pobierz cały rok (Excel)", "Download the whole year (Excel)"), () => downloadPurchaseList(), "primary", "download"),
      h("span", { class: "hint", text: L(`${MONTHS.length} arkuszy miesięcy i podsumowanie`, `${MONTHS.length} monthly sheets and a summary`) })));
}
function viewActions() {
  const sum = summarize();
  const act = (dot, name, n, say, risk, table, ...cta) => h("section", { class: "card act" },
    h("div", { class: "body" }, h("div", { class: "tag" }, h("i", { class: dot }), name), h("div", { class: "big num", text: nProducts(n) }),
      h("p", { class: "say", html: say }), risk && h("div", { class: "risk", html: risk })),
    table, h("div", { class: "cta" }, ...cta));
  const csv = (stem, ids) => btn("CSV", () => download(fileName(stem), planHead(), planRows(ids)), "", "download");
  const deptRows = DEPTS.map(k => ({ k, s: summarize(i => inScope(i, k)), a: R.scopes[k].accuracy.test }));
  const weeks = changedWeeks("store").slice(0, 5);
  const byPattern = NAMES.patternSay.map((_, p) => summarize(i => P.pattern[i] === p).all.length);
  return [
    viewHead(L("Zalecenia", "Actions"), L(`Co zamówić inaczej niż rok temu, w roku ${PERIOD.plan()}. ${marginNote()}`, `What to order differently from last year, in the year ${PERIOD.plan()}. ${marginNote()}`)),
    h("div", { class: "grid-2" },
      act("dot-less", L("Zamów mniej", "Order less"), sum.less.ids.length,
        L(`Zamów łącznie <b>${F.units(-sum.less.units)}</b> mniej niż rok temu. W niesprzedanym zapasie zostanie o <b id="actLess">${F.usd(sum.less.saving)}</b> mniej.`,
          `Order <b>${F.units(-sum.less.units)}</b> fewer than last year in total. Unsold stock falls by <b id="actLess">${F.usd(sum.less.saving)}</b>.`),
        L(`<b>Ryzyko:</b> gdy popyt okaże się wyższy niż plan, część sprzedaży przepadnie. Oczekiwana strata marży: ${F.usd(-sum.less.profit)}.`,
          `<b>Risk:</b> if demand turns out higher than the plan, some sales are lost. Expected loss of margin: ${F.usd(-sum.less.profit)}.`),
        topProducts(sum.less.ids, "stock"), btn(L(`Wszystkie (${F.int(sum.less.ids.length)})`, `All (${F.int(sum.less.ids.length)})`), () => openList("less"), "primary", "list"), csv("zamow-mniej", sum.less.ids), helpPair(null, METHOD.saving)),
      act("dot-more", L("Zamów więcej", "Order more"), sum.more.ids.length,
        L(`Zamów łącznie <b>${F.units(sum.more.units)}</b> więcej niż rok temu. Dodatkowa marża: <b id="actMore">${F.usd(sum.more.profit)}</b>.`,
          `Order <b>${F.units(sum.more.units)}</b> more than last year in total. Additional margin: <b id="actMore">${F.usd(sum.more.profit)}</b>.`),
        L(`<b>Koszt:</b> większe zamówienia to o ${F.usd(-sum.more.saving)} więcej w niesprzedanym zapasie.`, `<b>Cost:</b> larger orders mean ${F.usd(-sum.more.saving)} more in unsold stock.`),
        topProducts(sum.more.ids, "margin"), btn(L(`Wszystkie (${F.int(sum.more.ids.length)})`, `All (${F.int(sum.more.ids.length)})`), () => openList("more"), "primary", "list"), csv("zamow-wiecej", sum.more.ids), helpPair(null, METHOD.profit))),
    h("div", { class: "grid-3" },
      act("dot-same", L("Bez zmian", "No change"), sum.same.ids.length,
        L(`Prognoza różni się od zeszłego roku o najwyżej ${F.pct(CFG.tolerance)} albo jedną sztukę. Zamów tyle, co rok temu.`, `The forecast differs from last year by at most ${F.pct(CFG.tolerance)} or one unit. Order the same as last year.`),
        null, null, btn(L("Lista", "List"), () => openList("same"), "", "list"), helpPair(null, METHOD.planrule)),
      act("dot-plan", L("Nowe w planie", "New in the plan"), sum.fresh.length,
        L(`W sprzedaży krócej niż rok. Zamów według prognozy, łącznie ${stop(F.units(sum.fresh.reduce((a, i) => a + P.plan[i], 0)))}`, `On sale for less than a year. Order by the forecast: ${F.units(sum.fresh.reduce((a, i) => a + P.plan[i], 0))} in total.`),
        null, null, btn(L("Lista", "List"), () => openList("fresh"), "", "list")),
      act("dot-same", L("Poza planem", "Not planned"), sum.out.length,
        L(`Bez sprzedaży w ostatnich ${H} tygodniach albo w ofercie krócej niż ${R.model.min_history} tygodni. Decyzję o zamówieniu podejmij osobno.`, `No sale in the last ${H} weeks, or on offer for fewer than ${R.model.min_history} weeks. Decide on these orders separately.`),
        null, null, btn(L("Lista", "List"), () => openList("out"), "", "list"))),
    monthsCard(),
    card(L("Działy", "Departments"), L("Kliknij dział, żeby zobaczyć jego produkty.", "Click a department to see its products."), helpPair(null, METHOD.accuracy),
      h("div", { class: "body flush" }, h("div", { class: "scroll-x" }, h("table", { id: "depts" },
        h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Dział", "Department") }), h("th", { class: "hide-s", text: L("Produkty w planie", "Products in the plan") }), h("th", { class: "two", text: L("Zamów mniej", "Order less") }), h("th", { class: "two", text: L("Zamów więcej", "Order more") }),
          h("th", { class: "hide-s", text: L("Zmiana (szt.)", "Change (units)") }), usdHead("Niesprzedany zapas", "Unsold stock"), usdHead("Marża", "Margin"), h("th", { class: "two hide-s", text: L("Błąd tygodnia (test)", "Weekly error (test)") }))),
        h("tbody", {}, ...deptRows.map(({ k, s: d, a }) => h("tr", { class: "click", tabindex: "0", "data-dept": k, onclick: () => openList("all", i => inScope(i, k), deptName(k)), onkeydown: e => { if (e.key === "Enter") openList("all", i => inScope(i, k), deptName(k)); } },
          h("td", { class: "l id", text: deptName(k) }), h("td", { class: "hide-s", text: F.int(d.all.length) }), h("td", { text: F.int(d.less.ids.length) }), h("td", { text: F.int(d.more.ids.length) }),
          h("td", { class: "hide-s", text: F.signed(d.less.units + d.more.units, F.int) }), h("td", { text: money(-(d.less.saving + d.more.saving)) }), h("td", { text: money(d.less.profit + d.more.profit) }),
          h("td", { class: "hide-s", text: F.pct(a.mape, 1) })))))))),
    h("div", { class: "grid-2" },
      card(L("Tygodnie, które wypadną inaczej niż rok temu", "Weeks that will differ from last year"), L("Pięć największych zmian z powodu kalendarza.", "The five largest changes due to the calendar."), helpPair(null, METHOD.calendar),
        h("div", { class: "body flush" }, h("ul", { class: "rows" }, ...weeks.map(r => h("li", {}, h("b", { text: weekRange(T + r.w) }), h("span", { class: "v", text: F.signed(r.change, v => F.pct(v, 1)) }), h("p", { text: sentence(weekChanges(r.w)) }))))),
        h("div", { class: "cta" }, btn(L("Cały rok tydzień po tygodniu", "The whole year week by week"), () => go("future"), "", "future"))),
      card(L("Jak zamawiać: cztery wzorce popytu", "How to order: four demand patterns"), null, helpPair(INFO.segments, METHOD.segments),
        h("div", { class: "body flush" }, h("ul", { class: "rows" }, ...NAMES.patternSay.map((t, p) => h("li", {}, h("b", { text: `${patternName(p)[0].toUpperCase()}${patternName(p).slice(1)}` }), h("span", { class: "v", text: nProducts(byPattern[p]) }), h("p", { text: pick(NAMES.patternDo[p]) }))))),
        h("div", { class: "cta" }, btn(L("Otwórz segmenty", "Open the segments"), () => go("segments"), "", "segments")))),
  ];
}

/* ================================================================ view: the future */
function viewFuture() {
  const plot = h("div", { class: "plot", id: "yearPlot" }), legend = h("div", { class: "legend" });
  const draw = () => {
    fill(legend, ...[legendItem("plan", L("plan", "plan")), legendItem("ghost", L("te same tygodnie rok temu", "the same weeks last year")), legendItem("band", L("8 z 10 tygodni", "8 weeks in 10")),
      state.parts && legendItem("thin", L("rok temu na nowym kalendarzu", "last year on the new calendar")), state.parts && legendItem("thin2", L("model", "model")), state.parts && legendItem("thin3", L("typowy rok", "typical year"))].filter(Boolean));
    yearChart(plot, state.scope, state.parts);
  };
  requestAnimationFrame(draw);
  const weeks = changedWeeks("store"), shown = state.weeksAll ? weeks : weeks.slice(0, 8);
  const moves = R.calendar.moves.filter(m => m.shift);
  const snap = ["store", ...DEPTS].map(k => [k, R.scopes[k].effects ? R.scopes[k].effects.snap_week : null]).filter(r => r[1] != null).sort((a, b) => b[1] - a[1]);
  const top = Math.max(...snap.map(r => r[1]), 0.01);
  return [
    viewHead(L("Przyszłość tydzień po tygodniu", "The future week by week"),
      L(`Rok ${PERIOD.plan()} tydzień po tygodniu: średnia zeszłego roku na nowym kalendarzu, typowego roku i prognozy modelu. Ile sprzeda się w całym roku, wyznacza model.`,
        `The year ${PERIOD.plan()} week by week: the average of last year on the new calendar, the typical year and the model's forecast. How much sells in the whole year is set by the model.`)),
    card(L("Rok planu i te same tygodnie rok temu", "The plan year and the same weeks last year"), L("Przerywana linia to zeszły rok. Niebieska to plan.", "The dashed line is last year. The blue line is the plan."),
      h("div", { class: "filters" }, scopeSelect(draw),
        h("button", { class: "btn", id: "parts", "aria-pressed": String(state.parts), onclick: e => { state.parts = !state.parts; e.currentTarget.setAttribute("aria-pressed", String(state.parts)); e.currentTarget.lastChild.textContent = state.parts ? L("Ukryj składniki", "Hide the parts") : L("Pokaż składniki", "Show the parts"); draw(); } },
          h("span", { text: state.parts ? L("Ukryj składniki", "Hide the parts") : L("Pokaż składniki", "Show the parts") })),
        helpPair(INFO.future, METHOD.shape)),
      legend, plot,
      h("p", { class: "hint", style: "padding:0 20px 16px", text: L("Pod osią: kropka oznacza tydzień ze świętem lub wydarzeniem, trójkąt oznacza tydzień, w którym nowy kalendarz zmienia plan o 1% lub więcej (w górę albo w dół).", "Under the axis: a dot marks a week with a holiday or an event; a triangle marks a week in which the new calendar moves the plan by 1% or more (up or down).") })),
    card(L("Co zmienia nowy kalendarz", "What the new calendar changes"),
      L(`${inWeeks(weeks.length)} plan sklepu różni się od tego samego tygodnia rok temu o 1% lub więcej tylko dlatego, że święta i dni SNAP wypadają inaczej.`, `${inWeeks(weeks.length)} the store's plan differs from the same week last year by 1% or more only because holidays and SNAP days fall differently.`),
      helpPair(null, METHOD.calendar),
      h("div", { class: "body flush" }, innerWidth < 640
        ? h("ul", { class: "rows", id: "weeks" }, ...shown.map(r => h("li", {}, h("b", { text: weekRange(T + r.w) }), h("span", { class: "v", text: F.signed(r.change, v => F.pct(v, 1)) }), h("p", { text: sentence(weekChanges(r.w)) }))))
        : h("div", { class: "scroll-x" }, h("table", { id: "weeks" },
          h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Tydzień", "Week") }), h("th", { text: L("Zmiana kalendarza", "Calendar change") }), h("th", { class: "future", text: L("Plan (szt.)", "Plan (units)") }), h("th", { text: L("Rok temu (szt.)", "Last year (units)") }), h("th", { class: "l", text: L("Dlaczego", "Why") }))),
          h("tbody", {}, ...shown.map(r => h("tr", {}, h("td", { class: "l id", text: weekRange(T + r.w) }), h("td", { text: F.signed(r.change, v => F.pct(v, 1)) }), h("td", { class: "future", text: F.int(STORE.plan[r.w]) }), h("td", { text: F.int(STORE.last_year[r.w]) }),
            h("td", { class: "l", style: "white-space:normal;min-width:260px", text: sentence(weekChanges(r.w)) }))))))),
      h("div", { class: "more-row" },
        weeks.length > 8 ? btn(state.weeksAll ? L("Pokaż 8 największych", "Show the 8 largest") : L(`Pokaż wszystkie (${weeks.length})`, `Show all (${weeks.length})`), () => { state.weeksAll = !state.weeksAll; render(); }) : null,
        btn(L("Kalendarz roku (CSV)", "Calendar of the year (CSV)"), () => download(fileName("kalendarz"), calendarHead(), calendarRows()), "", "download"))),
    h("div", { class: "grid-2" },
      card(L("Święta w innym tygodniu niż rok temu", "Holidays in another week than last year"), L("Tygodnie liczone od początku roku planu.", "Weeks counted from the start of the plan year."), null,
        h("div", { class: "body flush" }, h("div", { class: "scroll-x" }, h("table", { id: "moves" },
          h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Wydarzenie", "Event") }), h("th", { class: "hide-s", text: L("Rok temu", "Last year") }), h("th", { class: "future", text: L("W roku planu", "In the plan year") }), h("th", { text: L("Przesunięcie", "Shift") }))),
          h("tbody", {}, ...moves.map(m => h("tr", {}, h("td", { class: "l id", style: "white-space:normal", text: eventName(m.name)[0].toUpperCase() + eventName(m.name).slice(1) }), h("td", { class: "hide-s", text: dNum(iso(m.previous_date)) }), h("td", { class: "future", text: dNum(iso(m.date)) }),
            h("td", { text: `${m.shift > 0 ? "+" : MINUS}${nWeeks(Math.abs(m.shift))}` })))))))),
      card(L("Dni SNAP: początek miesiąca sprzedaje więcej", "SNAP days: the start of the month sells more"),
        L("O tyle więcej sprzedaje tydzień w całości objęty wypłatami SNAP niż tydzień bez wypłat.", "A week fully covered by SNAP benefit days sells this much more than a week without them."), helpPair(INFO.snap, METHOD.calendar),
        h("div", { class: "body", id: "snap" }, ...snap.map(([k, v]) => h("div", { class: "meter" }, h("span", { text: scopeName(k) }), h("div", { class: "track" }, h("i", { style: `width:${Math.max(0, 100 * v / top).toFixed(1)}%` })), h("span", { text: F.signed(v, x => F.pct(x, 0)) }))),
          h("p", { class: "sub", style: "margin-top:16px", text: L("SNAP to amerykański program pomocy żywnościowej. W danych tego sklepu wypłaty przypadają na pierwszych 10 dni każdego miesiąca, a co roku te dni wypadają w innych tygodniach.", "SNAP is the US food assistance programme. In this store's data the benefits arrive in the first 10 days of every month, and every year these days fall in other weeks.") }),
          h("div", { class: "advice", style: "margin-top:14px", html: L("<b>Zalecenie.</b> Dostawy żywności planuj tak, żeby półki były pełne w pierwszych dniach miesiąca.", "<b>Advice.</b> Time the food deliveries so that the shelves are full in the first days of the month.") })))),
  ];
}

/* ================================================================ view: segments */
function viewSegments() {
  const cells = R.segments.cells, find = (a, p) => cells.find(c => c.abc === a && c.pattern === p);
  if (!state.cell || !find(...state.cell)) { const big = cells.reduce((x, c) => (c.revenue_share > x.revenue_share ? c : x)); state.cell = [big.abc, big.pattern]; }
  const [ca, cp] = state.cell, cell = find(ca, cp);
  const inCell = i => P.abc[i] === ca && P.pattern[i] === cp, sum = summarize(inCell);
  const matrix = h("div", { class: "matrix", id: "matrix" }, h("div"),
    ...NAMES.patternSay.map((_, p) => h("div", { class: "col" }, h("b", { text: patternName(p) }), h("span", { text: [L("co tydzień, podobne ilości", "every week, similar quantities"), L("co tydzień, ilości się wahają", "every week, quantities swing"), L("z przerwami, podobne ilości", "with gaps, similar quantities"), L("z przerwami, ilości skaczą", "with gaps, quantities jump")][p] }))),
    ...ABC.flatMap((a, k) => [h("div", { class: "rowh" }, h("b", { text: a }), h("span", { text: pick(NAMES.abc[k]) })),
      ...NAMES.patternSay.map((_, p) => {
        const c = find(k, p);
        if (!c) return h("div", { class: "cell none" });
        const w = Math.round(Math.sqrt(c.revenue_share) * 88);
        return h("button", { class: "cell" + (w > 52 ? " dark" : ""), style: `--w:${w}`, "aria-pressed": String(k === ca && p === cp), "data-cell": `${k}-${p}`, onclick: () => { state.cell = [k, p]; render(); } },
          h("b", { class: "num", text: F.int(c.n) }), h("span", { text: L(`${F.pct(c.revenue_share, c.revenue_share < 0.1 ? 1 : 0)} przychodu`, `${F.pct(c.revenue_share, c.revenue_share < 0.1 ? 1 : 0)} of revenue`) }));
      })]));
  return [
    viewHead(L("Segmenty produktów", "Product segments"), L("Każdy produkt ma klasę wartości (A, B, C) i wzorzec popytu. Razem mówią, ile uwagi mu poświęcić i jak go zamawiać.", "Every product has a value class (A, B, C) and a demand pattern. Together they say how much attention it needs and how to order it.")),
    card(L("Klasa wartości i wzorzec popytu", "Value class and demand pattern"), L("Liczba produktów w planie i ich udział w przychodzie ostatnich 52 tygodni. Kliknij pole.", "The number of products in the plan and their share of the revenue of the last 52 weeks. Click a field."),
      helpPair(INFO.segments, METHOD.segments), h("div", { class: "body flush", style: "padding-top:14px" }, matrix)),
    h("section", { class: "card", id: "cell" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: `${ABC[ca]} · ${patternName(cp)}: ${nProducts(cell.n)}` }),
        h("p", { class: "sub", text: L(`${pick(NAMES.abc[ca])[0].toUpperCase()}${pick(NAMES.abc[ca]).slice(1)} w przychodzie (${F.pct(cell.revenue_share, 1)}). Popyt ${patternName(cp)}: ${pick(NAMES.patternSay[cp])}.`,
          `${pick(NAMES.abc[ca])[0].toUpperCase()}${pick(NAMES.abc[ca]).slice(1)} in revenue (${F.pct(cell.revenue_share, 1)}). Demand is ${patternName(cp)}: it ${pick(NAMES.patternSay[cp])}.`) })),
        helpPair(null, METHOD.segments)),
      h("div", { class: "body" },
        h("div", { class: "advice", html: `<b>${L("Jak zamawiać", "How to order")}.</b> ${pick(NAMES.patternDo[cp])} ${pick(NAMES.abcDo[ca])}` }),
        h("div", { style: "height:16px" }),
        facts([
          [L("Zamów mniej", "Order less"), nProducts(sum.less.ids.length), L(`${F.usd(sum.less.saving)} mniej w niesprzedanym zapasie`, `${F.usd(sum.less.saving)} less in unsold stock`)],
          [L("Zamów więcej", "Order more"), nProducts(sum.more.ids.length), L(`${F.usd(sum.more.profit)} dodatkowej marży`, `${F.usd(sum.more.profit)} of additional margin`)],
          [L("Bez zmian", "No change"), nProducts(sum.same.ids.length), sum.fresh.length ? L(`nowe w planie: ${sum.fresh.length}`, `new in the plan: ${sum.fresh.length}`) : null],
          [L("Plan na rok", "Plan for the year"), F.units(sum.planUnits), L(`${F.signed(sum.planCmp / sum.lyUnits - 1, v => F.pct(v, 1))} do zeszłego roku`, `${F.signed(sum.planCmp / sum.lyUnits - 1, v => F.pct(v, 1))} against last year`)],
          cell.test && [L("Błąd rocznej prognozy (test)", "Error of the yearly forecast (test)"), F.pct(cell.test.model_wape, 0), L(`zamawianie jak rok temu: ${F.pct(cell.test.last_year_wape, 0)}`, `ordering as last year: ${F.pct(cell.test.last_year_wape, 0)}`)],
        ])),
      h("div", { class: "more-row" }, btn(L("Lista produktów", "List of products"), () => openList("all", inCell, segmentName(ca, cp)), "primary", "list"),
        btn("CSV", () => download(fileName(`segment-${ABC[ca]}-${R.segments.patterns[cp]}`), planHead(), planRows(sum.all)), "", "download"), h("span", { class: "hint", text: marginNote() }))),
  ];
}

/* ================================================================ view: products */
const COLS = [
  ["id", () => L("Produkt", "Product"), "l"], [null, () => L("Zalecenie", "Advice"), "l hide-s"], [null, () => L("Segment", "Segment"), "l hide-s"],
  ["ly", () => L("Rok temu", "Last year"), "hide-s"], ["plan", () => L("Plan", "Plan"), "future"], ["change", () => L("Zmiana (szt.)", "Change (units)")], ["pct", () => "%", "hide-s"],
  [null, () => L("Widełki 80%", "80% range"), "hide-s"], ["stock", () => L("Niesprzedany zapas (USD)", "Unsold stock (USD)"), "two hide-s"], ["margin", () => L("Marża (USD)", "Margin (USD)"), "two hide-s"],
];
function filteredRows() {
  const q = state.q.trim().toLowerCase();
  const rows = [];
  for (let i = 0; i < N; i++) {
    if (state.dept >= 0 && P.dept[i] !== state.dept) continue;
    if (state.abc >= 0 && P.abc[i] !== state.abc) continue;
    if (state.pattern >= 0 && P.pattern[i] !== state.pattern) continue;
    if (q && !P.id[i].toLowerCase().includes(q)) continue;
    const r = productRow(i);
    if (state.dir === "less" && !(r.status === 0 && r.dir < 0)) continue;
    if (state.dir === "more" && !(r.status === 0 && r.dir > 0)) continue;
    if (state.dir === "same" && !(r.status === 0 && r.dir === 0)) continue;
    if (state.dir === "fresh" && r.status !== 1) continue;
    if (state.dir === "out" && r.status !== 2) continue;
    rows.push(r);
  }
  const k = state.sort, sign = state.desc ? -1 : 1;
  const val = r => (k === "id" ? r.id : r[k] == null ? -Infinity : k === "value" ? r.value : r[k]);
  rows.sort((a, b) => { const x = val(a), y = val(b); return x < y ? -sign : x > y ? sign : a.i - b.i; });
  return rows;
}
function viewProducts() {
  const table = h("table", { id: "table" }), more = h("div", { class: "more-row", id: "moreRow" });
  const paint = () => {
    const rows = filteredRows(), ref = Math.max(1, ...rows.slice(0, state.shown).map(r => Math.abs(r.change || 0)));
    fill(table, 
      h("thead", {}, h("tr", {}, ...COLS.map(([key, label, cls]) => h("th", { class: cls || null }, key
        ? h("button", { "aria-sort": state.sort === key ? (state.desc ? "descending" : "ascending") : null, "data-sort": key, onclick: () => { state.desc = state.sort === key ? !state.desc : key !== "id"; state.sort = key; state.shown = 25; paint(); } }, label(), state.sort === key ? icon(state.desc ? "down" : "up", 13) : null)
        : label())))),
      h("tbody", {}, ...rows.slice(0, state.shown).map(r => h("tr", { class: "click", tabindex: "0", "data-id": r.id, onclick: () => openProduct(r.i), onkeydown: e => { if (e.key === "Enter") openProduct(r.i); } },
        h("td", { class: "l id" }, r.id, h("span", { class: "dept", text: deptName(DEPTS[r.dept]) }), h("br", { class: "only-s" }), h("span", { class: "only-s" }, dirChip(r))),
        h("td", { class: "l hide-s" }, dirChip(r)), h("td", { class: "l hide-s", text: segmentName(r.abc, r.pattern) }),
        h("td", { class: "hide-s", text: r.status === 2 ? DASH : F.int(r.ly) }), h("td", { class: "future", text: r.status === 2 ? DASH : F.int(r.plan) }),
        h("td", {}, r.change == null ? DASH : h("span", { class: "delta" }, F.signed(r.change, F.int), deltaBar(r.change, ref))),
        h("td", { class: "hide-s", text: r.pct == null ? DASH : F.signed(r.pct, v => F.pct(v, 0)) }), h("td", { class: "hide-s", text: r.status === 2 ? DASH : `${F.int(r.low)}${DASH}${F.int(r.high)}` }),
        h("td", { class: "hide-s", text: money(r.stock) }), h("td", { class: "hide-s", text: money(r.margin) })))));
    if (!rows.length) table.append(h("tbody", {}, h("tr", {}, h("td", { colspan: String(COLS.length), class: "empty", text: L("Żaden produkt nie pasuje do filtrów. Zmień wyszukiwanie albo wyczyść filtry.", "No product matches the filters. Change the search or clear the filters.") }))));
    fill(more, h("span", { class: "hint", id: "count", text: L(`Pokazano ${F.int(Math.min(state.shown, rows.length))} z ${F.int(rows.length)}`, `Showing ${F.int(Math.min(state.shown, rows.length))} of ${F.int(rows.length)}`) }),
      rows.length > state.shown ? btn(L("Pokaż więcej", "Show more"), () => { state.shown += 50; paint(); }) : null,
      btn(L("Pobierz te produkty (CSV)", "Download these products (CSV)"), () => download(fileName("produkty"), planHead(), planRows(filteredRows().map(r => r.i))), "", "download"));
  };
  const sel = (id, label, value, options, set) => h("select", { id, "aria-label": label, onchange: e => { set(e.target.value); state.shown = 25; paint(); } }, ...options.map(([v, t]) => h("option", { value: String(v), selected: String(v) === String(value), text: t })));
  paint();
  return [
    viewHead(L("Produkty", "Products"), L("Każdy produkt z planem na rok. Kliknij wiersz, żeby zobaczyć jego historię, plan i zalecenie.", "Every product with its plan for the year. Click a row to see its history, plan and advice.")),
    h("section", { class: "card" },
      h("header", {}, h("div", { class: "t filters" },
        h("input", { type: "search", id: "search", value: state.q, placeholder: L("Szukaj produktu", "Search a product"), "aria-label": L("Szukaj produktu", "Search a product"), oninput: e => { state.q = e.target.value; state.shown = 25; paint(); } }),
        sel("fDir", L("Zalecenie", "Advice"), state.dir, [["all", L("Wszystkie zalecenia", "All advice")], ["less", L("Zamów mniej", "Order less")], ["more", L("Zamów więcej", "Order more")], ["same", L("Bez zmian", "No change")], ["fresh", L("Nowe w planie", "New in the plan")], ["out", L("Poza planem", "Not planned")]], v => { state.dir = v; }),
        sel("fDept", L("Dział", "Department"), state.dept, [[-1, L("Wszystkie działy", "All departments")], ...DEPTS.map((k, j) => [j, deptName(k)])], v => { state.dept = +v; }),
        sel("fAbc", L("Klasa", "Class"), state.abc, [[-1, L("Wszystkie klasy", "All classes")], ...ABC.map((a, k) => [k, `${a} (${pick(NAMES.abc[k])})`])], v => { state.abc = +v; }),
        sel("fPattern", L("Wzorzec popytu", "Demand pattern"), state.pattern, [[-1, L("Wszystkie wzorce", "All patterns")], ...NAMES.patternSay.map((_, p) => [p, patternName(p)])], v => { state.pattern = +v; })),
        helpPair(null, METHOD.planrule)),
      h("div", { class: "body flush", style: "padding-top:14px" }, h("div", { class: "scroll-x" }, table)), more),
  ];
}

/* ================================================================ view: accuracy and method */
function viewMethod() {
  const acc = STORE.accuracy, cmp = YEAR.comparable;
  const fitPlot = h("div", { class: "plot", id: "fitPlot" }), backPlot = h("div", { class: "plot", id: "backPlot" }), fitFacts = h("div", { class: "body", id: "fitFacts" });
  const draw = () => {
    timelineChart(fitPlot, state.scope, { pastOnly: true });
    backtestChart(backPlot, state.scope);
    const f = R.scopes[state.scope].fit, a = R.scopes[state.scope].accuracy;
    fill(fitFacts, facts([
      [L("R² dopasowania", "R² of the fit"), F.pct(f.r2, 1), L("tydzień naprzód, cała przeszłość", "one week ahead, the whole past")],
      [L("Średni błąd tygodnia", "Mean weekly error"), F.pct(f.mape, 1), L(`rok naprzód: uczenie ${F.pct(a.train_all.mape, 1)}, test ${F.pct(a.test.mape, 1)}`, `a year ahead: training ${F.pct(a.train_all.mape, 1)}, test ${F.pct(a.test.mape, 1)}`)],
      [L("Tygodnie uczenia", "Weeks of training"), F.int(TRAIN.weeks), L(`cała przeszłość; linia modelu od ${TRAIN.first_origin + 1}. tygodnia`, `the whole past; the model's line from week ${TRAIN.first_origin + 1}`)],
      [L("Przykłady uczące", "Training examples"), F.int(TRAIN.rows), L("produkt, tydzień startu, tygodnie naprzód", "product, start week, weeks ahead")],
    ]));
    for (const id of ["scope", "scopeTest"]) if ($(id)) $(id).value = state.scope;
  };
  requestAnimationFrame(draw);
  const step = (n, title, text, fn) => h("div", { class: "step" }, h("span", { class: "n", text: String(n) }), h("b", { text: title }), h("p", { text }), h("div", { style: "margin-top:auto;padding-top:6px" }, qBtn(L("Jak to policzono", "How it is calculated"), fn)));
  const dash = DASH;
  const jump = (id, label) => h("button", { class: "chip-link", "data-jump": id, onclick: () => $(id).scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }), text: label });
  return [
    viewHead(L("Trafność i metoda", "Accuracy and method"),
      L(`Model uczył się na całej przeszłości: ${nWeeks(T)} sprzedaży. Plan sprawdzono na ${R.model.folds.length} minionych latach; za każdym razem model nie znał roku, który przewidywał.`,
        `The model learned from the whole past: ${nWeeks(T)} of sales. The plan was checked on ${R.model.folds.length} past years; each time the model did not know the year it was predicting.`)),
    h("nav", { class: "jumps", id: "jumps", "aria-label": L("Na tej stronie", "On this page") },
      jump("accuracy", L("Sprawdzian", "Back-test")), jump("learn", L("Uczenie", "Training")), jump("test", L("Test", "Test")), jump("numbers", L("Liczby", "Numbers")),
      jump("how", L("Jak powstaje plan", "How the plan is made")), jump("model", L("Model i równania", "Model and equations")), jump("glossary", L("Słownik miar", "Measures explained")), jump("literature", L("Literatura", "Literature"))),
    h("section", { class: "card", id: "accuracy" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Sprawdzian na przeszłości", "The back-test") }),
        h("p", { class: "sub", text: L("Roczna ilość na produkt to decyzja planu, miesięczna to lista zakupów; tygodniowa i roczna sprzedaż sklepu pokazują, jak trafia całość.", "The yearly quantity per product is the decision the plan makes and the monthly one is the purchase list; the weekly and yearly sales of the store show how the whole fits.") })),
        helpPair(INFO.accuracy, METHOD.accuracy)),
      h("div", { class: "body" }, facts([
        [L("R² rocznej ilości na produkt (test)", "R² of the yearly quantity per product (test)"), F.pct(YEAR.test.r2, 1), L(`uczenie ${F.pct(YEAR.train_all.r2, 1)} · zamawianie jak rok temu ${F.pct(cmp.last_year_r2, 1)}`, `training ${F.pct(YEAR.train_all.r2, 1)} · ordering as last year ${F.pct(cmp.last_year_r2, 1)}`)],
        [L("Błąd rocznej ilości na produkt (test)", "Error of the yearly quantity per product (test)"), F.pct(YEAR.test.wape, 1), L(`uczenie ${F.pct(YEAR.train_all.wape, 1)} · jak rok temu ${F.pct(cmp.last_year_wape, 1)}`, `training ${F.pct(YEAR.train_all.wape, 1)} · as last year ${F.pct(cmp.last_year_wape, 1)}`)],
        [L("R² miesięcznej ilości na produkt (test)", "R² of the monthly quantity per product (test)"), F.pct(MONTHLY.test.r2, 1), L(`uczenie ${F.pct(MONTHLY.train_all.r2, 1)} · te same miesiące rok temu ${F.pct(MONTHLY.comparable.last_year_r2, 1)}`, `training ${F.pct(MONTHLY.train_all.r2, 1)} · the same months last year ${F.pct(MONTHLY.comparable.last_year_r2, 1)}`)],
        [L("R² tygodni sklepu (test)", "R² of the store's weeks (test)"), F.pct(acc.test.r2, 1), L(`uczenie ${F.pct(acc.train_all.r2, 1)} · granica sezonu i kalendarza ${F.pct(LINES.hindsight.r2, 1)}`, `training ${F.pct(acc.train_all.r2, 1)} · limit of season and calendar ${F.pct(LINES.hindsight.r2, 1)}`)],
        [L("Błąd tygodnia sklepu (test)", "Weekly error of the store (test)"), F.pct(acc.test.mape, 1), L(`uczenie ${F.pct(acc.train_all.mape, 1)} · testy od ${F.pct(acc.test.mape_range[0], 1)} do ${F.pct(acc.test.mape_range[1], 1)}`, `training ${F.pct(acc.train_all.mape, 1)} · tests from ${F.pct(acc.test.mape_range[0], 1)} to ${F.pct(acc.test.mape_range[1], 1)}`)],
        [L("Błąd rocznej sprzedaży sklepu (test)", "Error of the yearly store sales (test)"), F.pct(acc.test.year_error, 1), L(`uczenie ${F.pct(acc.train_all.year_error, 1)} · testy od ${F.pct(acc.test.year_error_range[0], 1)} do ${F.pct(acc.test.year_error_range[1], 1)}`, `training ${F.pct(acc.train_all.year_error, 1)} · tests from ${F.pct(acc.test.year_error_range[0], 1)} to ${F.pct(acc.test.year_error_range[1], 1)}`)],
      ]))),
    h("section", { class: "card", id: "learn" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Uczenie: model i sprzedaż w całej przeszłości", "Training: the model and sales over the whole past") }),
        h("p", { class: "sub", text: L(`Model uczył się na wszystkich ${F.int(T)} tygodniach. Ciemna linia to sprzedaż, niebieska to model: jego prognoza na następny tydzień.`, `The model learned from all ${F.int(T)} weeks. The dark line is sales; the blue line is the model: its forecast for the next week.`) })),
        h("div", { class: "filters" }, scopeSelect(draw), helpPair(INFO.fit, METHOD.training))),
      h("div", { class: "legend" }, legendItem("", L("sprzedaż", "sales")), legendItem("fit", L("model (dopasowanie)", "the model (fit)")), legendItem("leadin", L(`pierwsze ${TRAIN.first_origin} tygodni: historia, od której model zaczyna`, `the first ${TRAIN.first_origin} weeks: the history the model starts from`))),
      fitPlot, fitFacts),
    h("section", { class: "card", id: "test" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Test: prognoza sprzed roku i to, co się sprzedało", "Test: the forecast a year ahead and what was sold") }),
        h("p", { class: "sub", text: L(`Ostatnie ${STORE.backtest.length} ${word.year(STORE.backtest.length)} danych. Niebieska linia to prognoza zrobiona rok wcześniej modelem, który nie znał tego roku; ciemna to sprzedaż tych samych produktów.`, `The last ${STORE.backtest.length} ${word.year(STORE.backtest.length)} of the data. The blue line is the forecast made a year earlier by a model that did not know that year; the dark line is the sales of the same products.`) })),
        h("div", { class: "filters" }, scopeSelect(draw, "scopeTest"), helpPair(INFO.test, METHOD.accuracy))),
      h("div", { class: "legend" }, legendItem("", L("sprzedaż", "sales")), legendItem("plan", L("prognoza sprzed roku", "forecast a year ahead")), legendItem("edge", L("dzień nowej prognozy", "the day of a new forecast"))), backPlot),
    h("div", { class: "grid-2", id: "numbers" },
      card(L("Trafność w liczbach", "Accuracy in numbers"), L("Uczenie: cała przeszłość. Test: lata, których model nie znał.", "Training: the whole past. Test: years the model did not know."), helpPair(null, METHOD.accuracy),
        h("div", { class: "body flush" }, h("div", { class: "scroll-x" }, h("table", { id: "accTable" },
          h("thead", {}, h("tr", {}, h("th", { class: "l", text: L("Miara", "Measure") }), h("th", { text: L("Uczenie", "Training") }), h("th", { text: L("Test", "Test") }), h("th", { text: L("Jak rok temu", "As last year") }))),
          h("tbody", {}, ...[
            [L("R², roczna ilość na produkt", "R², yearly quantity per product"), F.pct(YEAR.train_all.r2, 1), F.pct(YEAR.test.r2, 1), dash],
            [L("R², produkty z pełnym rokiem historii", "R², products with a full year of history"), dash, F.pct(cmp.model_r2, 1), F.pct(cmp.last_year_r2, 1)],
            [L("Błąd ważony, roczna ilość na produkt", "Weighted error, yearly quantity per product"), F.pct(YEAR.train_all.wape, 1), F.pct(YEAR.test.wape, 1), dash],
            [L("Błąd ważony, produkty z pełnym rokiem", "Weighted error, products with a full year"), dash, F.pct(cmp.model_wape, 1), F.pct(cmp.last_year_wape, 1)],
            [L("R², miesięczna ilość na produkt", "R², monthly quantity per product"), F.pct(MONTHLY.train_all.r2, 1), F.pct(MONTHLY.test.r2, 1), dash],
            [L("R², miesiące, produkty z pełnym rokiem historii", "R², months, products with a full year of history"), dash, F.pct(MONTHLY.comparable.model_r2, 1), F.pct(MONTHLY.comparable.last_year_r2, 1)],
            [L("R², tygodnie sklepu w obrębie roku", "R², the store's weeks within a year"), F.pct(acc.train_all.r2, 1), F.pct(acc.test.r2, 1), dash],
            [L("Średni błąd tygodnia sklepu", "Mean weekly error of the store"), F.pct(acc.train_all.mape, 1), F.pct(acc.test.mape, 1), dash],
            [L("Błąd rocznej sprzedaży sklepu", "Error of the yearly store sales"), F.pct(acc.train_all.year_error, 1), F.pct(acc.test.year_error, 1), dash],
          ].map(r => h("tr", {}, h("td", { class: "l", style: "white-space:normal", text: r[0] }), h("td", { text: r[1] }), h("td", { text: r[2] }), h("td", { text: r[3] })))))))),
      card(L("Czy pieniądze się sprawdzają", "Does the money hold up"), L(`Kwoty oczekiwane i rzeczywiste w ${F.int(CHECK.folds_checked)} ostatnich testach.`, `Expected and realised amounts in the last ${F.int(CHECK.folds_checked)} tests.`), helpPair(INFO.money, METHOD.money),
        h("div", { class: "body flush" }, h("ul", { class: "rows", id: "moneyCheck" },
          h("li", {}, h("b", { text: L("Mniej niesprzedanego zapasu", "Less unsold stock") }), h("span", { class: "v", text: F.pct(CHECK.less_saving_ratio) }), h("p", { text: L("tyle oczekiwanej kwoty zrealizowało się przy mniejszych zamówieniach", "of the expected amount was realised on smaller orders") })),
          h("li", {}, h("b", { text: L("Dodatkowa marża", "Additional margin") }), h("span", { class: "v", text: F.pct(CHECK.more_profit_ratio) }), h("p", { text: L("tyle oczekiwanej kwoty zrealizowało się przy większych zamówieniach", "of the expected amount was realised on larger orders") })),
          h("li", {}, h("b", { text: L("Niesprzedany zapas w sztukach", "Unsold stock in units") }), h("span", { class: "v", text: F.signed(-CHECK.excess_cut, v => F.pct(v)) }), h("p", { text: L("zmiana względem zamawiania jak rok temu, wszystkie testy", "change against ordering as last year, all tests") })),
          h("li", {}, h("b", { text: L("Utracona sprzedaż w sztukach", "Lost sales in units") }), h("span", { class: "v", text: F.signed(-CHECK.missed_cut, v => F.pct(v)) }), h("p", { text: L("zmiana względem zamawiania jak rok temu, wszystkie testy", "change against ordering as last year, all tests") })))))),
    h("section", { class: "card", id: "how" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Jak powstaje plan", "How the plan is made") }))),
      h("div", { class: "steps", style: "margin-top:14px;border-top:1px solid var(--line)" },
        step(1, L("Dane", "Data"), L(`${nWeeks(T)} sprzedaży: ${nProducts(N)}, ceny, święta i dni SNAP.`, `${nWeeks(T)} of sales: ${nProducts(N)}, prices, holidays and SNAP days.`), METHOD.data),
        step(2, L("Model", "Model"), L(`${F.int(SPEC.trees)} drzew wzmacnianych gradientowo uczy się na wszystkich produktach i całej przeszłości; przewiduje każdy z ${H} tygodni.`, `${F.int(SPEC.trees)} gradient-boosted trees learn from all products and the whole past; they predict each of the ${H} weeks.`), METHOD.model),
        step(3, L("Kształt roku", "Shape of the year"), L("Średnia trzech prognoz tygodni: zeszły rok na nowym kalendarzu, typowy rok i model.", "The average of three forecasts of the weeks: last year on the new calendar, the typical year and the model."), METHOD.shape),
        step(4, L("Plan i pieniądze", "Plan and money"), L("Ilość na rok, widełki i efekt w pieniądzach przy Twojej marży.", "The yearly quantity, the range and the effect in money at your margin."), METHOD.saving))),
    h("section", { class: "card", id: "model" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Model i równania", "The model and its equations") }),
        h("p", { class: "sub", text: L("Jaki to model, na czym się uczył i co dokładnie liczy: osiem kroków od danych do pieniędzy.", "Which model it is, what it learned from and what exactly it computes: eight steps from the data to the money.") })),
        helpPair(null, METHOD.model)),
      h("div", { class: "body", id: "modelFacts" }, modelFacts()),
      h("div", { class: "body prose", id: "trainingText" }, ...trainingText()),
      h("div", { class: "eqs", id: "equations" }, ...EQ_ORDER.map((k, j) => equation(k, j + 1)))),
    h("section", { class: "card", id: "glossary" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Słownik miar", "The measures, explained") }),
        h("p", { class: "sub", text: L("Co znaczy każda liczba na tej stronie, jak się ją liczy i ile wynosi tutaj.", "What every number on this page means, how it is computed and what it is here.") })),
        helpPair(null, METHOD.accuracy)),
      glossary()),
    h("section", { class: "card", id: "literature" },
      h("header", {}, h("div", { class: "t" }, h("h2", { text: L("Literatura", "Literature") }), h("p", { class: "sub", text: L("Publikacje, na których opiera się metoda.", "The publications the method rests on.") }))),
      h("div", { class: "body", id: "drBodyLike" }, h("ol", { class: "refs", id: "bibliography", style: "display:grid;gap:8px" }, ...Object.keys(REFS).filter(k => !(k in SOURCE_APPLIES) || SOURCE_APPLIES[k]).map(k => h("li", { style: "font-size:13px;line-height:1.5;color:var(--ink-2)" }, REFS[k][0], REFS[k][1] ? [" ", h("a", { href: REFS[k][1], target: "_blank", rel: "noopener", text: L("otwórz", "open") })] : null))))),
  ];
}

/* ================================================================ shell and routing */
const NAV = [
  ["plan", () => L("Plan", "Plan"), () => L("Plan", "Plan")],
  ["actions", () => L("Zalecenia", "Actions"), () => L("Zalecenia", "Actions")],
  ["future", () => L("Przyszłość", "The future"), () => L("Przyszłość", "Future")],
  ["segments", () => L("Segmenty", "Segments"), () => L("Segmenty", "Segments")],
  ["products", () => L("Produkty", "Products"), () => L("Produkty", "Products")],
  ["method", () => L("Trafność i metoda", "Accuracy and method"), () => L("Metoda", "Method")],
];
const VIEW = { plan: viewPlan, actions: viewActions, future: viewFuture, segments: viewSegments, products: viewProducts, method: viewMethod };
function store(key, value) { try { if (value === undefined) return localStorage.getItem("magazyn." + key); localStorage.setItem("magazyn." + key, value); } catch (e) { /* storage is a convenience only */ } return null; }
function renderShell() {
  document.documentElement.lang = state.lang;
  document.documentElement.dataset.theme = state.theme;
  document.title = L(`Magazyn: plan zamówień, Walmart ${R.meta.store}`, `Magazyn: order plan, Walmart ${R.meta.store}`);
  $("brandSub").textContent = L("plan zamówień", "order plan");
  fill($("storeCard"), h("small", { text: L("Sklep", "Store") }), h("b", { text: `Walmart ${R.meta.store}` }),
    h("span", { text: `${stateName()}, USA` }), h("span", { text: L(`${nProducts(N)} · ${DEPTS.length} działów`, `${nProducts(N)} · ${DEPTS.length} departments`) }));
  const links = short => NAV.map(([id, long, brief]) => h("a", { href: "#/" + id, "data-view": id, "aria-current": id === state.view ? "page" : null }, icon(id), h("span", { text: short ? brief() : long() })));
  fill($("nav"), ...links(false));
  fill($("dock"), ...links(true));
  $("sideFoot").innerHTML = L(`Prawdziwa sprzedaż Walmart z konkursu M5.<br><b>Dane:</b> ${PERIOD.data()}<br><b>Plan:</b> ${PERIOD.plan()}`, `Real Walmart sales from the M5 competition.<br><b>Data:</b> ${PERIOD.data()}<br><b>Plan:</b> ${PERIOD.plan()}`);
  $("topStore").textContent = `Walmart ${R.meta.store} · ${stateName()}`;
  $("viewTitle").textContent = NAV.find(n => n[0] === state.view)[1]();
  $("viewStore").textContent = L(`Sklep Walmart ${R.meta.store} · ${stateName()}`, `Walmart store ${R.meta.store} · ${stateName()}`);
  fill($("periods"), 
    h("div", { class: "period", id: "periodData" }, h("i"), h("em", { text: L("Dane", "Data") }), h("b", { class: "num", text: PERIOD.data() })),
    h("div", { class: "period future", id: "periodPlan" }, h("i"), h("em", { text: L("Przyszłość", "The future") }), h("b", { class: "num", text: PERIOD.plan() })));
  fill($("tools"), 
    h("div", { class: "seg", role: "group", "aria-label": L("Język", "Language") },
      ...["pl", "en"].map(code => h("button", { "data-lang": code, "aria-pressed": String(state.lang === code), onclick: () => setLang(code), text: code.toUpperCase() }))),
    h("button", { class: "icon-btn", id: "theme", "aria-label": L("Zmień motyw: jasny lub ciemny", "Switch theme: light or dark"), title: L("Motyw jasny lub ciemny", "Light or dark theme"), onclick: () => { state.theme = state.theme === "dark" ? "light" : "dark"; store("theme", state.theme); renderShell(); } }, icon(state.theme === "dark" ? "sun" : "moon")),
    h("button", { class: "btn primary", id: "downloads", onclick: openDownloads }, icon("download"), h("span", { text: L("Pobierz plan", "Download the plan") })));
  fill($("drClose"), icon("close"));
  $("drClose").setAttribute("aria-label", L("Zamknij", "Close"));
  // the workbench of the model is a second page of the same site; a copy of this file opened from disk may not have it next to it
  const workbench = location.protocol !== "file:" && h("a", { id: "workbench", href: "pracownia.html", text: L("Pracownia modelu", "The workbench of the model") });
  fill($("foot"), L(`Magazyn działa tu na publicznych danych sprzedaży Walmart z konkursu M5: sklep ${R.meta.store}, ${stateName()}. Obliczenia z ${dNum(iso(R.meta.generated.slice(0, 10)))}.`,
    `Magazyn runs here on public Walmart sales data from the M5 competition: store ${R.meta.store}, ${stateName()}. Computed on ${dNum(iso(R.meta.generated.slice(0, 10)))}.`),
    workbench && [L(" Dla analityka: ", " For the analyst: "), workbench, "."]);
}
function render(enter = false) {
  live = [];
  hideTip();
  renderShell();
  const view = $("view");
  fill(view, ...VIEW[state.view]().flat(2).filter(Boolean));
  view.classList.toggle("enter", enter);
}
function go(view) { if (location.hash !== "#/" + view) location.hash = "#/" + view; else route(); }
function route() {
  const id = location.hash.replace(/^#\/?/, "");
  state.view = VIEWS.includes(id) ? id : "plan";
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
function setMargin(m) { state.margin = m; render(); }
let resizeTimer = null, lastWidth = innerWidth;
addEventListener("resize", () => { if (innerWidth === lastWidth) return; lastWidth = innerWidth; clearTimeout(resizeTimer); resizeTimer = setTimeout(() => render(), 140); });
addEventListener("hashchange", route);

(function start() {
  const query = new URLSearchParams(location.search);
  const lang = query.get("lang") || store("lang") || ((navigator.language || "en").toLowerCase().startsWith("pl") ? "pl" : "en");
  state.lang = lang === "en" ? "en" : "pl";
  const theme = query.get("theme") || store("theme") || (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  state.theme = theme === "dark" ? "dark" : "light";
  route();
})();

/* For the browser tests: the page's own numbers and actions, so a test can compare them with the results file. */
window.MAGAZYN = { R, state, tex, fitLine, productGaps, EQS, GLOSSARY, summarize, productRow, planHead, planRows, weekHead, weekRows, calendarHead, calendarRows, csvText, filteredRows, changedWeeks, weekChanges,
  setLang, setMargin, go, openProduct, openList, METHOD, INFO, REFS, F,
  MONTHS, monthName, monthPeriod, monthTotals, planIds, costOf, COST_UNIT, purchaseWorkbook, purchaseFile, downloadPurchaseList };
