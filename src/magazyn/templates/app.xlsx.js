"use strict";
/* Magazyn: the purchase list month by month, written as an Excel workbook in the browser.
   No library and no network: the workbook parts are built as text and zipped here.
   The quantities come from the results (plan_months, last_months); the script only adds them up
   and turns units into money with the price and the margin set by the user. */

/* ---------------------------------------------------------------- months of the plan year */
const MONTHS = R.data.months;
const monthDay = (m, edge) => iso(MONTHS[m][edge]);
const monthName = m => { const d = monthDay(m, "start"); return `${L(NAMES.months.nom[d.getUTCMonth()], NAMES.months.long[d.getUTCMonth()])} ${d.getUTCFullYear()}`; };
const monthPeriod = m => `${monthDay(m, "start").getUTCDate()}${DASH}${dLong(monthDay(m, "end"))}`;
const planIds = () => { const ids = []; for (let i = 0; i < N; i++) if (P.status[i] !== 2) ids.push(i); return ids; };
/* Purchase cost of a quantity: units x shelf price x (1 - margin). It is kept in millionths of a dollar,
   as a whole number, so that rows and totals are exact and no rounding of single rows builds up. */
const COST_UNIT = 1e6;
const costOf = (i, units) => units * Math.round(P.price[i] * 100) * (10000 - Math.round(state.margin * 10000));
function monthTotals(m, ids = planIds()) {
  let plan = 0, last = 0, cost = 0;
  for (const i of ids) { plan += P.plan_months[i][m]; last += P.last_months[i][m]; cost += costOf(i, P.plan_months[i][m]); }
  return { plan, last, change: plan - last, cost: cost / COST_UNIT, costExact: cost };
}
const markOf = i => (P.status[i] === 1 ? "new" : ["less", "same", "more"][dirOf(i) + 1]);
const MARKS = {
  less: () => L("▼ zamów mniej", "▼ order less"), more: () => L("▲ zamów więcej", "▲ order more"),
  same: () => L("= bez zmian", "= no change"), new: () => L("● nowy", "● new"),
};

/* ---------------------------------------------------------------- workbook parts */
const XL_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const XL_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const XL_PKG = "http://schemas.openxmlformats.org/package/2006";
const XL_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
const xlEsc = t => String(t).replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
const xlCol = n => { let name = ""; for (n += 1; n > 0; n = Math.floor((n - 1) / 26)) name = String.fromCharCode(65 + (n - 1) % 26) + name; return name; };
const xlQuote = name => `'${name.replace(/'/g, "''")}'`;

/* Cell styles of the workbook. The index of a style is its position in XL_STYLES. */
const XL_FONTS = {
  text: '<sz val="11"/><color rgb="FF0D1424"/>', bold: '<b/><sz val="11"/><color rgb="FF0D1424"/>',
  grey: '<sz val="11"/><color rgb="FF8891A3"/>', boldGrey: '<b/><sz val="11"/><color rgb="FF8891A3"/>',
  title: '<b/><sz val="14"/><color rgb="FF0D1424"/>', note: '<sz val="9"/><color rgb="FF68728A"/>',
  less: '<b/><sz val="11"/><color rgb="FF0A7568"/>', more: '<b/><sz val="11"/><color rgb="FFB44D12"/>', fresh: '<b/><sz val="11"/><color rgb="FF1F6FD6"/>',
};
const XL_FILLS = { none: null, head: "FFF1F3F7", less: "FFE1F3F0", more: "FFFCEDE3", fresh: "FFE9F1FC", plan: "FFF0F5FD" };
const XL_SIGNED = 164;  // number format "+1 234;-1 234;0", the first id free for custom formats
const XL_STYLES = {
  plain: { font: "text" }, title: { font: "title" }, note: { font: "note" },
  head: { font: "bold", fill: "head", border: 1, align: '<alignment vertical="center" wrapText="1"/>' },
  headNum: { font: "bold", fill: "head", border: 1, align: '<alignment horizontal="right" vertical="center" wrapText="1"/>' },
  less: { font: "less", fill: "less" }, more: { font: "more", fill: "more" }, same: { font: "text" }, new: { font: "fresh", fill: "fresh" },
  plan: { font: "bold", fill: "plan", fmt: 3 }, last: { font: "grey", fmt: 3 }, change: { font: "text", fmt: XL_SIGNED },
  price: { font: "text", fmt: 4 }, cost: { font: "text", fmt: 4 },
  sumLabel: { font: "bold" }, sumPlan: { font: "bold", fmt: 3 }, sumLast: { font: "boldGrey", fmt: 3 }, sumChange: { font: "bold", fmt: XL_SIGNED }, sumCost: { font: "bold", fmt: 4 },
};
const XL_STYLE_ID = Object.fromEntries(Object.keys(XL_STYLES).map((k, n) => [k, n]));

