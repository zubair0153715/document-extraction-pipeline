"""Document extraction pipeline: lab report / invoice text -> validated JSON.

Pure standard library. Text comes from a PDF text layer (built-in minimal
parser below, or PyMuPDF if installed) or from plain text / OCR output.
Extraction is rule-based and auditable: every doubtful field is flagged and
sent to a human review queue instead of being silently trusted.
"""
import difflib
import re
import zlib
from datetime import date

# ---------------------------------------------------------------- PDF text
def pdf_to_text(path):
    """Extract text from a PDF. Uses PyMuPDF when available, else a minimal
    built-in parser for uncompressed / FlateDecode text streams (Tj / TJ)."""
    try:
        import fitz  # PyMuPDF, optional
        with fitz.open(path) as doc:
            return "\n".join(page.get_text() for page in doc)
    except ImportError:
        pass
    data = open(path, "rb").read()
    lines = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        for tm in re.finditer(rb"\((?:\\.|[^\\()])*\)\s*Tj", raw):
            s = tm.group(0)
            inner = s[1:s.rindex(b")")]
            inner = inner.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
            lines.append(inner.decode("latin-1"))
    return "\n".join(lines)

# ---------------------------------------------------------------- helpers
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

def parse_date(s):
    """Return (iso_date_or_None, is_valid). Accepts DD/MM/YYYY, YYYY-MM-DD,
    '12 Dec 2026', 'Dec 12, 2026'."""
    if not s:
        return None, False
    s = s.strip().strip(",")
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})$", s)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.match(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", s)
        if m:
            d, mo, y = map(int, m.groups())
        else:
            m = re.match(r"(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{4})$", s)
            if m and m.group(2)[:3].lower() in MONTHS:
                d, mo, y = int(m.group(1)), MONTHS[m.group(2)[:3].lower()], int(m.group(3))
            else:
                m = re.match(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})$", s)
                if m and m.group(1)[:3].lower() in MONTHS:
                    mo, d, y = MONTHS[m.group(1)[:3].lower()], int(m.group(2)), int(m.group(3))
                else:
                    return None, False
    try:
        return date(y, mo, d).isoformat(), True
    except ValueError:
        return None, False

def num(s):
    if s is None:
        return None
    return float(str(s).replace(",", "").replace("Rs", "").strip())

def money_close(a, b, tol=0.51):
    return a is not None and b is not None and abs(a - b) <= tol

class Flags:
    def __init__(self):
        self.items = []
    def add(self, code, field, message, severity="review"):
        self.items.append({"code": code, "field": field, "message": message, "severity": severity})
    def review_queue(self):
        return [{"field": f["field"], "reason": f["message"], "code": f["code"]}
                for f in self.items if f["severity"] in ("review", "error")]

# ---------------------------------------------------------------- lab
TEST_CATALOG = {
    "Hemoglobin": "g/dL", "WBC": "x10^9/L", "Platelets": "x10^9/L",
    "Glucose": "mg/dL", "HbA1c": "%", "Creatinine": "mg/dL", "Urea": "mg/dL",
    "ALT": "U/L", "AST": "U/L", "Cholesterol": "mg/dL", "Triglycerides": "mg/dL",
    "Sodium": "mmol/L", "Potassium": "mmol/L", "Calcium": "mg/dL",
    "TSH": "mIU/L", "Vitamin D": "ng/mL", "Ferritin": "ng/mL",
    "ESR": "mm/hr", "CRP": "mg/L", "Bilirubin": "mg/dL",
}
ALIASES = {"hb": "Hemoglobin", "wbc count": "WBC", "platelet count": "Platelets",
           "plt": "Platelets", "fasting glucose": "Glucose", "blood sugar": "Glucose",
           "sgpt": "ALT", "sgot": "AST", "total cholesterol": "Cholesterol",
           "vit d": "Vitamin D", "25-oh vitamin d": "Vitamin D",
           "total bilirubin": "Bilirubin", "serum creatinine": "Creatinine"}

def canonical_test(raw):
    """Return (canonical_name, match_kind) where kind is exact|alias|fuzzy|unknown."""
    key = re.sub(r"\s+", " ", raw.strip().lower())
    for name in TEST_CATALOG:
        if key == name.lower():
            return name, "exact"
    if key in ALIASES:
        return ALIASES[key], "alias"
    best, ratio = None, 0.0
    for name in list(TEST_CATALOG) + list(ALIASES):
        r = difflib.SequenceMatcher(None, key, name.lower()).ratio()
        if r > ratio:
            best, ratio = name, r
    if ratio >= 0.78:
        return ALIASES.get(best.lower(), best), "fuzzy"
    return raw.strip(), "unknown"

