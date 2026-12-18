// Document extraction + validation, browser port of pipeline/extractor.py.
// Same rules: lab report / invoice text -> structured JSON -> validation
// flags -> human review queue for doubtful fields.
"use strict";

const TEST_CATALOG = {
  "Hemoglobin": "g/dL", "WBC": "x10^9/L", "Platelets": "x10^9/L",
  "Glucose": "mg/dL", "HbA1c": "%", "Creatinine": "mg/dL", "Urea": "mg/dL",
  "ALT": "U/L", "AST": "U/L", "Cholesterol": "mg/dL", "Triglycerides": "mg/dL",
  "Sodium": "mmol/L", "Potassium": "mmol/L", "Calcium": "mg/dL",
  "TSH": "mIU/L", "Vitamin D": "ng/mL", "Ferritin": "ng/mL",
  "ESR": "mm/hr", "CRP": "mg/L", "Bilirubin": "mg/dL"
};
const ALIASES = { "hb": "Hemoglobin", "wbc count": "WBC", "platelet count": "Platelets",
  "plt": "Platelets", "fasting glucose": "Glucose", "blood sugar": "Glucose",
  "sgpt": "ALT", "sgot": "AST", "total cholesterol": "Cholesterol",
  "vit d": "Vitamin D", "25-oh vitamin d": "Vitamin D",
  "total bilirubin": "Bilirubin", "serum creatinine": "Creatinine" };
const MONTHS = { jan:1, feb:2, mar:3, apr:4, may:5, jun:6, jul:7, aug:8, sep:9, oct:10, nov:11, dec:12 };
const UNIT_RE = "(?:x10\\^9/L|g/dL|mg/dL|mmol/L|ng/mL|mIU/L|mm/hr|mg/L|U/L|%)";
const VAL_RE = "([<>]?)\\s*([\\d,]+(?:\\.\\d+)?)";

function num(s) { return s == null ? null : parseFloat(String(s).replace(/,/g, "")); }
function moneyClose(a, b) { return a != null && b != null && Math.abs(a - b) <= 0.51; }

