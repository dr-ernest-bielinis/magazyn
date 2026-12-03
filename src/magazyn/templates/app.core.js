"use strict";
/* Magazyn: the order plan as an app.
   All numbers come from the embedded results. The only arithmetic done here is adding up the
   published per-product values and turning units into money with the margin set by the user. */
const R = JSON.parse(document.getElementById("data").textContent);
const P = R.products, N = P.id.length, T = R.data.n_weeks, H = R.data.horizon;
const DEPTS = R.data.dept_names;
const NB = " ", MINUS = "−", DASH = "–", TIMES = "×";
const VIEWS = ["plan", "actions", "future", "segments", "products", "method"];

const state = {
  lang: "pl", theme: "light", view: "plan", scope: "store", margin: R.meta.config.margin,
  parts: false, weeksAll: false, cell: null, drawn: false,
  q: "", dept: -1, abc: -1, pattern: -1, dir: "all", sort: "value", desc: true, shown: 25,
};
const L = (pl, en) => (state.lang === "pl" ? pl : en);
const pick = pair => pair[state.lang === "pl" ? 0 : 1];
const deptName = key => (NAMES.dept[key] ? pick(NAMES.dept[key]) : key);
const eventName = key => (NAMES.event[key] ? pick(NAMES.event[key]) : key);
const patternName = k => pick(NAMES.pattern[k]);
const ABC = R.segments.abc;
const segmentName = (a, p) => `${ABC[a]}${NB}·${NB}${patternName(p)}`;
const scopeName = key => (key === "store" ? L("Cały sklep", "Whole store") : deptName(key));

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
const tidy = s => s.replace(/^-/, MINUS).replace(/[  ]/g, NB);
const missing = v => v == null || !Number.isFinite(v);  // a value the data cannot give is shown as a dash, never as NaN
const F = {
  int: v => (missing(v) ? DASH : tidy(nf(0).format(Math.round(v) + 0))),
  dec: (v, d = 1) => (missing(v) ? DASH : tidy(nf(d).format(v))),
  pct: (v, d = 0) => (missing(v) ? DASH : tidy(nf(d).format(v * 100)) + "%"),
  signed: (v, f) => (missing(v) ? DASH : (v > 0 ? "+" : "") + f(v)),
  usd: v => (missing(v) ? DASH : state.lang === "pl" ? F.int(v) + NB + "USD" : (Math.round(v) < 0 ? MINUS : "") + "$" + F.int(Math.abs(v))),
  units: v => (missing(v) ? DASH : F.int(v) + NB + L("szt.", v === 1 ? "unit" : "units")),
  big(v) {
    if (missing(v)) return DASH;
    const a = Math.abs(v);
    if (a >= 1e6) return F.dec(v / 1e6, 2) + L(NB + "mln", "M");
    if (a >= 1e5) return F.int(v / 1e3) + L(NB + "tys.", "K");
    return F.int(v);
  },
  bigUsd: v => (missing(v) ? DASH : state.lang === "pl" ? F.big(v) + NB + "USD" : (v < 0 ? MINUS : "") + "$" + F.big(Math.abs(v))),
};
function plForm(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  return n === 1 ? one : (b >= 2 && b <= 4 && !(a >= 12 && a <= 14)) ? few : many;
}
const word = {
  product: n => L(plForm(n, "produkt", "produkty", "produktów"), n === 1 ? "product" : "products"),
  week: n => L(plForm(n, "tydzień", "tygodnie", "tygodni"), n === 1 ? "week" : "weeks"),
  day: n => L(plForm(n, "dzień", "dni", "dni"), n === 1 ? "day" : "days"),
  year: n => L(plForm(n, "rok", "lata", "lat"), n === 1 ? "year" : "years"),
};
const nProducts = n => F.int(n) + NB + word.product(n);
const stop = text => (text.endsWith(".") ? text : text + ".");  // "12 szt." already ends a sentence, "12 units" does not
const nWeeks = n => F.int(n) + NB + word.week(n);
const inWeeks = n => L(`W${NB}${F.int(n)}${NB}${n === 1 ? "tygodniu" : "tygodniach"}`, `In ${F.int(n)}${NB}${n === 1 ? "week" : "weeks"}`);

const iso = s => { const [y, m, d] = s.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d)); };
const D0 = iso(R.data.first_week);
const day = (w, k = 0) => new Date(D0.getTime() + (w * 7 + k) * 864e5);
const two = v => String(v).padStart(2, "0");
const monthLong = m => L(NAMES.months.gen[m], NAMES.months.long[m]);
const dLong = d => `${d.getUTCDate()}${NB}${monthLong(d.getUTCMonth())} ${d.getUTCFullYear()}`;
const dNum = d => L(`${two(d.getUTCDate())}.${two(d.getUTCMonth() + 1)}.${d.getUTCFullYear()}`,
  `${d.getUTCDate()}${NB}${NAMES.months.short[d.getUTCMonth()][1]} ${d.getUTCFullYear()}`);