UNIT_RE = r"(?:x10\^9/L|g/dL|mg/dL|mmol/L|ng/mL|mIU/L|mm/hr|mg/L|U/L|%)"
VAL_RE = r"([<>]?)\s*([\d,]+(?:\.\d+)?)"

def parse_lab_line(line):
    """Try the three layouts seen in synthetic reports. Return dict or None."""
    line = line.strip()
    if not line or ":" in line.split("|")[0] and re.match(
            r"(patient|age|sex|gender|date|lab|mrn|id|ref|doctor)", line, re.I):
        return None
    # pipe layout: Name | value | unit | low-high | flag
    if "|" in line:
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 2 and re.fullmatch(VAL_RE, parts[1].replace(" ", "")) is None and \
                not re.match(r"^[<>]?[\d,]+(\.\d+)?$", parts[1]):
            return None
        m = re.match(r"^([<>]?)([\d,]+(?:\.\d+)?)$", parts[1]) if len(parts) >= 2 else None
        if not m:
            return None
        unit = parts[2] if len(parts) > 2 and parts[2] else None
        ref = None
        if len(parts) > 3:
            rm = re.match(r"([\d.]+)\s*-\s*([\d.]+)$", parts[3])
            if rm:
                ref = (float(rm.group(1)), float(rm.group(2)))
        return {"raw_name": parts[0], "qualifier": m.group(1) or None,
                "value": num(m.group(2)), "unit": unit, "ref": ref}
    # colon layout: Name: value unit (Ref: low-high)
    m = re.match(r"^([A-Za-z][A-Za-z0-9 /()\-]*?)\s*:\s*" + VAL_RE +
                 r"\s*(" + UNIT_RE + r")?\s*(?:\(Ref:?\s*([\d.]+)\s*-\s*([\d.]+)\))?\s*[HL]?$", line, re.I)
    if m:
        ref = (float(m.group(5)), float(m.group(6))) if m.group(5) else None
        return {"raw_name": m.group(1), "qualifier": m.group(2) or None,
                "value": num(m.group(3)), "unit": m.group(4), "ref": ref}
    # space layout: Name value unit low - high [H|L]
    m = re.match(r"^([A-Za-z][A-Za-z0-9 /()\-]*?)\s+" + VAL_RE +
                 r"\s*(" + UNIT_RE + r")?\s+([\d.]+)\s*-\s*([\d.]+)\s*[HL]?$", line, re.I)
    if m:
        return {"raw_name": m.group(1), "qualifier": m.group(2) or None,
                "value": num(m.group(3)), "unit": m.group(4),
                "ref": (float(m.group(5)), float(m.group(6)))}
    # bare layout: Name value [unit]   (reference range missing)
    m = re.match(r"^([A-Za-z][A-Za-z0-9 /()\-]*?)\s+" + VAL_RE +
                 r"\s*(" + UNIT_RE + r")?\s*$", line, re.I)
    if m and canonical_test(m.group(1))[1] != "unknown":
        return {"raw_name": m.group(1), "qualifier": m.group(2) or None,
                "value": num(m.group(3)), "unit": m.group(4), "ref": None}
    return None

