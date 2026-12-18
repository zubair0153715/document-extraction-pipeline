"""Python tests. Run from repo root: python3 -m pytest tests/ -q
or without pytest: python3 tests/test_extractor.py"""
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
from extractor import extract, pdf_to_text  # noqa: E402


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gt = json.load(open(os.path.join(ROOT, "data", "ground_truth.json")))

    def test_all_planted_problems_caught_from_pdf(self):
        for doc in self.gt:
            text = pdf_to_text(os.path.join(ROOT, "data", "docs", doc["id"] + ".pdf"))
            out = extract(text, doc["type"])
            for p in doc["planted_flags"]:
                hit = any(f["code"] == p["code"] and p["field"].lower() in f["field"].lower()
                          for f in out["validation_flags"])
                self.assertTrue(hit, f"{doc['id']}: missed {p}")
            for f in out["validation_flags"]:
                expected = any(p["code"] == f["code"] and p["field"].lower() in f["field"].lower()
                               for p in doc["planted_flags"])
                self.assertTrue(expected, f"{doc['id']}: false positive {f}")

    def test_abnormal_flag(self):
        out = extract("LabX (Synthetic)\nPatient: T (Synthetic)\nAge/Sex: 30/M\n"
                      "Report Date: 01/12/2026\nGlucose 250 mg/dL 70 - 110\n")
        self.assertEqual(out["tests"][0]["flag"], "H")
        self.assertEqual(len(out["review_queue"]), 1)

    def test_invoice_math(self):
        out = extract("Shop (Synthetic)\nINVOICE\nInvoice No: A1\nDate: 01/12/2026\n"
                      "Item One 2 x 100.00 = 200.00\nSubtotal: Rs 200.00\n"
                      "GST (17%): Rs 34.00\nGrand Total: Rs 999.00\n")
        self.assertIn("invoice_total_mismatch",
                      [f["code"] for f in out["validation_flags"]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