function xlStylesXml() {
  const fonts = Object.keys(XL_FONTS), fills = Object.keys(XL_FILLS);
  const fontXml = fonts.map(k => `<font>${XL_FONTS[k]}<name val="Calibri"/><family val="2"/></font>`).join("");
  // the first two fills are fixed by the file format: none and the 12.5% grey pattern
  const fillXml = ['<fill><patternFill patternType="none"/></fill>', '<fill><patternFill patternType="gray125"/></fill>',
    ...fills.slice(1).map(k => `<fill><patternFill patternType="solid"><fgColor rgb="${XL_FILLS[k]}"/><bgColor indexed="64"/></patternFill></fill>`)].join("");
  const xfs = Object.values(XL_STYLES).map(st => {
    const fill = st.fill ? fills.indexOf(st.fill) + 1 : 0;
    return `<xf numFmtId="${st.fmt || 0}" fontId="${fonts.indexOf(st.font)}" fillId="${fill}" borderId="${st.border || 0}" xfId="0" applyFont="1"`
      + `${st.fmt ? ' applyNumberFormat="1"' : ""}${fill ? ' applyFill="1"' : ""}${st.border ? ' applyBorder="1"' : ""}${st.align ? ` applyAlignment="1">${st.align}</xf>` : "/>"}`;
  }).join("");
  return `${XL_HEAD}<styleSheet xmlns="${XL_MAIN}">`
    + `<numFmts count="1"><numFmt numFmtId="${XL_SIGNED}" formatCode="+#,##0;-#,##0;0"/></numFmts>`
    + `<fonts count="${fonts.length}">${fontXml}</fonts><fills count="${fills.length + 1}">${fillXml}</fills>`
    + '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
    + '<border><left/><right/><top/><bottom style="thin"><color rgb="FFC9D0DC"/></bottom><diagonal/></border></borders>'
    + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    + `<cellXfs count="${Object.keys(XL_STYLES).length}">${xfs}</cellXfs>`
    + '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>';
}