const dShort = d => L(`${two(d.getUTCDate())}.${two(d.getUTCMonth() + 1)}`, `${d.getUTCDate()}${NB}${NAMES.months.short[d.getUTCMonth()][1]}`);
const dIso = d => d.toISOString().slice(0, 10);
function weekRange(w) {
  const a = day(w), b = day(w, 6);
  if (a.getUTCFullYear() !== b.getUTCFullYear()) return `${dLong(a)} ${DASH} ${dLong(b)}`;
  if (a.getUTCMonth() !== b.getUTCMonth()) return `${a.getUTCDate()}${NB}${monthLong(a.getUTCMonth())} ${DASH} ${dLong(b)}`;
  return `${a.getUTCDate()}${DASH}${dLong(b)}`;
}
const PERIOD = {
  dataStart: () => dNum(D0), dataEnd: () => dNum(iso(R.data.last_week_end)),
  planStart: () => dNum(iso(R.data.plan_start)), planEnd: () => dNum(iso(R.data.plan_end)),
  data: () => `${PERIOD.dataStart()} ${DASH} ${PERIOD.dataEnd()}`, plan: () => `${PERIOD.planStart()} ${DASH} ${PERIOD.planEnd()}`,
};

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
function s(tag, attrs = {}, parent) {
  const e = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) { if (v == null) continue; if (k === "text") e.textContent = v; else e.setAttribute(k, v); }
  if (parent) parent.append(e);
  return e;
}
/* Replace the children of `el`; missing pieces (null, false) are skipped instead of being printed. */
function fill(el, ...kids) { el.replaceChildren(...kids.flat(3).filter(k => k != null && k !== false)); return el; }
const ICONS = {
  plan: '<rect x="3" y="3" width="6" height="6" rx="1.5"/><rect x="11" y="3" width="6" height="6" rx="1.5"/><rect x="3" y="11" width="6" height="6" rx="1.5"/><rect x="11" y="11" width="6" height="6" rx="1.5"/>',
  actions: '<path d="m3.5 5.5 1.5 1.5 2.5-3M3.5 12l1.5 1.5 2.5-3M10.5 5.5H17M10.5 12H17M3.5 17H17"/>',
  future: '<path d="M2.5 13.5 6 9.5l2.5 2.5L11 7"/><path d="M11 7l2.5 3 4-5" stroke-dasharray="1.6 2.4"/><path d="M11 3v14" stroke-dasharray="1 2.6"/>',
  segments: '<rect x="3" y="3" width="14" height="14" rx="2.5"/><path d="M3 7.7h14M3 12.3h14M7.7 3v14M12.3 3v14"/>',
  products: '<path d="m10 2.8 6.5 3.6v7.2L10 17.2l-6.5-3.6V6.4z"/><path d="M3.5 6.4 10 10l6.5-3.6M10 10v7.2"/>',
  method: '<circle cx="10" cy="10" r="7"/><path d="m6.8 10.2 2.2 2.2 4.2-4.6"/>',
  download: '<path d="M10 3v9.5M6 9l4 4 4-4M3.5 16.5h13"/>',
  close: '<path d="m5 5 10 10M15 5 5 15"/>',
  sun: '<circle cx="10" cy="10" r="3.4"/><path d="M10 2.5v2M10 15.5v2M2.5 10h2M15.5 10h2M4.7 4.7l1.4 1.4M13.9 13.9l1.4 1.4M4.7 15.3l1.4-1.4M13.9 6.1l1.4-1.4"/>',
  moon: '<path d="M16.5 11.6A6.8 6.8 0 0 1 8.4 3.5a6.8 6.8 0 1 0 8.1 8.1z"/>',
  list: '<path d="M7 5.5h10M7 10h10M7 14.5h10M3.5 5.5h.01M3.5 10h.01M3.5 14.5h.01"/>',
  back: '<path d="M12 4.5 6.5 10l5.5 5.5"/>',
  up: '<path d="M10 16V4.5M5.5 9 10 4.5 14.5 9"/>',
  down: '<path d="M10 4v11.5M5.5 11l4.5 4.5 4.5-4.5"/>',
};
function icon(name, size) {
  const e = s("svg", { class: "ic", viewBox: "0 0 20 20", "aria-hidden": "true" });
  e.innerHTML = ICONS[name];
  if (size) { e.style.width = size + "px"; e.style.height = size + "px"; }
  return e;
}
const iBtn = (label, fn) => h("button", { class: "i", "aria-label": label, title: label, onclick: e => { e.stopPropagation(); fn(); }, text: "i" });
const qBtn = (label, fn) => h("button", { class: "q", "aria-label": label, title: label, onclick: e => { e.stopPropagation(); fn(); }, text: "?" });
const helpPair = (onInfo, onMethod) => h("div", { class: "help" },
  onInfo && iBtn(L("Co to znaczy dla Ciebie", "What it means for you"), onInfo),
  onMethod && qBtn(L("Jak to policzono", "How it is calculated"), onMethod));
const btn = (label, fn, cls = "", ic = null) => h("button", { class: "btn " + cls, onclick: fn }, ic && icon(ic), h("span", { text: label }));
function card(title, sub, help, ...body) {
  return h("section", { class: "card" },
    h("header", {}, h("div", { class: "t" }, h("h2", { text: title }), sub && h("p", { class: "sub", text: sub })), help),
    ...body);
}

/* ---------------------------------------------------------------- the plan in money */
const dirOf = i => (P.status[i] === 0 ? Math.sign(P.plan[i] - P.last_year[i]) : null);
const saving = i => P.avoided[i] * P.price[i] * (1 - state.margin);  // purchase cost not tied up in unsold stock
const profit = i => P.gained[i] * P.price[i] * state.margin;         // gross margin on additional sales
const inScope = (i, key) => key === "store" || DEPTS[P.dept[i]] === key;

/* Counts, units and money of the products that pass `keep`, at the margin set by the user. */
function summarize(keep = () => true) {
  const blank = () => ({ ids: [], units: 0, saving: 0, profit: 0 });
  const out = { less: blank(), more: blank(), same: blank(), fresh: [], out: [], all: [], planUnits: 0, planValue: 0, lyUnits: 0, planCmp: 0, lyValue: 0 };
  for (let i = 0; i < N; i++) {
    if (!keep(i)) continue;
    const st = P.status[i];
    if (st === 2) { out.out.push(i); continue; }
    out.all.push(i);
    out.planUnits += P.plan[i]; out.planValue += P.plan[i] * P.price[i];
    if (st === 1) { out.fresh.push(i); continue; }
    const d = dirOf(i), g = d < 0 ? out.less : d > 0 ? out.more : out.same;
    g.ids.push(i); g.units += P.plan[i] - P.last_year[i]; g.saving += saving(i); g.profit += profit(i);
    out.lyUnits += P.last_year[i]; out.planCmp += P.plan[i]; out.lyValue += P.last_year[i] * P.price[i];
  }
  return out;
}
function productRow(i) {
  const st = P.status[i], d = dirOf(i), change = st === 0 ? P.plan[i] - P.last_year[i] : null;
  return {
    i, id: P.id[i], dept: P.dept[i], status: st, abc: P.abc[i], pattern: P.pattern[i], dir: d,
    ly: P.last_year[i], fc: P.forecast[i], plan: P.plan[i], low: P.low[i], high: P.high[i], price: P.price[i],
    change, pct: st === 0 && P.last_year[i] > 0 ? change / P.last_year[i] : null,
    stock: st === 0 ? -saving(i) : null, margin: st === 0 ? profit(i) : null,
    value: st === 0 ? Math.abs(change) * P.price[i] : st === 1 ? P.plan[i] * P.price[i] : 0,
  };
}
const dirLabel = r => (r.status === 2 ? L("poza planem", "not planned") : r.status === 1 ? L("nowy", "new")
  : r.dir < 0 ? L("zamów mniej", "order less") : r.dir > 0 ? L("zamów więcej", "order more") : L("bez zmian", "no change"));
const dirClass = r => (r.status !== 0 ? "plan" : r.dir < 0 ? "less" : r.dir > 0 ? "more" : "");
const dirDot = r => (r.status !== 0 ? "dot-plan" : r.dir < 0 ? "dot-less" : r.dir > 0 ? "dot-more" : "dot-same");
const dirChip = r => h("span", { class: "chip " + dirClass(r) }, h("i", { class: dirDot(r) }), dirLabel(r));

