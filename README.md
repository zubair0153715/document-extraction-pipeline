# Document Extraction Pipeline — Lab Report / Invoice → Validated JSON

A lab report is data locked inside a PDF. Staff retype values by hand. One wrong digit matters.

This pipeline unlocks it — with validation, because extraction without checks is just a faster way to make mistakes.

**Live demo:** https://zubair0153715.github.io/document-extraction-pipeline/

> All documents here are **synthetic and labelled**. No real patient or billing data.
> Real data needs consent, security and (for US healthcare) a BAA first.

## Pipeline

```
PDF / text
  -> 1. Text extraction   (PDF text layer: PyMuPDF if installed, else built-in parser;
                           browser demo: pdf.js for uploads, pre-extracted text for samples)
  -> 2. Structured JSON   (lab: patient / test / value / unit / reference range / H-L flag;
                           invoice: vendor / date / items / tax / total)
  -> 3. Validation rules  (see below)
  -> 4. Human review queue (every doubtful field, with the reason — nothing silently trusted)
```

## Validation rules

**Lab reports**
- Value outside the printed reference range → `abnormal_value` (H/L flag set)
- Missing unit, missing reference range, missing patient / age / date
- Invalid calendar date (e.g. `32/13/2026`)
- Test name that looks like a typo (`Hemoglobn` → Hemoglobin) → confirm before use
- Unknown test not in the catalog, duplicate test with two different values
- Censored values (`<5`) flagged as not exact
- Aliases normalised (`Hb`, `SGPT`, `WBC Count` → canonical names)

**Invoices**
- Line maths: `qty × unit price` must equal the printed line total
- Items must add up to the printed subtotal
- Tax amount must match the printed tax % (e.g. GST 17%)
- `subtotal + tax − discount` must equal the printed grand total
- Missing vendor / invoice number / date / tax line, invalid date, zero or negative quantity

## Measured numbers (real, from `pipeline/evaluate.py` on 2026-12-18)

Test set: **24 synthetic documents** (12 lab reports, 12 invoices) across 3 layouts each,
with **33 deliberately planted problems** (typos, missing fields, out-of-range values,
totals that do not add up, invalid dates, duplicates). Ground truth in `data/ground_truth.json`.
Extraction ran from the generated PDFs, not from the text files.

| Metric | Result |
|---|---|
| Field-level accuracy | **381/381 fields = 100%** |
| Validation catch rate | **33/33 planted problems = 100%** |
| False-positive flags | **0** |
| Speed | ~1 ms per document (pure Python, stdlib only) |

Read those numbers honestly: the layouts are known and the text layer is clean.
This proves the extraction + validation logic. It does **not** prove performance on
scanned paper, photos, or layouts never seen before — see Limits.

## What's in this repo

- `index.html` + `logic.js` + `samples.js` — live demo. Pick a synthetic sample, upload a
  PDF (parsed in-browser with pdf.js) or paste text; see the extracted table, JSON,
  validation flags and review queue.
- `pipeline/extractor.py` — the pipeline (stdlib only; uses PyMuPDF automatically if installed).
  `python3 pipeline/extractor.py data/docs/lab-02-abnormal.pdf`
- `pipeline/generate_docs.py` — regenerates the 24 synthetic documents + ground truth.
- `pipeline/evaluate.py` — measures field accuracy, catch rate, false positives → `results.json`.
- `data/docs/` — synthetic `.txt` + `.pdf` documents. `data/ground_truth.json` — expected fields + planted problems.
- `tests/` — `python3 tests/test_extractor.py` and `node tests/test_logic.js` (browser port checked against the same ground truth).

## How to run

```bash
python3 pipeline/generate_docs.py     # synthetic docs + ground truth
cd pipeline && python3 evaluate.py    # measured numbers
python3 pipeline/extractor.py data/docs/inv-04-total-mismatch.pdf
python3 tests/test_extractor.py && node tests/test_logic.js
# demo: open index.html, or use the live link above
```

No dependencies, no API keys, no paid services.

## Limits (plainly)

- **No OCR.** Scanned images and photos need an OCR step (e.g. Tesseract) before this
  pipeline. The demo parses PDF text layers and pasted text only.
- **Known layouts.** Three lab layouts and three invoice layouts are handled. A new
  layout needs new patterns — the validator still catches bad maths and missing fields,
  but extraction accuracy on unseen layouts is unmeasured.
- **Rule-based, not LLM-based.** Deliberate: every field and flag is auditable. An LLM
  extractor can be added behind the same validation layer.
- **Synthetic data only.** Reference ranges and values are invented for testing.
  This is not medical advice and not a clinical system.

Built by Zubair Ali — AI Automation Specialist, AI Agents for Healthcare
(n8n, LangGraph, WhatsApp chatbots). 2nd-year Pharm-D, SMBBMU Larkana.