def extract_lab(text):
    flags = Flags()
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    out = {"document_type": "lab_report", "lab": None, "patient": None,
           "age": None, "sex": None, "date": None, "tests": []}
    if lines and not re.search(r"(patient|invoice|report)", lines[0], re.I):
        out["lab"] = lines[0].strip()
    for line in lines:
        m = re.match(r"(?:Patient(?: Name)?|Name)\s*:\s*(.+)$", line, re.I)
        if m and out["patient"] is None:
            out["patient"] = m.group(1).strip()
        m = re.match(r"Age\s*/\s*Sex\s*:\s*(\d+)\s*/\s*([MF])", line, re.I)
        if m:
            out["age"], out["sex"] = int(m.group(1)), m.group(2).upper()
        m = re.match(r"Age\s*:\s*(\d+)", line, re.I)
        if m and out["age"] is None:
            out["age"] = int(m.group(1))
        m = re.match(r"(?:Sex|Gender)\s*:\s*(Male|Female|M|F)\b", line, re.I)
        if m and out["sex"] is None:
            out["sex"] = m.group(1)[0].upper()
        m = re.match(r"(?:Report Date|Sample Date|Date)\s*:\s*(.+)$", line, re.I)
        if m and out["date"] is None and "_raw_date" not in out:
            out["_raw_date"] = m.group(1).strip()
        m = re.match(r"Lab(?:oratory)?\s*:\s*(.+)$", line, re.I)
        if m:
            out["lab"] = m.group(1).strip()
    raw_date = out.pop("_raw_date", None)
    if raw_date:
        iso, ok = parse_date(raw_date)
        if ok:
            out["date"] = iso
        else:
            flags.add("invalid_date", "date", f"Date '{raw_date}' is not a valid calendar date", "error")
    seen = {}
    for line in lines:
        t = parse_lab_line(line)
        if not t:
            continue
        name, kind = canonical_test(t["raw_name"])
        entry = {"test": name, "value": t["value"], "qualifier": t["qualifier"],
                 "unit": t["unit"], "ref_low": t["ref"][0] if t["ref"] else None,
                 "ref_high": t["ref"][1] if t["ref"] else None, "flag": None}
        if kind == "fuzzy":
            flags.add("possible_typo", name,
                      f"Test name '{t['raw_name']}' looks like a typo for '{name}' — confirm before use")
        if kind == "unknown":
            flags.add("unknown_test", name,
                      f"Test '{t['raw_name']}' is not in the known test catalog", "error")
        if name in seen:
            flags.add("duplicate_test", name,
                      f"'{name}' appears twice ({seen[name]} and {t['value']}) — which value is correct?", "error")
        seen[name] = t["value"]
        if t["unit"] is None:
            flags.add("missing_unit", name, f"No unit printed for {name}")
        elif name in TEST_CATALOG and t["unit"].lower() != TEST_CATALOG[name].lower():
            flags.add("unexpected_unit", name,
                      f"{name} unit '{t['unit']}' differs from expected '{TEST_CATALOG[name]}'")
        if t["ref"] is None:
            flags.add("missing_reference", name, f"No reference range printed for {name}")
        elif t["value"] is not None:
            if t["value"] < t["ref"][0]:
                entry["flag"] = "L"
                flags.add("abnormal_value", name,
                          f"{name} {t['value']} is below reference {t['ref'][0]}-{t['ref'][1]}")
            elif t["value"] > t["ref"][1]:
                entry["flag"] = "H"
                flags.add("abnormal_value", name,
                          f"{name} {t['value']} is above reference {t['ref'][0]}-{t['ref'][1]}")
            else:
                entry["flag"] = "N"
        if t["qualifier"]:
            flags.add("censored_value", name,
                      f"{name} reported as '{t['qualifier']}{t['value']}' (below/above detection limit), not an exact value")
        out["tests"].append(entry)
    if out["patient"] is None:
        flags.add("missing_patient", "patient", "Patient name missing from report", "error")
    if raw_date is None:
        flags.add("missing_date", "date", "Report date missing", "error")
    if out["age"] is None:
        flags.add("missing_age", "age", "Patient age missing")
    out["validation_flags"] = flags.items
    out["review_queue"] = flags.review_queue()
    return out

