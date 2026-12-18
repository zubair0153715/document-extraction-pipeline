"""Generate 24 SYNTHETIC documents (12 lab reports, 12 invoices) + ground truth.

Every name, patient, vendor and value below is invented for testing and is
labelled synthetic in each document. Some documents are deliberately messy:
typos, missing fields, out-of-range values, totals that do not add up.
The planted problems are recorded in ground truth so the validation catch
rate can be measured honestly.

Outputs: data/docs/*.txt, data/docs/*.pdf, data/ground_truth.json, samples.js
Run: python3 pipeline/generate_docs.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "data", "docs")

# ------------------------------------------------------------------ labs
# test tuple: (printed_name, canonical, value, unit_or_None, ref_or_None, qualifier)
def lab_doc(doc_id, lab, patient, age, sex, date_str, iso_date, tests, template, planted):
    lines = [lab, "SYNTHETIC LAB REPORT - TEST DATA ONLY"]
    if patient:
        lines.append(f"Patient: {patient}")
    if age is not None and sex:
        lines.append(f"Age/Sex: {age}/{sex}")
    elif age is not None:
        lines.append(f"Age: {age} years")
    if date_str:
        lines.append(f"Report Date: {date_str}")
    lines.append("Test Results:")
    for printed, _canon, value, unit, ref, qual in tests:
        v = f"{qual or ''}{value:,}" if isinstance(value, int) and value >= 1000 else f"{qual or ''}{value}"
        if template == "pipe":
            ref_s = f"{ref[0]}-{ref[1]}" if ref else ""
            lines.append(f"{printed} | {v} | {unit or ''} | {ref_s} |")
        elif template == "colon":
            ref_s = f" (Ref: {ref[0]}-{ref[1]})" if ref else ""
            lines.append(f"{printed}: {v} {unit or ''}{ref_s}".rstrip())
        else:  # space
            if ref:
                lines.append(f"{printed} {v} {unit or ''} {ref[0]} - {ref[1]}".replace("  ", " "))
            else:
                lines.append(f"{printed} {v} {unit or ''}".rstrip())
    gt = {"id": doc_id, "type": "lab_report", "lab": lab, "patient": patient,
          "age": age, "sex": sex, "date": iso_date,
          "tests": [{"test": c, "value": v, "unit": u,
                     "ref_low": r[0] if r else None, "ref_high": r[1] if r else None}
                    for _p, c, v, u, r, _q in tests],
          "planted_flags": [{"code": c, "field": f} for c, f in planted]}
    return "\n".join(lines) + "\n", gt

LABS = [
    lab_doc("lab-01-clean", "CityCare Diagnostics (Synthetic)", "Ahmed Raza (Synthetic)",
            34, "M", "10/12/2026", "2026-12-10",
            [("Hemoglobin", "Hemoglobin", 14.2, "g/dL", (13.0, 17.0), None),
             ("WBC", "WBC", 6.8, "x10^9/L", (4.0, 11.0), None),
             ("Platelets", "Platelets", 250, "x10^9/L", (150, 400), None),
             ("Glucose", "Glucose", 92, "mg/dL", (70, 110), None),
             ("Creatinine", "Creatinine", 0.9, "mg/dL", (0.6, 1.3), None)],
            "space", []),
    lab_doc("lab-02-abnormal", "CityCare Diagnostics (Synthetic)", "Fatima Noor (Synthetic)",
            47, "F", "11/12/2026", "2026-12-11",
            [("Hemoglobin", "Hemoglobin", 9.8, "g/dL", (12.0, 15.5), None),
             ("Glucose", "Glucose", 214, "mg/dL", (70, 110), None),
             ("HbA1c", "HbA1c", 8.4, "%", (4.0, 5.6), None),
             ("Cholesterol", "Cholesterol", 180, "mg/dL", (0, 200), None)],
            "pipe", [("abnormal_value", "Hemoglobin"), ("abnormal_value", "Glucose"),
                     ("abnormal_value", "HbA1c")]),
    lab_doc("lab-03-aliases", "NorthLab (Synthetic)", "Bilal Hussain (Synthetic)",
            29, "M", "2026-12-09", "2026-12-09",
            [("Hb", "Hemoglobin", 15.1, "g/dL", (13.0, 17.0), None),
             ("WBC Count", "WBC", 7.4, "x10^9/L", (4.0, 11.0), None),
             ("SGPT", "ALT", 32, "U/L", (0, 41), None),
             ("SGOT", "AST", 28, "U/L", (0, 40), None)],
            "colon", []),
    lab_doc("lab-04-typos", "NorthLab (Synthetic)", "Ayesha Khan (Synthetic)",
            52, "F", "08/12/2026", "2026-12-08",
            [("Hemoglobn", "Hemoglobin", 13.1, "g/dL", (12.0, 15.5), None),
             ("Glucos", "Glucose", 98, "mg/dL", (70, 110), None),
             ("Creatinin", "Creatinine", 1.0, "mg/dL", (0.5, 1.1), None),
             ("Sodium", "Sodium", 140, "mmol/L", (135, 145), None)],
            "space", [("possible_typo", "Hemoglobin"), ("possible_typo", "Glucose"),
                      ("possible_typo", "Creatinine")]),
    lab_doc("lab-05-missing-fields", "CityCare Diagnostics (Synthetic)", "Usman Tariq (Synthetic)",
            61, "M", "07/12/2026", "2026-12-07",
            [("Hemoglobin", "Hemoglobin", 13.9, None, (13.0, 17.0), None),
             ("Glucose", "Glucose", 105, None, (70, 110), None),
             ("Urea", "Urea", 38, "mg/dL", None, None),
             ("Potassium", "Potassium", 4.2, "mmol/L", (3.5, 5.1), None)],
            "pipe", [("missing_unit", "Hemoglobin"), ("missing_unit", "Glucose"),
                     ("missing_reference", "Urea")]),
    lab_doc("lab-06-no-patient", "NorthLab (Synthetic)", None, None, None,
            "06/12/2026", "2026-12-06",
            [("TSH", "TSH", 2.4, "mIU/L", (0.4, 4.2), None),
             ("Vitamin D", "Vitamin D", 34, "ng/mL", (30, 100), None)],
            "colon", [("missing_patient", "patient"), ("missing_age", "age")]),
    lab_doc("lab-07-invalid-date", "CityCare Diagnostics (Synthetic)", "Hira Shahid (Synthetic)",
            25, "F", "32/13/2026", None,
            [("Hemoglobin", "Hemoglobin", 12.8, "g/dL", (12.0, 15.5), None),
             ("ESR", "ESR", 18, "mm/hr", (0, 20), None)],
            "space", [("invalid_date", "date")]),
    lab_doc("lab-08-duplicate", "NorthLab (Synthetic)", "Omar Farooq (Synthetic)",
            44, "M", "05/12/2026", "2026-12-05",
            [("Glucose", "Glucose", 118, "mg/dL", (70, 110), None),
             ("Glucose", "Glucose", 96, "mg/dL", (70, 110), None),
             ("Creatinine", "Creatinine", 1.1, "mg/dL", (0.6, 1.3), None)],
            "pipe", [("duplicate_test", "Glucose"), ("abnormal_value", "Glucose")]),
    lab_doc("lab-09-unknown-censored", "CityCare Diagnostics (Synthetic)", "Zainab Ali (Synthetic)",
            38, "F", "04/12/2026", "2026-12-04",
            [("CRP", "CRP", 5, "mg/L", (0, 10), "<"),
             ("Zinc Level", "Zinc Level", 82, "mg/dL", (70, 120), None),
             ("Ferritin", "Ferritin", 64, "ng/mL", (15, 150), None)],
            "space", [("censored_value", "CRP"), ("unknown_test", "Zinc Level")]),
    lab_doc("lab-10-no-date-abnormal", "NorthLab (Synthetic)", "Kamran Iqbal (Synthetic)",
            57, "M", None, None,
            [("Potassium", "Potassium", 6.1, "mmol/L", (3.5, 5.1), None),
             ("Sodium", "Sodium", 128, "mmol/L", (135, 145), None),
             ("Calcium", "Calcium", 9.4, "mg/dL", (8.5, 10.5), None)],
            "colon", [("missing_date", "date"), ("abnormal_value", "Potassium"),
                      ("abnormal_value", "Sodium")]),
    lab_doc("lab-11-comma-value", "CityCare Diagnostics (Synthetic)", "Sana Tariq (Synthetic)",
            41, "F", "03/12/2026", "2026-12-03",
            [("Ferritin", "Ferritin", 1250, "ng/mL", (15, 150), None),
             ("Triglycerides", "Triglycerides", 142, "mg/dL", (0, 150), None),
             ("Bilirubin", "Bilirubin", 0.8, "mg/dL", (0.1, 1.2), None)],
            "space", [("abnormal_value", "Ferritin")]),
    lab_doc("lab-12-mixed-format", "NorthLab (Synthetic)", "Ali Hamza (Synthetic)",
            49, "M", "Dec 12, 2026", "2026-12-12",
            [("HbA1c", "HbA1c", 7.2, "%", (4.0, 5.6), None),
             ("Vitamin D", "Vitamin D", 14, "ng/mL", (30, 100), None),
             ("Glucose", "Glucose", 101, "mg/dl", (70, 110), None)],
            "colon", [("abnormal_value", "HbA1c"), ("abnormal_value", "Vitamin D")]),
]

# ------------------------------------------------------------------ invoices
# item tuple: (name, qty, unit_price, printed_line_total)
def invoice_doc(doc_id, vendor, inv_no, date_str, iso_date, items, subtotal,
                tax_percent, tax, discount, total, template, planted, currency="Rs"):
    lines = []
    if vendor:
        lines.append(vendor)
    lines.append("INVOICE (SYNTHETIC - TEST DATA ONLY)")
    if inv_no:
        lines.append(f"Invoice No: {inv_no}")
    if date_str:
        lines.append(f"Date: {date_str}")
    lines.append("Items:")
    for name, qty, price, line_total in items:
        if template == "pipe":
            lines.append(f"{name} | {qty:g} | {price:,.2f} | {line_total:,.2f}")
        elif template == "at":
            lines.append(f"{name} qty {qty:g} @ {currency} {price:,.0f} = {currency} {line_total:,.0f}")
        else:
            lines.append(f"{name} {qty:g} x {price:,.2f} = {line_total:,.2f}")
    if subtotal is not None:
        lines.append(f"Subtotal: {currency} {subtotal:,.2f}")
    if tax is not None:
        label = f"GST ({tax_percent:g}%)" if tax_percent is not None else "Tax"
        lines.append(f"{label}: {currency} {tax:,.2f}")
    if discount is not None:
        lines.append(f"Discount: {currency} {discount:,.2f}")
    if total is not None:
        lines.append(f"Grand Total: {currency} {total:,.2f}")
    gt = {"id": doc_id, "type": "invoice", "vendor": vendor, "invoice_number": inv_no,
          "date": iso_date,
          "items": [{"item": n, "qty": q, "unit_price": p, "line_total": t}
                    for n, q, p, t in items],
          "subtotal": subtotal, "tax_percent": tax_percent, "tax": tax,
          "discount": discount, "total": total,
          "planted_flags": [{"code": c, "field": f} for c, f in planted]}
    return "\n".join(lines) + "\n", gt

INVOICES = [
    invoice_doc("inv-01-clean", "MediSupply Traders (Synthetic)", "INV-1001",
                "10/12/2026", "2026-12-10",
                [("Paracetamol 500mg Box", 10, 450, 4500),
                 ("Surgical Gloves Pack", 5, 1200, 6000),
                 ("Hand Sanitizer 500ml", 8, 350, 2800)],
                13300, 17, 2261, None, 15561, "x", []),
    invoice_doc("inv-02-usd-pipe", "CloudHost Services (Synthetic)", "INV-2002",
                "2026-12-01", "2026-12-01",
                [("Hosting Plan Monthly", 1, 49, 49),
                 ("Domain Renewal", 2, 15, 30)],
                79, None, 7.90, None, 86.90, "pipe", [], currency="$"),
    invoice_doc("inv-03-discount", "PharmaDistro (Synthetic)", "INV-1003",
                "09/12/2026", "2026-12-09",
                [("Omeprazole Capsules", 20, 600, 12000),
                 ("ORS Sachets Box", 15, 400, 6000)],
                18000, 17, 3060, 1000, 20060, "at", []),
    invoice_doc("inv-04-total-mismatch", "MediSupply Traders (Synthetic)", "INV-1004",
                "08/12/2026", "2026-12-08",
                [("Digital Thermometer", 4, 1500, 6000),
                 ("BP Monitor Cuff", 2, 2500, 5000)],
                11000, 17, 1870, None, 13870, "x",
                [("invoice_total_mismatch", "total")]),  # correct total: 12870
    invoice_doc("inv-05-line-mismatch", "LabChem Supplies (Synthetic)", "INV-1005",
                "07/12/2026", "2026-12-07",
                [("Test Tubes Pack", 6, 800, 4800),
                 ("Reagent Kit A", 3, 4000, 11000)],  # 3x4000=12000, printed 11000
                15800, 17, 2686, None, 18486, "x",
                [("line_total_mismatch", "Reagent Kit A")]),
    invoice_doc("inv-06-subtotal-mismatch", "LabChem Supplies (Synthetic)", "INV-1006",
                "06/12/2026", "2026-12-06",
                [("Microscope Slides", 10, 300, 3000),
                 ("Petri Dishes Pack", 10, 500, 5000)],
                9000, 17, 1530, None, 10530, "pipe",  # items sum to 8000
                [("subtotal_mismatch", "subtotal")]),
    invoice_doc("inv-07-tax-mismatch", "MediSupply Traders (Synthetic)", "INV-1007",
                "05/12/2026", "2026-12-05",
                [("Face Masks Box", 20, 500, 10000)],
                10000, 17, 1200, None, 11200, "x",  # 17% of 10000 = 1700
                [("tax_mismatch", "tax")]),
    invoice_doc("inv-08-no-vendor", None, None,
                "04/12/2026", "2026-12-04",
                [("Printer Paper Ream", 5, 1100, 5500)],
                5500, 17, 935, None, 6435, "x",
                [("missing_vendor", "vendor"), ("missing_invoice_number", "invoice_number")]),
    invoice_doc("inv-09-no-tax", "OfficeNeeds (Synthetic)", "INV-1009",
                "03/12/2026", "2026-12-03",
                [("Notebook Pack", 12, 250, 3000),
                 ("Ballpoint Pens Box", 6, 300, 1800)],
                4800, None, None, None, 4800, "at",
                [("missing_tax", "tax")]),
    invoice_doc("inv-10-invalid-date-neg-qty", "PharmaDistro (Synthetic)", "INV-1010",
                "30/02/2026", None,
                [("Cough Syrup Bottle", 10, 320, 3200),
                 ("Returned Item Adjustment", -2, 500, -1000)],
                2200, 17, 374, None, 2574, "x",
                [("invalid_date", "date"), ("invalid_quantity", "Returned Item Adjustment")]),
    invoice_doc("inv-11-numbers-in-names", "MediSupply Traders (Synthetic)", "INV-1011",
                "02/12/2026", "2026-12-02",
                [("Vitamin D3 1000 IU Tablets", 2, 850, 1700),
                 ("Omega 3 Fish Oil 60 Capsules", 1, 2400, 2400)],
                4100, 17, 697, None, 4797, "x", []),
    invoice_doc("inv-12-no-date-zero-qty", "OfficeNeeds (Synthetic)", "INV-1012",
                None, None,
                [("Stapler", 0, 500, 0),
                 ("Files Pack", 4, 200, 800)],
                800, 17, 136, None, 936, "pipe",
                [("missing_date", "date"), ("invalid_quantity", "Stapler")]),
]

# ------------------------------------------------------------------ PDF writer
def write_pdf(path, text):
    """Minimal single-page PDF with an uncompressed text layer (stdlib only)."""
    def esc(s):
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = ["BT /F1 11 Tf 50 800 Td 15 TL"]
    for i, line in enumerate(text.splitlines()):
        if i:
            stream.append("T*")
        stream.append(f"({esc(line)}) Tj")
    stream.append("ET")
    content = "\n".join(stream).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    open(path, "wb").write(bytes(out))

def main():
    os.makedirs(DOCS, exist_ok=True)
    ground_truth = []
    texts = {}
    for text, gt in LABS + INVOICES:
        texts[gt["id"]] = text
        ground_truth.append(gt)
        open(os.path.join(DOCS, gt["id"] + ".txt"), "w").write(text)
        write_pdf(os.path.join(DOCS, gt["id"] + ".pdf"), text)
    with open(os.path.join(ROOT, "data", "ground_truth.json"), "w") as f:
        json.dump(ground_truth, f, indent=2)
    sample_ids = [("lab-02-abnormal", "Lab report — abnormal values"),
                  ("lab-04-typos", "Lab report — typos in test names"),
                  ("lab-05-missing-fields", "Lab report — missing units / reference"),
                  ("inv-01-clean", "Invoice — clean, GST 17%"),
                  ("inv-04-total-mismatch", "Invoice — total does not add up"),
                  ("inv-07-tax-mismatch", "Invoice — wrong tax amount")]
    samples = [{"id": i, "title": t, "text": texts[i]} for i, t in sample_ids]
    with open(os.path.join(ROOT, "samples.js"), "w") as f:
        f.write("// Synthetic sample documents (pre-extracted text layer). Generated by pipeline/generate_docs.py\n")
        f.write("const SAMPLES = " + json.dumps(samples, indent=2) + ";\n")
    print(f"Generated {len(ground_truth)} synthetic documents "
          f"({sum(1 for g in ground_truth if g['type']=='lab_report')} lab, "
          f"{sum(1 for g in ground_truth if g['type']=='invoice')} invoice)")

if __name__ == "__main__":
    main()