/* ---------------------------------------------------------------- calendar of the plan year */
const CAL = R.calendar.weeks;
const MAJOR = Object.keys(NAMES.eventGen);
const majorWeeks = {};
for (const name of MAJOR) majorWeeks[name] = CAL.map((w, i) => (w.events.some(e => e[1] === name) ? i : -1)).filter(i => i >= 0);
function relTo(name, week) {  // position of `week` around the nearest occurrence of a major event: -2, -1, 1, or null
  let best = null;
  for (const hit of majorWeeks[name]) if (best == null || Math.abs(week - hit) < Math.abs(week - best)) best = hit;
  const d = best == null ? null : week - best;
  return d === -2 || d === -1 || d === 1 ? d : null;
}
function relText(name, d) {
  if (state.lang === "en") return d < 0 ? `${-d === 1 ? "the week" : "two weeks"} before ${eventName(name)}` : `the week after ${eventName(name)}`;
  return d < 0 ? `${d === -1 ? "tydzień" : "dwa tygodnie"} przed ${NAMES.eventGen[name]}` : `tydzień po ${NAMES.eventAfter[name]}`;
}
/* What differs between week `w` of the plan year and the same week one year earlier. */
function weekChanges(w) {
  const now = CAL[T + w], before = CAL[T - H + w], out = [];
  const moved = now.closed !== before.closed;  // the closed day is 25 December: then Christmas itself needs no second mention
  if (before.closed && !now.closed) out.push(L("rok temu w tym tygodniu wypadał 25 grudnia i sklep był zamknięty przez jeden dzień; teraz jest otwarty cały tydzień", "a year ago 25 December fell in this week and the store was closed for one day; now it is open all week"));
  if (now.closed && !before.closed) out.push(L("w tym tygodniu wypada 25 grudnia i sklep jest zamknięty przez jeden dzień; rok temu był otwarty cały tydzień", "25 December falls in this week and the store is closed for one day; a year ago it was open all week"));
  if (now.snap !== before.snap) out.push(L(`dni z wypłatami SNAP: ${before.snap} rok temu, teraz ${now.snap}`, `SNAP benefit days: ${before.snap} a year ago, ${now.snap} now`));
  const skip = name => moved && name === "Christmas";
  const a = now.events.map(e => e[1]), b = before.events.map(e => e[1]);
  const added = a.filter(x => !b.includes(x) && !skip(x)), gone = b.filter(x => !a.includes(x) && !skip(x));
  if (added.length) out.push(L("dochodzi: ", "added: ") + added.map(eventName).join(", "));
  if (gone.length) out.push(L("rok temu było: ", "a year ago: ") + gone.map(eventName).join(", "));
  for (const name of MAJOR) {
    if (skip(name)) continue;
    const x = relTo(name, T + w), y = relTo(name, T - H + w);
    if (x !== y) {
      if (x != null) out.push(L(`to teraz ${relText(name, x)}`, `this is now ${relText(name, x)}`));
      else out.push(L(`rok temu był to ${relText(name, y)}`, `a year ago this was ${relText(name, y)}`));
    }
  }
  return out;
}
const sentence = parts => { const t = parts.join("; "); return t ? t[0].toUpperCase() + t.slice(1) + "." : ""; };
const eventsOf = w => CAL[w].events.map(e => eventName(e[1]));