# ---------------------------------------------------------------- invoice
def extract_invoice(text):
    flags = Flags()
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    out = {"document_type": "invoice", "vendor": None, "invoice_number": None,
           "date": None, "currency": None, "items": [], "subtotal": None,
           "tax_percent": None, "tax": None, "discount": None, "total": None}
    if lines and not re.search(r"invoice", lines[0], re.I):
        out["vendor"] = lines[0].strip()
    raw_date = None
    for line in lines:
        m = re.match(r"(?:Vendor|Supplier|From)\s*:\s*(.+)$", line, re.I)
        if m:
            out["vendor"] = m.group(1).strip()
        m = re.match(r"Invoice\s*(?:No\.?|Number|#)\s*:?\s*([A-Za-z0-9\-/]+)", line, re.I)
        if m and out["invoice_number"] is None:
            out["invoice_number"] = m.group(1)
        m = re.match(r"(?:Invoice Date|Date)\s*:\s*(.+)$", line, re.I)
        if m and raw_date is None:
            raw_date = m.group(1).strip()
        m = re.match(r"Subtotal\s*:?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)", line, re.I)
        if m:
            out["subtotal"] = num(m.group(1))
        m = re.match(r"(?:Tax|GST|VAT)(?:\s*\(([\d.]+)%\))?\s*:?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)", line, re.I)
        if m:
            if m.group(1):
                out["tax_percent"] = float(m.group(1))
            out["tax"] = num(m.group(2))
        m = re.match(r"Discount\s*:?\s*-?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)", line, re.I)
        if m:
            out["discount"] = num(m.group(1))
        m = re.match(r"(?:Grand Total|Total(?: Due)?|Amount Due)\s*:?\s*(?:Rs\.?|PKR|\$)?\s*([\d,]+(?:\.\d+)?)", line, re.I)
        if m:
            out["total"] = num(m.group(1))
        if re.search(r"\bRs\.?\b|\bPKR\b", line):
            out["currency"] = out["currency"] or "PKR"
        if "$" in line:
            out["currency"] = out["currency"] or "USD"
    if raw_date:
        iso, ok = parse_date(raw_date)
        if ok:
            out["date"] = iso
        else:
            flags.add("invalid_date", "date", f"Date '{raw_date}' is not a valid calendar date", "error")
    for line in lines:
        item = None
        m = re.match(r"^(.+?)\s*\|\s*(-?[\d.]+)\s*\|\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*\|\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*$", line)
        if m:
            item = (m.group(1), float(m.group(2)), num(m.group(3)), num(m.group(4)))
        if item is None:
            m = re.match(r"^(.+?)\s+(?:qty\s*)?(-?[\d.]+)\s*(?:x|@)\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*=\s*(?:Rs\.?|PKR|\$)?\s*(-?[\d,]+(?:\.\d+)?)\s*$", line, re.I)
            if m and not re.match(r"(subtotal|tax|gst|vat|discount|total)", m.group(1), re.I):
                item = (m.group(1), float(m.group(2)), num(m.group(3)), num(m.group(4)))
        if item:
            name, qty, price, line_total = item
            entry = {"item": name.strip(), "qty": qty, "unit_price": price, "line_total": line_total}
            out["items"].append(entry)
            if qty <= 0:
                flags.add("invalid_quantity", name.strip(),
                          f"Quantity {qty} for '{name.strip()}' is zero or negative", "error")
            elif not money_close(qty * price, line_total):
                flags.add("line_total_mismatch", name.strip(),
                          f"'{name.strip()}': {qty} x {price} = {qty*price:.2f}, printed line total is {line_total}", "error")
    # validation: the maths must add up
    items_sum = round(sum(i["line_total"] for i in out["items"]), 2) if out["items"] else None
    if out["subtotal"] is not None and items_sum is not None and not money_close(items_sum, out["subtotal"]):
        flags.add("subtotal_mismatch", "subtotal",
                  f"Items add to {items_sum}, printed subtotal is {out['subtotal']}", "error")
    if out["tax"] is not None and out["tax_percent"] is not None and out["subtotal"] is not None:
        expected_tax = round(out["subtotal"] * out["tax_percent"] / 100, 2)
        if not money_close(expected_tax, out["tax"]):
            flags.add("tax_mismatch", "tax",
                      f"Tax {out['tax_percent']}% of {out['subtotal']} should be {expected_tax}, printed tax is {out['tax']}", "error")
    if out["total"] is not None and out["subtotal"] is not None:
        expected_total = out["subtotal"] + (out["tax"] or 0) - (out["discount"] or 0)
        if not money_close(expected_total, out["total"]):
            flags.add("invoice_total_mismatch", "total",
                      f"Subtotal + tax - discount = {expected_total:.2f}, printed total is {out['total']}", "error")
    if out["vendor"] is None:
        flags.add("missing_vendor", "vendor", "Vendor name missing", "error")
    if out["invoice_number"] is None:
        flags.add("missing_invoice_number", "invoice_number", "Invoice number missing")
    if raw_date is None:
        flags.add("missing_date", "date", "Invoice date missing", "error")
    if out["tax"] is None:
        flags.add("missing_tax", "tax", "No tax line printed — confirm tax is really zero")
    if out["total"] is None:
        flags.add("missing_total", "total", "Total missing", "error")
    if not out["items"]:
        flags.add("no_items", "items", "No line items could be extracted", "error")
    out["validation_flags"] = flags.items
    out["review_queue"] = flags.review_queue()
    return out

# ---------------------------------------------------------------- entry
def detect_type(text):
    low = text.lower()
    invoice_score = sum(w in low for w in ["invoice", "subtotal", "qty", "vendor", "grand total"])
    lab_score = sum(w in low for w in ["patient", "reference", "hemoglobin", "lab report", "specimen"])
    return "invoice" if invoice_score > lab_score else "lab_report"

def extract(text, doc_type=None):
    doc_type = doc_type or detect_type(text)
    return extract_invoice(text) if doc_type == "invoice" else extract_lab(text)

if __name__ == "__main__":
    import json, sys
    path = sys.argv[1]
    text = pdf_to_text(path) if path.lower().endswith(".pdf") else open(path).read()
    print(json.dumps(extract(text), indent=2))