function parseDate(s) {
  if (!s) return [null, false];
  s = s.trim().replace(/,$/, "");
  let m, y, mo, d;
  if ((m = s.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/))) { y=+m[1]; mo=+m[2]; d=+m[3]; }
  else if ((m = s.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$/))) { d=+m[1]; mo=+m[2]; y=+m[3]; }
  else if ((m = s.match(/^(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{4})$/)) && MONTHS[m[2].slice(0,3).toLowerCase()]) {
    d=+m[1]; mo=MONTHS[m[2].slice(0,3).toLowerCase()]; y=+m[3];
  } else if ((m = s.match(/^([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})$/)) && MONTHS[m[1].slice(0,3).toLowerCase()]) {
    mo=MONTHS[m[1].slice(0,3).toLowerCase()]; d=+m[2]; y=+m[3];
  } else return [null, false];
  const dt = new Date(Date.UTC(y, mo - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return [null, false];
  return [dt.toISOString().slice(0, 10), true];
}

function lev(a, b) {
  const dp = Array.from({ length: a.length + 1 }, (_, i) => [i]);
  for (let j = 1; j <= b.length; j++) dp[0][j] = j;
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      dp[i][j] = Math.min(dp[i-1][j] + 1, dp[i][j-1] + 1, dp[i-1][j-1] + (a[i-1] === b[j-1] ? 0 : 1));
  return dp[a.length][b.length];
}

function canonicalTest(raw) {
  const key = raw.trim().toLowerCase().replace(/\s+/g, " ");
  for (const name of Object.keys(TEST_CATALOG)) if (key === name.toLowerCase()) return [name, "exact"];
  if (ALIASES[key]) return [ALIASES[key], "alias"];
  let best = null, ratio = 0;
  for (const name of [...Object.keys(TEST_CATALOG), ...Object.keys(ALIASES)]) {
    const r = 1 - lev(key, name.toLowerCase()) / Math.max(key.length, name.length);
    if (r > ratio) { best = name; ratio = r; }
  }
  if (ratio >= 0.75) return [ALIASES[best.toLowerCase()] || best, "fuzzy"];
  return [raw.trim(), "unknown"];
}

function parseLabLine(line) {
  line = line.trim();
  if (!line) return null;
  if (line.includes("|")) {
    const parts = line.split("|").map(p => p.trim());
    if (parts.length < 2) return null;
    const m = parts[1].match(/^([<>]?)([\d,]+(?:\.\d+)?)$/);
    if (!m) return null;
    let ref = null;
    if (parts.length > 3) {
      const rm = parts[3].match(/^([\d.]+)\s*-\s*([\d.]+)$/);
      if (rm) ref = [parseFloat(rm[1]), parseFloat(rm[2])];
    }
    return { raw_name: parts[0], qualifier: m[1] || null, value: num(m[2]),
             unit: parts.length > 2 && parts[2] ? parts[2] : null, ref };
  }
  let m = line.match(new RegExp("^([A-Za-z][A-Za-z0-9 /()\\-]*?)\\s*:\\s*" + VAL_RE +
    "\\s*(" + UNIT_RE + ")?\\s*(?:\\(Ref:?\\s*([\\d.]+)\\s*-\\s*([\\d.]+)\\))?\\s*[HL]?$", "i"));
  if (m) return { raw_name: m[1], qualifier: m[2] || null, value: num(m[3]), unit: m[4] || null,
                  ref: m[5] ? [parseFloat(m[5]), parseFloat(m[6])] : null };
  m = line.match(new RegExp("^([A-Za-z][A-Za-z0-9 /()\\-]*?)\\s+" + VAL_RE +
    "\\s*(" + UNIT_RE + ")?\\s+([\\d.]+)\\s*-\\s*([\\d.]+)\\s*[HL]?$", "i"));
  if (m) return { raw_name: m[1], qualifier: m[2] || null, value: num(m[3]), unit: m[4] || null,
                  ref: [parseFloat(m[5]), parseFloat(m[6])] };
  m = line.match(new RegExp("^([A-Za-z][A-Za-z0-9 /()\\-]*?)\\s+" + VAL_RE +
    "\\s*(" + UNIT_RE + ")?\\s*$", "i"));
  if (m && canonicalTest(m[1])[1] !== "unknown")
    return { raw_name: m[1], qualifier: m[2] || null, value: num(m[3]), unit: m[4] || null, ref: null };
  return null;
}

function makeFlags() {
  const items = [];
  return {
    items,
    add(code, field, message, severity = "review") { items.push({ code, field, message, severity }); },
    reviewQueue() {
      return items.filter(f => f.severity === "review" || f.severity === "error")
                  .map(f => ({ field: f.field, reason: f.message, code: f.code }));
    }
  };
}

function extractLab(text) {
  const flags = makeFlags();
  const lines = text.split(/\r?\n/).filter(l => l.trim());
  const out = { document_type: "lab_report", lab: null, patient: null, age: null,
                sex: null, date: null, tests: [] };
  if (lines.length && !/(patient|invoice|report)/i.test(lines[0])) out.lab = lines[0].trim();
  let rawDate = null;
  for (const line of lines) {
    let m;
    if ((m = line.match(/^(?:Patient(?: Name)?|Name)\s*:\s*(.+)$/i)) && out.patient === null) out.patient = m[1].trim();
    if ((m = line.match(/^Age\s*\/\s*Sex\s*:\s*(\d+)\s*\/\s*([MF])/i))) { out.age = +m[1]; out.sex = m[2].toUpperCase(); }
    if ((m = line.match(/^Age\s*:\s*(\d+)/i)) && out.age === null) out.age = +m[1];
    if ((m = line.match(/^(?:Sex|Gender)\s*:\s*(Male|Female|M|F)\b/i)) && out.sex === null) out.sex = m[1][0].toUpperCase();
    if ((m = line.match(/^(?:Report Date|Sample Date|Date)\s*:\s*(.+)$/i)) && rawDate === null) rawDate = m[1].trim();
    if ((m = line.match(/^Lab(?:oratory)?\s*:\s*(.+)$/i))) out.lab = m[1].trim();
  }
  if (rawDate) {
    const [iso, ok] = parseDate(rawDate);
    if (ok) out.date = iso;
    else flags.add("invalid_date", "date", `Date '${rawDate}' is not a valid calendar date`, "error");
  }
  const seen = {};
  for (const line of lines) {
    const t = parseLabLine(line);
    if (!t) continue;
    const [name, kind] = canonicalTest(t.raw_name);
    const entry = { test: name, value: t.value, qualifier: t.qualifier, unit: t.unit,
                    ref_low: t.ref ? t.ref[0] : null, ref_high: t.ref ? t.ref[1] : null, flag: null };
    if (kind === "fuzzy") flags.add("possible_typo", name,
      `Test name '${t.raw_name}' looks like a typo for '${name}' — confirm before use`);
    if (kind === "unknown") flags.add("unknown_test", name,
      `Test '${t.raw_name}' is not in the known test catalog`, "error");
    if (name in seen) flags.add("duplicate_test", name,
      `'${name}' appears twice (${seen[name]} and ${t.value}) — which value is correct?`, "error");
    seen[name] = t.value;
    if (t.unit === null) flags.add("missing_unit", name, `No unit printed for ${name}`);
    else if (TEST_CATALOG[name] && t.unit.toLowerCase() !== TEST_CATALOG[name].toLowerCase())
      flags.add("unexpected_unit", name, `${name} unit '${t.unit}' differs from expected '${TEST_CATALOG[name]}'`);
    if (t.ref === null) flags.add("missing_reference", name, `No reference range printed for ${name}`);
    else if (t.value !== null) {
      if (t.value < t.ref[0]) { entry.flag = "L";
        flags.add("abnormal_value", name, `${name} ${t.value} is below reference ${t.ref[0]}-${t.ref[1]}`); }
      else if (t.value > t.ref[1]) { entry.flag = "H";
        flags.add("abnormal_value", name, `${name} ${t.value} is above reference ${t.ref[0]}-${t.ref[1]}`); }
      else entry.flag = "N";
    }
    if (t.qualifier) flags.add("censored_value", name,
      `${name} reported as '${t.qualifier}${t.value}' (below/above detection limit), not an exact value`);
    out.tests.push(entry);
  }
  if (out.patient === null) flags.add("missing_patient", "patient", "Patient name missing from report", "error");
  if (rawDate === null) flags.add("missing_date", "date", "Report date missing", "error");
  if (out.age === null) flags.add("missing_age", "age", "Patient age missing");
  out.validation_flags = flags.items;
  out.review_queue = flags.reviewQueue();
  return out;
}

function extractInvoice(text) {
  const flags = makeFlags();
  const lines = text.split(/\r?\n/).filter(l => l.trim());
  const out = { document_type: "invoice", vendor: null, invoice_number: null, date: null,
                currency: null, items: [], subtotal: null, tax_percent: null, tax: null,
                discount: null, total: null };
  if (lines.length && !/invoice/i.test(lines[0])) out.vendor = lines[0].trim();
  let rawDate = null;
  for (const line of lines) {
    let m;
    if ((m = line.match(/^(?:Vendor|Supplier|From)\s*:\s*(.+)$/i))) out.vendor = m[1].trim();
    if ((m = line.match(/^Invoice\s*(?:No\.?|Number|#)\s*:?\s*([A-Za-z0-9\-/]+)/i)) && out.invoice_number === null)
      out.invoice_number = m[1];
    if ((m = line.match(/^(?:Invoice Date|Date)\s*:\s*(.+)$/i)) && rawDate === null) rawDate = m[1].trim();
    if ((m = line.match(/^Subtotal\s*:?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)/i))) out.subtotal = num(m[1]);
    if ((m = line.match(/^(?:Tax|GST|VAT)(?:\s*\(([\d.]+)%\))?\s*:?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)/i))) {
      if (m[1]) out.tax_percent = parseFloat(m[1]);
      out.tax = num(m[2]);
    }
    if ((m = line.match(/^Discount\s*:?\s*-?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)/i))) out.discount = num(m[1]);
    if ((m = line.match(/^(?:Grand Total|Total(?: Due)?|Amount Due)\s*:?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)/i)))
      out.total = num(m[1]);
    if (/\bRs\.?\b|\bPKR\b/.test(line)) out.currency = out.currency || "PKR";
    if (line.includes("$")) out.currency = out.currency || "USD";
  }
  if (rawDate) {
    const [iso, ok] = parseDate(rawDate);
    if (ok) out.date = iso;
    else flags.add("invalid_date", "date", `Date '${rawDate}' is not a valid calendar date`, "error");
  }
  for (const line of lines) {
    let item = null, m;
    if ((m = line.match(/^(.+?)\s*\|\s*(-?[\d.]+)\s*\|\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*\|\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*$/)))
      item = [m[1], parseFloat(m[2]), num(m[3]), num(m[4])];
    else if ((m = line.match(/^(.+?)\s+(?:qty\s*)?(-?[\d.]+)\s*(?:x|@)\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*=\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*$/i))
             && !/^(subtotal|tax|gst|vat|discount|total)/i.test(m[1]))
      item = [m[1], parseFloat(m[2]), num(m[3]), num(m[4])];
    if (item) {
      const [name, qty, price, lineTotal] = item;
      out.items.push({ item: name.trim(), qty, unit_price: price, line_total: lineTotal });
      if (qty <= 0) flags.add("invalid_quantity", name.trim(),
        `Quantity ${qty} for '${name.trim()}' is zero or negative`, "error");
      else if (!moneyClose(qty * price, lineTotal)) flags.add("line_total_mismatch", name.trim(),
        `'${name.trim()}': ${qty} x ${price} = ${(qty * price).toFixed(2)}, printed line total is ${lineTotal}`, "error");
    }
  }
  const itemsSum = out.items.length ? Math.round(out.items.reduce((s, i) => s + i.line_total, 0) * 100) / 100 : null;
  if (out.subtotal !== null && itemsSum !== null && !moneyClose(itemsSum, out.subtotal))
    flags.add("subtotal_mismatch", "subtotal", `Items add to ${itemsSum}, printed subtotal is ${out.subtotal}`, "error");
  if (out.tax !== null && out.tax_percent !== null && out.subtotal !== null) {
    const expectedTax = Math.round(out.subtotal * out.tax_percent) / 100;
    if (!moneyClose(expectedTax, out.tax))
      flags.add("tax_mismatch", "tax",
        `Tax ${out.tax_percent}% of ${out.subtotal} should be ${expectedTax}, printed tax is ${out.tax}`, "error");
  }
  if (out.total !== null && out.subtotal !== null) {
    const expectedTotal = out.subtotal + (out.tax || 0) - (out.discount || 0);
    if (!moneyClose(expectedTotal, out.total))
      flags.add("invoice_total_mismatch", "total",
        `Subtotal + tax - discount = ${expectedTotal.toFixed(2)}, printed total is ${out.total}`, "error");
  }
  if (out.vendor === null) flags.add("missing_vendor", "vendor", "Vendor name missing", "error");
  if (out.invoice_number === null) flags.add("missing_invoice_number", "invoice_number", "Invoice number missing");
  if (rawDate === null) flags.add("missing_date", "date", "Invoice date missing", "error");
  if (out.tax === null) flags.add("missing_tax", "tax", "No tax line printed — confirm tax is really zero");
  if (out.total === null) flags.add("missing_total", "total", "Total missing", "error");
  if (!out.items.length) flags.add("no_items", "items", "No line items could be extracted", "error");
  out.validation_flags = flags.items;
  out.review_queue = flags.reviewQueue();
  return out;
}

function detectType(text) {
  const low = text.toLowerCase();
  const inv = ["invoice", "subtotal", "qty", "vendor", "grand total"].filter(w => low.includes(w)).length;
  const lab = ["patient", "reference", "hemoglobin", "lab report", "specimen"].filter(w => low.includes(w)).length;
  return inv > lab ? "invoice" : "lab_report";
}

function extractDocument(text, docType) {
  const type = docType || detectType(text);
  return type === "invoice" ? extractInvoice(text) : extractLab(text);
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { extractDocument, extractLab, extractInvoice, detectType };
}