/* A cell is null (empty), [value, style] or { f: formula, v: value the formula gives, s: style }. */
function xlCell(cell, ref) {
  if (cell == null) return "";
  const style = XL_STYLE_ID[Array.isArray(cell) ? cell[1] : cell.s];
  if (!Array.isArray(cell)) return `<c r="${ref}" s="${style}"><f>${xlEsc(cell.f)}</f><v>${cell.v}</v></c>`;
  const v = cell[0];
  if (v == null) return `<c r="${ref}" s="${style}"/>`;
  if (typeof v === "number") return `<c r="${ref}" s="${style}"><v>${v}</v></c>`;
  // spaces at the ends of a text survive only when the file says so
  return `<c r="${ref}" s="${style}" t="inlineStr"><is><t${/^\s|\s$/.test(v) ? ' xml:space="preserve"' : ""}>${xlEsc(v)}</t></is></c>`;
}
/* `sheet`: { rows, widths, freeze (rows kept on screen), filter (header row of the table, 1-based), selected } */
function xlSheetXml(sheet) {
  const last = sheet.rows.length, width = Math.max(...sheet.rows.map(r => r.length));
  const body = sheet.rows.map((row, r) => (row.some(c => c != null) ? `<row r="${r + 1}">${row.map((c, k) => xlCell(c, xlCol(k) + (r + 1))).join("")}</row>` : "")).join("");
  const top = sheet.freeze ? `<pane ySplit="${sheet.freeze}" topLeftCell="A${sheet.freeze + 1}" activePane="bottomLeft" state="frozen"/>`
    + `<selection pane="bottomLeft" activeCell="A${sheet.freeze + 1}" sqref="A${sheet.freeze + 1}"/>` : "";
  return `${XL_HEAD}<worksheet xmlns="${XL_MAIN}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>`
    + `<dimension ref="A1:${xlCol(width - 1)}${last}"/>`
    + `<sheetViews><sheetView${sheet.selected ? ' tabSelected="1"' : ""} workbookViewId="0">${top}</sheetView></sheetViews>`
    + '<sheetFormatPr defaultRowHeight="15"/>'
    + `<cols>${sheet.widths.map((w, k) => `<col min="${k + 1}" max="${k + 1}" width="${w}" customWidth="1"/>`).join("")}</cols>`
    + `<sheetData>${body}</sheetData>`
    + (sheet.filter ? `<autoFilter ref="A${sheet.filter}:${xlCol(width - 1)}${last}"/>` : "")
    + '<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
    + '<pageSetup orientation="portrait" fitToWidth="1" fitToHeight="0"/></worksheet>';
}
function xlParts(sheets) {
  const names = sheets.map(sh => sh.name);
  const tables = sheets.map((sh, k) => (sh.filter ? { k, ref: `${xlQuote(sh.name)}!$A$${sh.filter}:$${xlCol(Math.max(...sh.rows.map(r => r.length)) - 1)}$${sh.rows.length}`, head: `${xlQuote(sh.name)}!$${sh.filter}:$${sh.filter}` } : null)).filter(Boolean);
  const defined = [...tables.map(t => `<definedName name="_xlnm._FilterDatabase" localSheetId="${t.k}" hidden="1">${xlEsc(t.ref)}</definedName>`),
    ...tables.map(t => `<definedName name="_xlnm.Print_Titles" localSheetId="${t.k}">${xlEsc(t.head)}</definedName>`)].join("");
  return [
    { name: "[Content_Types].xml", text: `${XL_HEAD}<Types xmlns="${XL_PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>`
      + '<Default Extension="xml" ContentType="application/xml"/>'
      + '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
      + names.map((_, k) => `<Override PartName="/xl/worksheets/sheet${k + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`).join("")
      + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>' },
    { name: "_rels/.rels", text: `${XL_HEAD}<Relationships xmlns="${XL_PKG}/relationships"><Relationship Id="rId1" Type="${XL_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>` },
    { name: "xl/workbook.xml", text: `${XL_HEAD}<workbook xmlns="${XL_MAIN}" xmlns:r="${XL_REL}"><bookViews><workbookView/></bookViews>`
      + `<sheets>${names.map((n, k) => `<sheet name="${xlEsc(n)}" sheetId="${k + 1}" r:id="rId${k + 1}"/>`).join("")}</sheets>`
      + (defined ? `<definedNames>${defined}</definedNames>` : "") + '<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>' },
    { name: "xl/_rels/workbook.xml.rels", text: `${XL_HEAD}<Relationships xmlns="${XL_PKG}/relationships">`
      + names.map((_, k) => `<Relationship Id="rId${k + 1}" Type="${XL_REL}/worksheet" Target="worksheets/sheet${k + 1}.xml"/>`).join("")
      + `<Relationship Id="rId${names.length + 1}" Type="${XL_REL}/styles" Target="styles.xml"/></Relationships>` },
    { name: "xl/styles.xml", text: xlStylesXml() },
    ...sheets.map((sh, k) => ({ name: `xl/worksheets/sheet${k + 1}.xml`, text: xlSheetXml(sh) })),
  ];
}

/* ---------------------------------------------------------------- zip container */
const XL_CRC = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; table[n] = c >>> 0; }
  return table;
})();
function xlCrc(bytes) { let c = 0xFFFFFFFF; for (let k = 0; k < bytes.length; k++) c = XL_CRC[(c ^ bytes[k]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; }
async function xlDeflate(bytes) {
  if (typeof CompressionStream === "undefined") return null;  // older browsers: the parts are stored as they are
  try { return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate-raw"))).arrayBuffer()); } catch (e) { return null; }
}
async function xlZip(parts) {
  const encoder = new TextEncoder(), chunks = [], directory = [];
  const now = new Date();
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  let offset = 0;
  for (const part of parts) {
    const name = encoder.encode(part.name), raw = encoder.encode(part.text), packed = await xlDeflate(raw);
    const stored = !packed || packed.length >= raw.length, data = stored ? raw : packed, crc = xlCrc(raw);
    const fields = (view, at) => {  // the fields that the local header and the directory entry share
      view.setUint16(at, 20, true); view.setUint16(at + 2, 0, true); view.setUint16(at + 4, stored ? 0 : 8, true);
      view.setUint16(at + 6, time, true); view.setUint16(at + 8, date, true); view.setUint32(at + 10, crc, true);
      view.setUint32(at + 14, data.length, true); view.setUint32(at + 18, raw.length, true); view.setUint16(at + 22, name.length, true);
    };
    const local = new DataView(new ArrayBuffer(30)), entry = new DataView(new ArrayBuffer(46));
    local.setUint32(0, 0x04034b50, true); fields(local, 4);
    entry.setUint32(0, 0x02014b50, true); entry.setUint16(4, 20, true); fields(entry, 6); entry.setUint32(42, offset, true);
    chunks.push(local.buffer, name, data); directory.push(entry.buffer, name);
    offset += 30 + name.length + data.length;
  }
  const size = directory.reduce((a, b) => a + b.byteLength, 0), end = new DataView(new ArrayBuffer(22));
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, parts.length, true); end.setUint16(10, parts.length, true);
  end.setUint32(12, size, true); end.setUint32(16, offset, true);
  return new Blob([...chunks, ...directory, end.buffer], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
}

/* ---------------------------------------------------------------- the purchase list */
const LIST_HEAD = 5;  // row of the column titles in a month's sheet; the products start below it
function monthSheet(m, ids, selected) {
  const first = LIST_HEAD + 1, last = LIST_HEAD + ids.length, tot = monthTotals(m, ids);
  const sub = (col, value, s) => ({ f: `SUBTOTAL(109,${col}${first}:${col}${last})`, v: value, s });
  const rows = [
    [[L(`Lista zakupów: ${monthName(m)}`, `Purchase list: ${monthName(m)}`), "title"]],
    [[L(`${storeLine()} · ${monthPeriod(m)} · koszt zakupu przy marży brutto ${F.pct(state.margin)} · szare liczby: sprzedaż w tych samych tygodniach rok wcześniej`,
      `${storeLine()} · ${monthPeriod(m)} · purchase cost at a gross margin of ${F.pct(state.margin)} · grey figures: units sold in the same weeks a year earlier`), "note"]],
    [[L("Razem (widoczne wiersze)", "Total (visible rows)"), "sumLabel"], null, null, sub("D", tot.plan, "sumPlan"), sub("E", tot.last, "sumLast"), sub("F", tot.change, "sumChange"), null, sub("H", tot.cost, "sumCost")],
    [],
    [[L("Dział", "Department"), "head"], [L("Produkt", "Product"), "head"], [L("Zalecenie na rok", "Recommendation for the year"), "head"],
      [L("Do zamówienia (szt.)", "To order (units)"), "headNum"], [L("Rok wcześniej (szt.)", "A year earlier (units)"), "headNum"], [L("Zmiana (szt.)", "Change (units)"), "headNum"],
      [L("Cena (USD)", "Price (USD)"), "headNum"], [L("Koszt zakupu (USD)", "Purchase cost (USD)"), "headNum"]],
  ];
  for (const i of ids) {
    const plan = P.plan_months[i][m], before = P.last_months[i][m], mark = markOf(i);
    rows.push([[deptName(DEPTS[P.dept[i]]), "plain"], [P.id[i], "plain"], [MARKS[mark](), mark], [plan, "plan"], [before, "last"], [plan - before, "change"],
      [P.price[i], "price"], [costOf(i, plan) / COST_UNIT, "cost"]]);
  }
  return { name: monthName(m), rows, widths: [16, 19, 24, 15, 15, 12, 11, 15], freeze: LIST_HEAD, filter: LIST_HEAD, selected };
}
function summarySheet(months, ids) {
  const sum = summarize(), first = LIST_HEAD + 1, last = LIST_HEAD + ids.length, top = 5, end = top + months.length - 1;
  const fresh = sum.fresh.reduce((a, i) => a + P.last_year[i], 0);
  const total = months.map(m => monthTotals(m, ids)).reduce((a, t) => ({ plan: a.plan + t.plan, last: a.last + t.last, change: a.change + t.change, cost: a.cost + t.costExact }), { plan: 0, last: 0, change: 0, cost: 0 });
  const from = (m, col, value, s) => ({ f: `SUM(${xlQuote(monthName(m))}!${col}${first}:${col}${last})`, v: value, s });
  const all = (col, value, s) => ({ f: `SUM(${col}${top}:${col}${end})`, v: value, s });
  const rows = [
    [[L(`Lista zakupów na rok planu: ${PERIOD.plan()}`, `Purchase list for the plan year: ${PERIOD.plan()}`), "title"]],
    [[L(`${storeLine()} · ${nProducts(ids.length)} · koszt zakupu przy marży brutto ${F.pct(state.margin)} · Magazyn`, `${storeLine()} · ${nProducts(ids.length)} · purchase cost at a gross margin of ${F.pct(state.margin)} · Magazyn`), "note"]],
    [],
    [[L("Miesiąc", "Month"), "head"], [L("Okres", "Period"), "head"], [L("Do zamówienia (szt.)", "To order (units)"), "headNum"], [L("Rok wcześniej (szt.)", "A year earlier (units)"), "headNum"],
      [L("Zmiana (szt.)", "Change (units)"), "headNum"], [L("Koszt zakupu (USD)", "Purchase cost (USD)"), "headNum"]],
    ...months.map(m => { const t = monthTotals(m, ids); return [[monthName(m), "plain"], [monthPeriod(m), "plain"], from(m, "D", t.plan, "plan"), from(m, "E", t.last, "last"), from(m, "F", t.change, "change"), from(m, "H", t.cost, "cost")]; }),
    [[L("Razem", "Total"), "sumLabel"], null, all("C", total.plan, "sumPlan"), all("D", total.last, "sumLast"), all("E", total.change, "sumChange"), all("F", total.cost / COST_UNIT, "sumCost")],
    [],
    [[L("Oznaczenia", "Markings"), "sumLabel"]],
    [[MARKS.less(), "less"], [L(`${nProducts(sum.less.ids.length)}: plan na rok niższy niż sprzedaż rok wcześniej`, `${nProducts(sum.less.ids.length)}: the yearly plan is below the sales of the year before`), "plain"]],
    [[MARKS.more(), "more"], [L(`${nProducts(sum.more.ids.length)}: plan na rok wyższy niż sprzedaż rok wcześniej`, `${nProducts(sum.more.ids.length)}: the yearly plan is above the sales of the year before`), "plain"]],
    [[MARKS.same(), "same"], [L(`${nProducts(sum.same.ids.length)}: na rok tyle samo co rok wcześniej; miesiące układają się według nowego kalendarza`, `${nProducts(sum.same.ids.length)}: the same yearly quantity as the year before; the months follow the new calendar`), "plain"]],
    [[MARKS.new(), "new"], [L(`${nProducts(sum.fresh.length)}: w sprzedaży krócej niż rok, zamów według prognozy`, `${nProducts(sum.fresh.length)}: on sale for less than a year, order by the forecast`), "plain"]],
    [],
    [[L("Szare liczby to sprzedaż w tych samych tygodniach rok wcześniej. Tydzień, który przechodzi przez granicę miesięcy, jest dzielony według liczby dni.",
      "Grey figures are the units sold in the same weeks a year earlier. A week that crosses the end of a month is divided by its days."), "note"]],
    [[L("Ilości w miesiącach są w pełnych sztukach i sumują się do planu rocznego każdego produktu.", "The monthly quantities are whole units and add up to each product's yearly plan."), "note"]],
    [[L(`Rok wcześniej obejmuje też nowe produkty (${F.int(fresh)} szt.); porównanie roczne w aplikacji liczy tylko produkty z pełnym rokiem sprzedaży.`,
      `The year earlier includes the new products (${F.int(fresh)} units); the yearly comparison in the app counts only products with a full year of sales.`), "note"]],
  ];
  return { name: L("Podsumowanie", "Summary"), rows, widths: [22, 30, 15, 15, 12, 15], selected: true };
}
/* The workbook: a summary and one sheet per month, or the sheet of one month when `only` is given. */
async function purchaseWorkbook(only = null) {
  const ids = planIds();
  if (only != null) return xlZip(xlParts([monthSheet(only, ids, true)]));
  const months = MONTHS.map((_, m) => m);
  return xlZip(xlParts([summarySheet(months, ids), ...months.map(m => monthSheet(m, ids, false))]));
}
const purchaseFile = (only = null) => `magazyn-${R.meta.store}-lista-zakupow${only == null ? "" : "-" + MONTHS[only].key}.xlsx`;
let purchaseBusy = false;
async function downloadPurchaseList(only = null) {
  if (purchaseBusy) return;
  purchaseBusy = true;
  try {
    const blob = await purchaseWorkbook(only), a = h("a", { href: URL.createObjectURL(blob), download: purchaseFile(only) });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  } finally { purchaseBusy = false; }
}
