// Node tests for the browser logic port. Run: node tests/test_logic.js
const fs = require("fs");
const path = require("path");
const assert = require("assert");
const { extractDocument } = require("../logic.js");

const root = path.join(__dirname, "..");
const gt = JSON.parse(fs.readFileSync(path.join(root, "data", "ground_truth.json"), "utf8"));

let planted = 0, caught = 0, falsePositives = 0;
for (const doc of gt) {
  const text = fs.readFileSync(path.join(root, "data", "docs", doc.id + ".txt"), "utf8");
  const out = extractDocument(text, doc.type);
  assert.strictEqual(out.document_type, doc.type, doc.id);
  for (const p of doc.planted_flags) {
    planted++;
    const hit = out.validation_flags.some(
      f => f.code === p.code && f.field.toLowerCase().includes(p.field.toLowerCase()));
    if (hit) caught++;
    else console.log(`MISS ${doc.id}: ${p.code}:${p.field}`);
  }
  for (const f of out.validation_flags) {
    const expected = doc.planted_flags.some(
      p => p.code === f.code && f.field.toLowerCase().includes(p.field.toLowerCase()));
    if (!expected) { falsePositives++; console.log(`FP ${doc.id}: ${f.code}:${f.field}`); }
  }
}
// spot checks
const lab = extractDocument("LabX (Synthetic)\nPatient: Test (Synthetic)\nAge/Sex: 30/M\n" +
  "Report Date: 01/12/2026\nGlucose 250 mg/dL 70 - 110\n");
assert.strictEqual(lab.tests[0].flag, "H");
const inv = extractDocument("Shop (Synthetic)\nINVOICE\nInvoice No: A1\nDate: 01/12/2026\n" +
  "Item One 2 x 100.00 = 200.00\nSubtotal: Rs 200.00\nGST (17%): Rs 34.00\nGrand Total: Rs 999.00\n");
assert.ok(inv.validation_flags.some(f => f.code === "invoice_total_mismatch"));

console.log(`JS port: ${caught}/${planted} planted problems caught, ${falsePositives} false positives, ${gt.length} documents`);
assert.strictEqual(caught, planted);
assert.strictEqual(falsePositives, 0);
console.log("All JS tests pass");
