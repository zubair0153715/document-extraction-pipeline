"""Measure the pipeline on the synthetic test set.

Runs extraction from the generated PDFs (PDF text layer -> JSON), then:
  * field-level accuracy  - extracted fields that match ground truth
                            (only fields actually printed in the document)
  * validation catch rate - planted problems the validator flagged
  * false positives       - flags raised where nothing was planted
  * timing per document
Writes results.json. Run: python3 pipeline/evaluate.py
"""
import json
import os
import time

from extractor import extract, pdf_to_text

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def eq(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9
    if isinstance(a, str) and isinstance(b, str):
        return a.strip().lower() == b.strip().lower()
    return a == b

def field_checks(gt, out):
    """Yield (field_name, correct) for every field printed in the document."""
    if gt["type"] == "lab_report":
        for f in ["lab", "patient", "age", "sex", "date"]:
            if gt[f] is not None:
                yield f, eq(out.get(f), gt[f])
        extracted = {}
        for t in out["tests"]:
            extracted.setdefault(t["test"], []).append(t)
        used = {}
        for t in gt["tests"]:
            idx = used.get(t["test"], 0)
            used[t["test"]] = idx + 1
            match = extracted.get(t["test"], [None] * (idx + 1))[idx] \
                if idx < len(extracted.get(t["test"], [])) else None
            for f in ["value", "unit", "ref_low", "ref_high"]:
                if t[f] is not None:
                    yield f"{t['test']}.{f}", match is not None and eq(match.get(f), t[f])
    else:
        for f in ["vendor", "invoice_number", "date", "subtotal",
                  "tax_percent", "tax", "discount", "total"]:
            if gt[f] is not None:
                yield f, eq(out.get(f), gt[f])
        for i, item in enumerate(gt["items"]):
            match = out["items"][i] if i < len(out["items"]) else None
            for f in ["qty", "unit_price", "line_total"]:
                yield f"item[{i}].{f}", match is not None and eq(match.get(f), item[f])
            yield f"item[{i}].name", match is not None and eq(match.get("item"), item["item"])

def main():
    ground_truth = json.load(open(os.path.join(ROOT, "data", "ground_truth.json")))
    total_fields = correct_fields = 0
    planted_total = planted_caught = false_positives = 0
    per_doc = []
    start = time.perf_counter()
    for gt in ground_truth:
        t0 = time.perf_counter()
        text = pdf_to_text(os.path.join(ROOT, "data", "docs", gt["id"] + ".pdf"))
        out = extract(text, gt["type"])
        ms = (time.perf_counter() - t0) * 1000
        checks = list(field_checks(gt, out))
        wrong = [name for name, ok in checks if not ok]
        total_fields += len(checks)
        correct_fields += len(checks) - len(wrong)
        flags = out["validation_flags"]
        caught, missed = [], []
        for p in gt["planted_flags"]:
            hit = any(f["code"] == p["code"] and p["field"].lower() in f["field"].lower()
                      for f in flags)
            (caught if hit else missed).append(f"{p['code']}:{p['field']}")
        planted_total += len(gt["planted_flags"])
        planted_caught += len(caught)
        fp = [f for f in flags if not any(
            f["code"] == p["code"] and p["field"].lower() in f["field"].lower()
            for p in gt["planted_flags"])]
        false_positives += len(fp)
        per_doc.append({"id": gt["id"], "fields": len(checks),
                        "fields_correct": len(checks) - len(wrong), "wrong_fields": wrong,
                        "planted": len(gt["planted_flags"]), "caught": len(caught),
                        "missed": missed,
                        "false_positives": [f"{f['code']}:{f['field']}" for f in fp],
                        "ms": round(ms, 2)})
    total_s = time.perf_counter() - start
    results = {
        "documents": len(ground_truth),
        "lab_reports": sum(1 for g in ground_truth if g["type"] == "lab_report"),
        "invoices": sum(1 for g in ground_truth if g["type"] == "invoice"),
        "fields_checked": total_fields,
        "fields_correct": correct_fields,
        "field_accuracy_percent": round(100 * correct_fields / total_fields, 2),
        "planted_problems": planted_total,
        "problems_caught": planted_caught,
        "validation_catch_rate_percent": round(100 * planted_caught / planted_total, 2),
        "false_positive_flags": false_positives,
        "avg_ms_per_document": round(1000 * total_s / len(ground_truth), 2),
        "per_document": per_doc,
    }
    with open(os.path.join(ROOT, "results.json"), "w") as f:
        json.dump(results, f, indent=2)
    print(f"Documents: {results['documents']} "
          f"({results['lab_reports']} lab, {results['invoices']} invoice)")
    print(f"Field accuracy: {correct_fields}/{total_fields} "
          f"= {results['field_accuracy_percent']}%")
    print(f"Validation catch rate: {planted_caught}/{planted_total} "
          f"= {results['validation_catch_rate_percent']}%")
    print(f"False positive flags: {false_positives}")
    print(f"Avg time per document: {results['avg_ms_per_document']} ms")
    for d in per_doc:
        if d["wrong_fields"] or d["missed"] or d["false_positives"]:
            print(f"  {d['id']}: wrong={d['wrong_fields']} missed={d['missed']} fp={d['false_positives']}")

if __name__ == "__main__":
    main()