/* ---------------------------------------------------------------- CSV */
const csvSep = () => (state.lang === "pl" ? ";" : ",");
function csvCell(v) {
  if (v == null) return "";
  if (typeof v === "number") { const t = String(Math.round(v * 100) / 100); return state.lang === "pl" ? t.replace(".", ",") : t; }
  const t = String(v);
  return /[";,\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t;
}
function csvText(header, rows) { return "﻿" + [header, ...rows].map(r => r.map(csvCell).join(csvSep())).join("\r\n") + "\r\n"; }
function download(name, header, rows) {
  const blob = new Blob([csvText(header, rows)], { type: "text/csv;charset=utf-8" });
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
const planHead = () => [L("produkt", "product"), L("dział", "department"), L("klasa", "class"), L("wzorzec popytu", "demand pattern"), L("zalecenie", "recommendation"),
  L("cena USD", "price USD"), L("rok temu szt.", "last year units"), L("prognoza szt.", "forecast units"), L("plan szt.", "plan units"), L("zmiana szt.", "change units"),
  L("widełki od", "range low"), L("widełki do", "range high"), L("niesprzedany zapas USD", "unsold stock USD"), L("marża USD", "margin USD")];
function planRows(ids) {
  return ids.map(i => {
    const r = productRow(i);
    return [r.id, deptName(DEPTS[r.dept]), ABC[r.abc], patternName(r.pattern), dirLabel(r), r.price, r.status === 2 ? null : r.ly, r.status === 2 ? null : r.fc,
      r.plan, r.change, r.status === 2 ? null : r.low, r.status === 2 ? null : r.high, r.stock, r.margin];
  });
}
const weekHead = () => [L("produkt", "product"), L("dział", "department"), ...Array.from({ length: H }, (_, w) => dIso(day(T + w)))];
const weekRows = ids => ids.map(i => [P.id[i], deptName(DEPTS[P.dept[i]]), ...P.weekly[i].map(v => v / 100)]);
const calendarHead = () => [L("tydzień od", "week from"), L("tydzień do", "week to"), L("plan szt.", "plan units"), L("rok temu szt.", "last year units"),
  L("zmiana kalendarza %", "calendar change %"), L("dni SNAP", "SNAP days"), L("dni SNAP rok temu", "SNAP days last year"), L("sklep zamknięty dni", "store closed days"), L("wydarzenia", "events")];
function calendarRows() {
  const S = R.scopes.store;
  return Array.from({ length: H }, (_, w) => [dIso(day(T + w)), dIso(day(T + w, 6)), S.plan[w], S.last_year[w], (S.change[w] - 1) * 100,
    CAL[T + w].snap, CAL[T - H + w].snap, CAL[T + w].closed, eventsOf(T + w).join(", ")]);
}
const fileName = stem => `magazyn-${R.meta.store}-${stem}.csv`;

/* ---------------------------------------------------------------- tooltip
   One tooltip for all charts. It belongs to the pointer's visit to a chart and must never outlive it: it closes when
   the pointer leaves the chart, and also when the pointer is seen anywhere else, when anything scrolls, when the
   window loses the pointer and on Escape. The second list is there because a browser does not always report that
   the pointer has left (an element that changed under it, a finger lifted, a window that lost focus). */
const tip = $("tip");
let clearHover = null;  // takes away what the chart under the pointer has drawn for it (the vertical line, the points)
function showTip(evt, title, rows, note) {
  fill(tip, h("b", { text: title }),
    ...rows.map(r => h("div", { class: "row" }, h("span", {}, r[2] && h("i", { class: r[2] }), r[0]), h("span", { text: r[1] }))),
    note ? h("div", { class: "note", text: note }) : null);
  tip.classList.add("on");
  const pad = 14, w = tip.offsetWidth, hh = tip.offsetHeight;
  let x = evt.clientX + pad, y = evt.clientY + pad;
  if (x + w > innerWidth - 8) x = evt.clientX - w - pad;
  if (y + hh > innerHeight - 8) y = evt.clientY - hh - pad;
  tip.style.left = Math.max(8, x) + "px"; tip.style.top = Math.max(8, y) + "px";
}
function hideTip() {
  tip.classList.remove("on");
  if (clearHover) { const clear = clearHover; clearHover = null; clear(); }
}
const overChart = evt => evt.target instanceof Element && evt.target.closest(".hit") !== null;
document.addEventListener("pointermove", evt => { if (clearHover && evt.pointerType !== "touch" && !overChart(evt)) hideTip(); }, { passive: true });
document.addEventListener("pointerdown", evt => { if (clearHover && !overChart(evt)) hideTip(); }, { passive: true });
document.addEventListener("pointercancel", hideTip, { passive: true });
// a finger that lifts "leaves" every element at once; the tooltip it opened stays (see hover), so only a mouse or a pen counts here
document.documentElement.addEventListener("pointerleave", evt => { if (evt.pointerType !== "touch") hideTip(); }, { passive: true });
document.addEventListener("keydown", evt => { if (evt.key === "Escape") hideTip(); });
document.addEventListener("visibilitychange", hideTip);
addEventListener("scroll", hideTip, { passive: true, capture: true });  // the page, a drawer or a table: the tooltip does not move with them
addEventListener("blur", hideTip);

/* ---------------------------------------------------------------- charts */
function niceScale(lo, hi, steps = 4) {
  const span = hi - lo || Math.abs(hi) || 1, raw = span / steps, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(v => v >= raw);
  const a = Math.floor(lo / step) * step, b = Math.ceil(hi / step) * step, ticks = [];
  for (let v = a; v <= b + step / 2; v += step) ticks.push(Math.round(v * 1e6) / 1e6);
  return { lo: a, hi: b, ticks };
}
function fitText(el, candidates, room) {
  for (const t of candidates) { el.textContent = t; if (!t || el.getComputedTextLength() <= room) return; }
}
const line = (xs, ys) => ys.map((v, j) => (v == null ? "" : `${j && ys[j - 1] != null ? "L" : "M"}${xs[j].toFixed(1)} ${v.toFixed(1)}`)).join("");
function plotFrame(el, height, margin) {
  const width = Math.max(300, Math.round(el.clientWidth || 720));
  const svg = s("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
  el.replaceChildren(svg);
  return { svg, width, height, x0: margin.l, x1: width - margin.r, y0: margin.t, y1: height - margin.b };
}
function yAxis(fr, scale, y) {
  for (const v of scale.ticks) {
    s("line", { class: "grid", x1: fr.x0, x2: fr.x1, y1: y(v), y2: y(v) }, fr.svg);
    s("text", { x: fr.x0 - 8, y: y(v) + 4, "text-anchor": "end", text: F.big(v) }, fr.svg);
  }
}
function hover(fr, n, xOf, onMove) {
  const cross = s("line", { class: "cross", y1: fr.y0, y2: fr.y1, visibility: "hidden" }, fr.svg);
  const marks = s("g", {}, fr.svg);  // the points of the week under the pointer, below the area that listens
  // The listening area is the last element of the chart and is never moved or replaced while the pointer is over it:
  // an element taken out of the page under the pointer is not told when the pointer leaves, and the tooltip would stay.
  const hit = s("rect", { class: "hit", x: fr.x0, y: fr.y0, width: fr.x1 - fr.x0, height: fr.y1 - fr.y0 }, fr.svg);
  const clear = () => { cross.setAttribute("visibility", "hidden"); marks.replaceChildren(); };
  const move = evt => {
    if (clearHover && clearHover !== clear) hideTip();  // another chart had the pointer (a tap on a touch screen)
    const box = fr.svg.getBoundingClientRect(), px = (evt.clientX - box.left) * (fr.width / box.width);
    let j = 0;
    for (let k = 1; k < n; k++) if (Math.abs(xOf(k) - px) < Math.abs(xOf(j) - px)) j = k;
    cross.setAttribute("x1", xOf(j)); cross.setAttribute("x2", xOf(j)); cross.setAttribute("visibility", "visible");
    marks.replaceChildren();
    for (const [yy, cls] of onMove(j, evt)) if (yy != null) s("circle", { class: "pt " + cls, cx: xOf(j), cy: yy, r: 4.5 }, marks);
    clearHover = clear;
  };
  hit.addEventListener("pointermove", move);
  hit.addEventListener("pointerdown", move);
  // a mouse or a pen leaves: closed at once. A finger that lifts leaves too, and the tooltip it opened stays
  // readable until the next touch elsewhere, a scroll or a change of view.
  hit.addEventListener("pointerleave", evt => { if (evt.pointerType !== "touch") hideTip(); });
}

/* The model on the weeks it learned from, on the scale of the whole group: its one-week-ahead forecasts,
   plus the sales of the few products it did not forecast that week (too new), so both lines cover the same goods. */
function fitLine(key) {
  const S = R.scopes[key], f = S.fit;
  return f.model.map((v, k) => v + S.history[f.start + k] - f.actual[k]);
}
function yearTicks(fr, x, from, to) {
  for (let yr = D0.getUTCFullYear() + 1; yr <= day(to - 1).getUTCFullYear(); yr++) {
    const j = Math.ceil((Date.UTC(yr, 0, 1) - D0.getTime()) / (7 * 864e5));
    if (j <= from || j >= to) continue;
    s("line", { class: "axis", x1: x(j), x2: x(j), y1: fr.y1, y2: fr.y1 + 5 }, fr.svg);
    s("text", { x: x(j) + 4, y: fr.y1 + 18, text: String(yr) }, fr.svg);
  }
}
/* The whole period on one axis: the past (data, with the model's fit) and the future (plan).
   With `opts.pastOnly` only the past is drawn: the weeks the model learned from. */
function timelineChart(el, key, opts = {}) {
  const S = R.scopes[key], past = !!opts.pastOnly, n = past ? T : T + H, small = (el.clientWidth || 720) < 560;
  const fr = plotFrame(el, small ? 270 : 360, { l: 44, r: 12, t: 46, b: 26 });
  const fit = fitLine(key), f0 = S.fit.start;
  const all = [...S.history, ...fit, ...(past ? [] : [...S.high, ...S.low])];
  const sc = niceScale(Math.min(...all) * 0.97, Math.max(...all) * 1.02, small ? 4 : 6);
  const x = j => fr.x0 + (fr.x1 - fr.x0) * j / (n - 1), y = v => fr.y1 - (fr.y1 - fr.y0) * (v - sc.lo) / (sc.hi - sc.lo);
  const edge = (x(T - 1) + x(T)) / 2;
  if (!past) s("rect", { class: "zone", x: edge, y: fr.y0 - 40, width: fr.x1 - edge + 12, height: fr.y1 - fr.y0 + 40, rx: 10 }, fr.svg);
  yAxis(fr, sc, y);
  yearTicks(fr, x, 0, n);
  const xs = Array.from({ length: n }, (_, j) => x(j));
  if (past) {
    // the first weeks are history only: the model needs them behind it before its first forecast
    s("rect", { class: "lead-in", x: fr.x0, y: fr.y0, width: x(f0) - fr.x0, height: fr.y1 - fr.y0 }, fr.svg);
    fitText(s("text", { class: "past-title", x: fr.x0, y: fr.y0 - 24 }, fr.svg), [L("Cała przeszłość: sprzedaż i model", "The whole past: sales and the model"), L("Cała przeszłość", "The whole past")], fr.x1 - fr.x0);
    fitText(s("text", { class: "zone-sub", x: fr.x0, y: fr.y0 - 8 }, fr.svg), [`${PERIOD.data()} · ${nWeeks(T)}`, PERIOD.data(), ""], fr.x1 - fr.x0);
  } else {
    s("line", { class: "zone-edge", x1: edge, x2: edge, y1: fr.y0 - 40, y2: fr.y1 }, fr.svg);
    // the future is named inside its field when the field is wide enough, otherwise against the right edge
    const zoneW = fr.x1 - edge, wide = zoneW > 190, total = fr.x1 + 8 - fr.x0;
    const room = wide ? zoneW - 4 : Math.min(176, total - 122), pastRoom = wide ? edge - fr.x0 - 12 : total - room - 14;
    fitText(s("text", { class: "past-title", x: fr.x0, y: fr.y0 - 24 }, fr.svg), [L("Przeszłość: sprzedaż z danych", "The past: sales from the data"), L("Przeszłość: dane", "The past: data")], pastRoom);
    fitText(s("text", { class: "zone-sub", x: fr.x0, y: fr.y0 - 8 }, fr.svg), [`${PERIOD.data()} · ${nWeeks(T)}`, PERIOD.data(), ""], pastRoom);
    const at = wide ? { x: edge + 8 } : { x: fr.x1 + 6, "text-anchor": "end" };
    fitText(s("text", { class: "zone-title", ...at, y: fr.y0 - 24 }, fr.svg), [L("Przyszłość: plan", "The future: the plan"), L("Przyszłość", "The future"), L("Plan", "Plan")], room);
    fitText(s("text", { class: "zone-sub", ...at, y: fr.y0 - 8 }, fr.svg), [`${PERIOD.plan()} · ${nWeeks(H)}`, PERIOD.plan(), L(`od ${PERIOD.planStart()}`, `from ${PERIOD.planStart()}`), ""], room);
    const band = S.high.map((v, w) => `${w ? "L" : "M"}${x(T + w).toFixed(1)} ${y(v).toFixed(1)}`).join("") +
      S.low.map((v, w) => `L${x(T + H - 1 - w).toFixed(1)} ${y(S.low[H - 1 - w]).toFixed(1)}`).join("") + "Z";
    s("path", { class: "band", d: band }, fr.svg);
  }
  s("path", { class: "l-past", d: line(xs.slice(0, T), S.history.map(y)) }, fr.svg);
  s("path", { class: "l-fit", d: line(xs.slice(f0, T), fit.map(y)) }, fr.svg);
  if (!past) {
    // the plan line starts at the last week of the data, so the past runs into the future without a break
    const planPath = s("path", { class: "l-plan", d: line(xs.slice(T - 1), [S.history[T - 1], ...S.plan].map(y)) }, fr.svg);
    if (opts.draw) { planPath.style.setProperty("--len", Math.ceil(planPath.getTotalLength())); planPath.classList.add("draw"); }
  }
  hover(fr, n, j => x(j), (j, evt) => {
    const w = j - T, ev = eventsOf(j);
    if (j < T) {
      const m = j >= f0 ? fit[j - f0] : null;
      showTip(evt, weekRange(j), [
        [L("Sprzedaż", "Sales"), F.units(S.history[j]), "dot-past"],
        ...(m == null ? [] : [[L("Model, tydzień naprzód", "Model, one week ahead"), F.units(m), "dot-plan"],
          [L("Różnica", "Difference"), S.history[j] > 0 ? F.signed(m / S.history[j] - 1, v => F.pct(v, 1)) : DASH]]),
      ], [m == null ? L(`jeden z pierwszych ${f0} tygodni: historia, od której model zaczyna`, `one of the first ${f0} weeks: the history the model starts from`) : "", ev.join(", ")].filter(Boolean).join(". ") || null);
      return [[y(S.history[j]), "past"], [m == null ? null : y(m), "plan"]];
    }
    showTip(evt, weekRange(j), [
      [L("Plan", "Plan"), F.units(S.plan[w]), "dot-plan"],
      [L("8 z 10 tygodni", "8 weeks in 10"), `${F.int(S.low[w])}${DASH}${F.int(S.high[w])}`],
      [L("Ten sam tydzień rok temu", "Same week last year"), F.units(S.last_year[w])],
      ...(Math.abs(S.change[w] - 1) >= 0.005 ? [[L("Zmiana kalendarza", "Calendar change"), F.signed(S.change[w] - 1, v => F.pct(v, 1))]] : []),
    ], ev.join(", ") || null);
    return [[y(S.plan[w]), "plan"]];
  });
  fr.svg.setAttribute("aria-label", past
    ? L(`Sprzedaż tygodniowa i model w całej przeszłości: ${scopeName(key)}. Dane ${PERIOD.data()}.`, `Weekly sales and the model over the whole past: ${scopeName(key)}. Data ${PERIOD.data()}.`)
    : L(`Sprzedaż tygodniowa: ${scopeName(key)}. Dane ${PERIOD.data()}, plan ${PERIOD.plan()}.`, `Weekly sales: ${scopeName(key)}. Data ${PERIOD.data()}, plan ${PERIOD.plan()}.`));
}

/* The plan year week by week: last year's weeks and the plan built from them. */
function yearChart(el, key, parts) {
  const S = R.scopes[key], small = (el.clientWidth || 720) < 560;
  const fr = plotFrame(el, small ? 280 : 350, { l: 44, r: 12, t: 14, b: 44 });
  const all = [...S.last_year, ...S.high, ...S.low, ...(parts ? [...S.model, ...S.copy, ...S.season] : [])];
  const sc = niceScale(Math.min(...all) * 0.97, Math.max(...all) * 1.02, small ? 4 : 5);
  const x = w => fr.x0 + (fr.x1 - fr.x0) * w / (H - 1), y = v => fr.y1 - (fr.y1 - fr.y0) * (v - sc.lo) / (sc.hi - sc.lo);
  yAxis(fr, sc, y);
  let last = -1, right = -Infinity;
  for (let w = 0; w < H; w++) {
    const d = day(T + w), m = d.getUTCMonth();
    if (m === last) continue;
    last = m;
    if (w && d.getUTCDate() > 7) continue;
    const label = s("text", { x: x(w), y: fr.y1 + 18, "text-anchor": w ? "middle" : "start", text: pick(NAMES.months.short[m]) + (m === 0 || w === 0 ? " " + d.getUTCFullYear() : "") }, fr.svg);
    const width = label.getComputedTextLength(), left = w ? x(w) - width / 2 : x(w);
    if (left < right + 10 || left + width > fr.x1 + 8) { label.remove(); continue; }
    right = left + width;
    s("line", { class: "axis", x1: x(w), x2: x(w), y1: fr.y1, y2: fr.y1 + 5 }, fr.svg);
  }
  const xs = Array.from({ length: H }, (_, w) => x(w));
  s("path", { class: "band", d: S.high.map((v, w) => `${w ? "L" : "M"}${x(w).toFixed(1)} ${y(v).toFixed(1)}`).join("") +
    S.low.map((v, w) => `L${x(H - 1 - w).toFixed(1)} ${y(S.low[H - 1 - w]).toFixed(1)}`).join("") + "Z" }, fr.svg);
  s("path", { class: "l-ghost", d: line(xs, S.last_year.map(y)) }, fr.svg);
  if (parts) { s("path", { class: "l-a", d: line(xs, S.copy.map(y)) }, fr.svg); s("path", { class: "l-b", d: line(xs, S.model.map(y)) }, fr.svg); s("path", { class: "l-c", d: line(xs, S.season.map(y)) }, fr.svg); }
  s("path", { class: "l-plan", d: line(xs, S.plan.map(y)) }, fr.svg);
  for (let w = 0; w < H; w++) {  // marks under the axis: a dot for a week with an event, a triangle where the calendar moves the plan by 1% or more
    if (CAL[T + w].events.length) s("circle", { class: "ev", cx: x(w), cy: fr.y1 + 30, r: 2.4 }, fr.svg);
    const c = S.change[w] - 1;
    if (Math.abs(c) >= 0.01) s("path", { class: c > 0 ? "up" : "down", d: c > 0 ? `M${x(w) - 4} ${fr.y1 + 41}h8l-4-7z` : `M${x(w) - 4} ${fr.y1 + 35}h8l-4 7z` }, fr.svg);
  }
  hover(fr, H, w => x(w), (w, evt) => {
    const why = weekChanges(w), ev = eventsOf(T + w);
    showTip(evt, weekRange(T + w), [
      [L("Plan", "Plan"), F.units(S.plan[w]), "dot-plan"],
      [L("8 z 10 tygodni", "8 weeks in 10"), `${F.int(S.low[w])}${DASH}${F.int(S.high[w])}`],
      [L("Rok temu", "Last year"), F.units(S.last_year[w])],
      ...(parts ? [[L("Rok temu na nowym kalendarzu", "Last year on the new calendar"), F.units(S.copy[w]), "dot-more"], [L("Model", "Model"), F.units(S.model[w]), "dot-less"], [L("Typowy rok", "Typical year"), F.units(S.season[w]), "dot-past"]] : []),
      [L("Zmiana kalendarza", "Calendar change"), F.signed(S.change[w] - 1, v => F.pct(v, 1))],
    ], [ev.join(", "), Math.abs(S.change[w] - 1) >= 0.005 ? sentence(why) : ""].filter(Boolean).join(". ").replace(/\.\.$/, ".") || null);
    return [[y(S.last_year[w]), "past"], [y(S.plan[w]), "plan"]];
  });
  fr.svg.setAttribute("aria-label", L(`Rok planu tydzień po tygodniu: ${scopeName(key)}`, `The plan year week by week: ${scopeName(key)}`));
}

/* The back-test: forecasts made a year ahead against what was then sold (the same products).
   The tested years follow one another on one unbroken axis; a dashed line marks the day a new forecast starts. */
function backtestChart(el, key) {
  const B = R.scopes[key].backtest, n = B.length * H, small = (el.clientWidth || 720) < 560;
  const fr = plotFrame(el, small ? 250 : 300, { l: 44, r: 12, t: 30, b: 26 });
  const actual = B.flatMap(b => b.actual), forecast = B.flatMap(b => b.forecast);
  const sc = niceScale(Math.min(...actual, ...forecast) * 0.97, Math.max(...actual, ...forecast) * 1.02, small ? 3 : 4);
  const x = j => fr.x0 + (fr.x1 - fr.x0) * j / (n - 1), y = v => fr.y1 - (fr.y1 - fr.y0) * (v - sc.lo) / (sc.hi - sc.lo);
  yAxis(fr, sc, y);
  const xs = Array.from({ length: n }, (_, j) => x(j));
  let right = -Infinity;
  B.forEach((b, k) => {
    const x0 = k ? (x(k * H - 1) + x(k * H)) / 2 : fr.x0;
    if (k) s("line", { class: "zone-edge", x1: x0, x2: x0, y1: fr.y0 - 22, y2: fr.y1 }, fr.svg);
    const label = s("text", { class: "zone-sub", x: x0 + (k ? 6 : 0), y: fr.y0 - 12 }, fr.svg);
    fitText(label, [L(`Prognoza z ${dNum(day(b.origin - 1, 6))}`, `Forecast made on ${dNum(day(b.origin - 1, 6))}`), dNum(day(b.origin - 1, 6)), ""], (fr.x1 - fr.x0) / B.length - 10);
    const tick = s("text", { x: x0 + (k ? 6 : 0), y: fr.y1 + 18, text: dNum(day(b.origin)) }, fr.svg);
    if (x0 < right + 8) tick.remove(); else right = x0 + tick.getComputedTextLength();
  });
  s("path", { class: "l-past", d: line(xs, actual.map(y)) }, fr.svg);
  s("path", { class: "l-plan", d: line(xs, forecast.map(y)) }, fr.svg);
  hover(fr, n, j => x(j), (j, evt) => {
    const b = B[Math.floor(j / H)], w = j % H;
    showTip(evt, weekRange(b.origin + w), [
      [L("Sprzedaż", "Sales"), F.units(b.actual[w]), "dot-past"],
      [L("Prognoza sprzed roku", "Forecast a year ahead"), F.units(b.forecast[w]), "dot-plan"],
      [L("Różnica", "Difference"), b.actual[w] > 0 ? F.signed(b.forecast[w] / b.actual[w] - 1, v => F.pct(v, 1)) : DASH],
    ], [L(`prognoza z ${dNum(day(b.origin - 1, 6))}, ${w + 1}. tydzień naprzód`, `forecast made on ${dNum(day(b.origin - 1, 6))}, week ${w + 1} ahead`), eventsOf(b.origin + w).join(", ")].filter(Boolean).join(". "));
    return [[y(b.actual[w]), "past"], [y(b.forecast[w]), "plan"]];
  });
  fr.svg.setAttribute("aria-label", L("Sprawdzian: prognoza sprzed roku i rzeczywista sprzedaż", "Back-test: forecast a year ahead and actual sales"));
}

/* Where a product's history has periods without a single sale: counted from its first sale on. */
function productGaps(i) {
  const hist = P.history[i], first = hist.findIndex(v => v > 0);
  if (first < 0 || P.first_week[i] >= T) return null;
  return { first, week: P.first_week[i], periods: hist.length - first, empty: hist.slice(first).filter(v => v === 0).length };
}
/* One product: the whole past and the plan year in four-week totals. A period without a sale after the first one
   is real (the product was not on the shelf, or nobody bought it); it gets a mark on the axis instead of an empty space. */
function productChart(el, i) {
  const step = R.data.history_step, hist = P.history[i], np = hist.length, nf_ = H / step;
  const plan = Array.from({ length: nf_ }, (_, k) => P.weekly[i].slice(k * step, k * step + step).reduce((a, b) => a + b, 0) / 100);
  const n = np + nf_, fr = plotFrame(el, 230, { l: 40, r: 6, t: 30, b: 24 });
  const sc = niceScale(0, Math.max(1, ...hist, ...plan) * 1.05, 3);
  const bw = (fr.x1 - fr.x0) / n, x = j => fr.x0 + bw * j, y = v => fr.y1 - (fr.y1 - fr.y0) * (v - sc.lo) / (sc.hi - sc.lo);
  const start = T - np * step, gaps = productGaps(i);
  s("rect", { class: "zone", x: x(np), y: fr.y0 - 26, width: fr.x1 - x(np) + 4, height: fr.y1 - fr.y0 + 26, rx: 8 }, fr.svg);
  yAxis(fr, sc, y);
  s("text", { class: "past-title", x: fr.x0, y: fr.y0 - 10, text: L("Przeszłość", "The past") }, fr.svg);
  s("text", { class: "zone-title", x: x(np) + 5, y: fr.y0 - 10, text: L("Plan", "Plan") }, fr.svg);
  for (let yr = D0.getUTCFullYear() + 1; yr <= day(T + H - 1).getUTCFullYear(); yr++) {
    const j = ((Date.UTC(yr, 0, 1) - D0.getTime()) / (7 * 864e5) - start) / step;
    if (j > 0 && j < n) s("text", { x: x(j), y: fr.y1 + 16, text: String(yr) }, fr.svg);
  }
  const vals = [...hist, ...plan], empty = j => j < np && gaps != null && j > gaps.first && vals[j] === 0;
  vals.forEach((v, j) => {
    if (empty(j)) { s("rect", { class: "bar-none", x: x(j) + 0.6, y: fr.y1 - 3, width: Math.max(1, bw - 1.2), height: 3, rx: 1 }, fr.svg); return; }
    const top = y(v);
    s("rect", { class: j < np ? "bar-past" : "bar-plan", x: x(j) + 0.6, y: top, width: Math.max(1, bw - 1.2), height: Math.max(0, fr.y1 - top), rx: Math.min(2, bw / 3) }, fr.svg);
  });
  hover(fr, n, j => x(j) + bw / 2, (j, evt) => {
    const w0 = start + j * step;
    showTip(evt, `${dNum(day(w0))} ${DASH} ${dNum(day(w0 + step - 1, 6))}`, [[j < np ? L("Sprzedaż", "Sales") : L("Plan", "Plan"), F.units(vals[j]), j < np ? "dot-past" : "dot-plan"]],
      empty(j) ? L(`${step} tygodnie bez sprzedaży`, `${step} weeks without a sale`) : L(`suma ${step} tygodni`, `total of ${step} weeks`));
    return [];
  });
  fr.svg.setAttribute("aria-label", L(`Sprzedaż i plan produktu ${P.id[i]}`, `Sales and plan of product ${P.id[i]}`));
}
/* Change against last year as a small bar around zero; the widest bar of the table has `ref` units. */
function deltaBar(v, ref) {
  const svg = s("svg", { viewBox: "0 0 48 10", "aria-hidden": "true" });
  const w = ref > 0 ? Math.min(22, Math.abs(v) / ref * 22) : 0;
  if (w > 0.4) s("rect", { x: v < 0 ? 24 - w : 24, y: 2, width: w, height: 6, rx: 2, fill: `var(--${v < 0 ? "less" : "more"})` }, svg);
  s("line", { class: "zero", x1: 24, x2: 24, y1: 0, y2: 10 }, svg);
  return svg;
}

/* ---------------------------------------------------------------- drawer */
const drawer = $("drawer"), veil = $("veil");
let drawerStack = [], lastFocus = null;
function paintDrawer() {
  const cfg = drawerStack[drawerStack.length - 1];
  $("drKind").className = "kind" + (cfg.kind === "i" ? " i" : "");
  $("drKind").textContent = cfg.kind === "i" ? "i" : cfg.kind === "q" ? "?" : "";
  $("drKind").style.display = cfg.kind ? "" : "none";
  $("drTitle").textContent = cfg.title;
  $("drSub").textContent = cfg.sub || "";
  const back = drawerStack.length > 1 && h("button", { class: "back", onclick: () => { drawerStack.pop(); paintDrawer(); } }, icon("back", 16), L("Wróć", "Back"));
  fill($("drBody"), ...[back, ...cfg.body()].flat(3).filter(Boolean));
  $("drBody").scrollTop = 0;
}
function openDrawer(cfg, push = false) {
  if (!drawer.classList.contains("on")) lastFocus = document.activeElement;
  drawerStack = push && drawer.classList.contains("on") ? [...drawerStack, cfg] : [cfg];
  paintDrawer();
  drawer.classList.add("on"); veil.classList.add("on"); drawer.setAttribute("aria-hidden", "false");
  hideTip();
  $("drClose").focus({ preventScroll: true });
}
function closeDrawer() {
  drawer.classList.remove("on"); veil.classList.remove("on"); drawer.setAttribute("aria-hidden", "true");
  drawerStack = [];
  if (lastFocus && document.contains(lastFocus)) lastFocus.focus({ preventScroll: true });
}
veil.addEventListener("click", closeDrawer);
$("drClose").addEventListener("click", closeDrawer);
document.addEventListener("keydown", e => { if (e.key === "Escape" && drawer.classList.contains("on")) closeDrawer(); });

const para = html => h("p", { html });
const formula = html => h("div", { class: "formula", html });
const head3 = text => h("h3", { text });
const dots = items => h("ul", { class: "dots" }, ...items.map(t => h("li", { html: t })));
function simpleTable(headers, rows, leftCols = 1, cls = "plain") {
  return h("div", { class: "scroll-x" }, h("table", { class: cls },
    h("thead", {}, h("tr", {}, ...headers.map((t, j) => h("th", { class: j < leftCols ? "l" : null, text: t })))),
    h("tbody", {}, ...rows.map(r => h("tr", {}, ...r.map((c, j) => h("td", { class: j < leftCols ? "l" : null }, c)))))));
}
/* ---------------------------------------------------------------- equations
   A small formula language (a subset of TeX) turned into plain HTML: no library, nothing from the network.
   _{..} ^{..}  \frac{..}{..}  \sum_{..}^{..}  \text{..}  \hat{y} \tilde{y} \bar{..}  \exp \ln \min \max  Greek letters and a few symbols.
   A formula that cannot be read throws: a broken equation must fail a test, not reach the reader. */
const TEX_SYMBOLS = { alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", kappa: "κ", lambda: "λ", mu: "μ", nu: "ν", pi: "π", rho: "ρ", sigma: "σ", tau: "τ",
  cdot: "·", times: "×", le: "≤", ge: "≥", approx: "≈", in: "∈", ne: "≠", ldots: "…", to: "→" };
const TEX_WORDS = ["exp", "ln", "min", "max", "sin", "cos"];
const TEX_ACCENTS = { hat: { y: "ŷ", Y: "Ŷ" }, tilde: { y: "ỹ" } };
function tex(src) {
  let k = 0;
  const letter = c => /[A-Za-z]/.test(c || ""), digit = c => /[0-9]/.test(c || "");
  const span = (cls, text) => h("span", { class: cls, text });
  const fail = what => { throw new Error(`formula: ${what} in ${src}`); };
  function scripts(base) {
    let lo = null, hi = null;
    for (;;) { if (src[k] === "_") { k++; lo = group(); } else if (src[k] === "^") { k++; hi = group(); } else break; }
    if (lo && hi) return [...base, h("span", { class: "ss" }, h("span", {}, ...hi), h("span", {}, ...lo))];
    return lo ? [...base, h("sub", {}, ...lo)] : hi ? [...base, h("sup", {}, ...hi)] : base;
  }
  function group() {
    if (src[k] !== "{") return atom(true);
    k++;
    const nodes = sequence("}");
    k++;
    return nodes;
  }
  function sequence(end) {
    const nodes = [];
    while (k < src.length && src[k] !== end) nodes.push(...atom(false, nodes));
    if (end && src[k] !== end) fail("missing " + end);
    return nodes;
  }
  function atom(single, before = []) {
    const c = src[k], done = nodes => (single ? nodes : scripts(nodes));
    if (c === "\\") {
      k++;
      let name = "";
      while (letter(src[k])) name += src[k++];
      if (!name) return src[k++] === "," ? [span("sp", "")] : fail("unknown escape");
      if (name === "frac") { const a = group(), b = group(); return done([h("span", { class: "mf" }, h("span", {}, ...a), h("span", {}, ...b))]); }
      if (name === "sum") {
        let lo = [], hi = [];
        for (;;) { if (src[k] === "_") { k++; lo = group(); } else if (src[k] === "^") { k++; hi = group(); } else break; }
        if (!lo.length && !hi.length) return [span("big1", "∑")];
        return [h("span", { class: "mb" }, h("span", { class: "lim" }, ...hi), span("big", "∑"), h("span", { class: "lim" }, ...lo))];
      }
      if (name === "text") {
        const end = src.indexOf("}", k);
        if (src[k] !== "{" || end < 0) fail("\\text without braces");
        const words = src.slice(k + 1, end);
        k = end + 1;
        return done([span("mt", words)]);
      }
      if (name === "quad") return [span("sp wide", "")];
      if (name === "bar") return done([h("span", { class: "bar" }, ...group())]);
      if (TEX_ACCENTS[name]) {
        const braced = src[k] === "{", ch = src[braced ? k + 1 : k], out = TEX_ACCENTS[name][ch];
        if (!out) fail(`\\${name} over ${ch}`);
        k += braced ? 3 : 1;
        return done([h("i", { text: out })]);
      }
      if (TEX_WORDS.includes(name)) {
        if (src[k] !== "_") return done([span("mfn", name)]);
        k++;  // "max" or "min" over a set: the set goes under the word, as under a sum
        return [h("span", { class: "mb word" }, h("span", { class: "lim" }), span("mfn", name), h("span", { class: "lim" }, ...group()))];
      }
      if (name in TEX_SYMBOLS) { const t = TEX_SYMBOLS[name]; return /[α-ω]/.test(t) ? done([h("i", { text: t })]) : [span("mo", t)]; }
      return fail("unknown \\" + name);
    }
    if (c === "{") return done(group());
    if (letter(c)) { k++; return done([h("i", { text: c })]); }
    if (digit(c)) {
      let t = "";
      while (digit(src[k]) || (/[., ]/.test(src[k] || "") && digit(src[k + 1]))) t += src[k++];
      return done([span("mn", t)]);
    }
    k++;
    if (c === " ") return [];
    if (c === "}" || c === "_" || c === "^") return fail("stray " + c);
    if ("=+<>".includes(c)) return [span("mo", c)];
    if (c === "-") {
      const prev = before[before.length - 1], unary = !prev || (prev.classList && prev.classList.contains("mo")) || prev.textContent === "(";
      return [span(unary ? "mu" : "mo", MINUS)];
    }
    if (c === ",") return [span("cm", ",")];
    return done([document.createTextNode(c)]);
  }
  return h("span", { class: "tex" }, ...sequence(null));
}
/* One displayed equation; several rows are set one under another. */
const eq = (...rows) => h("div", { class: "eq", role: "math" }, ...rows.map(r => h("div", {}, tex(r))));
/* What the symbols of an equation stand for: [[formula, text], ...]. */
const where = pairs => h("dl", { class: "where" }, ...pairs.flatMap(([symbol, text]) => [h("dt", {}, tex(symbol)), h("dd", { html: text })]));

const facts = (items, cls = "") => h("div", { class: "facts " + cls }, ...items.filter(Boolean).map(([label, value, note]) =>
  h("div", {}, h("span", { text: label }), h("b", { class: "num", text: value }), note && h("small", { text: note }))));
