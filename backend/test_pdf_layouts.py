"""Run with python -m unittest test_pdf_layouts -v. No model or database needed."""
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pymupdf

from auditor import audit_settlement
from generate_demo import hospital_bill, policy, settlement_letter
from pdf_layouts import MARKER, LayoutError, parse_claim
from rag_evidence import upload_evidence
from rules_engine import calculate_expected_settlement

SAMPLES = Path(__file__).resolve().parent.parent / "data" / "layout_demo"


def pdf(title, text, marker=MARKER):
    """Form feeds stand for page breaks. No files are written."""
    with pymupdf.open() as doc:
        for part in text.split("\f"):
            page = doc.new_page()
            page.insert_text((35, 45), f"{title}\n{marker}\n{part.strip()}", fontsize=10)
        return doc.tobytes()


def original(p=policy, b=hospital_bill, s=settlement_letter, marker=MARKER):
    return parse_claim(pdf("Health Insurance Policy", p, marker),
                       pdf("Hospital Bill", b), pdf("Claim Settlement Letter", s))


def sample():
    return parse_claim(*[(SAMPLES / name).read_bytes() for name in
                         ("01_policy.pdf", "02_bill.pdf", "03_settlement.pdf")])


def audit(claim):
    p = SimpleNamespace(**claim.policy.values)
    result = calculate_expected_settlement(p, SimpleNamespace(**claim.bill.values),
                                           p.available_sum_insured)
    return audit_settlement(p, claim.settlement.values, result)


def retrieval(claim, wrong_page=False):
    def search(query, top_k):
        return [SimpleNamespace(page_content=c.text, metadata={
            "page": c.heading.page - 1 + int(wrong_page), "number": c.number, "source": "policy.pdf",
        }) for c in claim.clauses.values()]
    return search


class PdfLayoutTests(unittest.TestCase):
    def test_original_numbers(self):
        report = audit(original())
        self.assertEqual(report["payout_gap"], 2700)
        self.assertEqual(report["expected_settlement"], 80100)

    def test_table_and_renumbered_clauses(self):
        claim = sample()
        self.assertEqual(claim.policy.pages, 2)
        self.assertEqual(claim.policy.values["room_rent_limit"], 5500)
        self.assertEqual(claim.policy.values["copayment_percentage"], Decimal("12.5"))
        self.assertEqual(claim.bill.values["total_bill"], 120000)
        result = audit(claim)
        self.assertEqual(result["expected_settlement"], 96250)
        self.assertEqual(result["settled_amount"], 94500)
        self.assertEqual(result["payout_gap"], 1750)
        self.assertEqual(result["deductions"][2]["finding"], "BASE_CHANGED")

    def test_preview_pages_without_raw_text(self):
        preview = sample().preview()["documents"]
        limit = next(f for f in preview[0]["fields"] if f["label"] == "Daily room limit")
        self.assertEqual(limit["page"], 2)
        self.assertNotIn("Other hospital charges", str(preview))

    def test_multi_page_bill_and_letter(self):
        b = hospital_bill.replace("Surgery charges:", "\fPolicy No. DEMO-POL-001\nSurgery charges:")
        s = settlement_letter.replace("Deduction 3:", "\fDeduction 3:")
        claim = original(b=b, s=s)
        self.assertEqual([claim.bill.pages, claim.settlement.pages], [2, 2])
        self.assertEqual(audit(claim)["payout_gap"], 2700)

    def test_decimal_charges_and_wrapped_value(self):
        b = hospital_bill.replace("INR 50000", "Rs. 49,999.75").replace(
            "Diagnostic tests: INR 6000", "Lab tests:\nINR 6,000.25")
        claim = original(b=b)
        self.assertEqual(claim.bill.values["diagnostic_charges"], Decimal("6000.25"))
        self.assertEqual(audit(claim)["payout_gap"], 2700)

    def test_inline_clause_heading(self):
        text = policy.replace("Clause 2: Room Rent\nRoom rent", "2. Room Rent - Room rent")
        claim = original(p=text)
        self.assertEqual(claim.policy.values["room_rent_limit"], 5000)
        self.assertTrue(claim.clauses["2"].body.startswith("Room rent is limited"))

    def test_missing_or_extra_charges(self):
        for bill in [hospital_bill.replace("Doctor fees: INR 10000", ""),
                     hospital_bill + "\nPatient surcharge: INR 240",
                     hospital_bill + "\nUnlabelled expense: Rs. 140.25"]:
            with self.subTest(bill=bill), self.assertRaises(LayoutError):
                original(b=bill)

    def test_clause_across_two_pages(self):
        claim = original(p=policy.replace("Only excess", "\fOnly excess"))
        clause = claim.clauses["2"]
        self.assertEqual(clause.pages_for(clause.body), (1, 2))
        self.assertEqual(clause.pages_for("Only excess room rent shall be deducted."), (2, 2))

    def test_exact_quote_keeps_its_physical_page(self):
        claim = sample()
        model = SimpleNamespace(invoke=lambda _: SimpleNamespace(content="Deduct only the excess room rent."))
        with patch("rag_evidence.make_upload_search", return_value=retrieval(claim)):
            rows, warning = upload_evidence(audit(claim), claim, "policy.pdf", model)
        self.assertIsNone(warning)
        self.assertEqual([(e["clause"], e["page"]) for e in rows], [("4", 2), ("3", 1)])
        self.assertEqual(rows[0]["quote"], "Deduct only the excess room rent.")

    def test_model_paraphrase_is_not_quoted(self):
        claim = sample()
        model = SimpleNamespace(invoke=lambda _: SimpleNamespace(content="Invented policy condition."))
        with patch("rag_evidence.make_upload_search", return_value=retrieval(claim)):
            rows, _ = upload_evidence(audit(claim), claim, "policy.pdf", model)
        self.assertEqual(rows[0]["quote"], claim.clauses["4"].body)

    def test_wrong_page_is_not_evidence(self):
        claim = sample()
        with patch("rag_evidence.make_upload_search", return_value=retrieval(claim, wrong_page=True)):
            rows, _ = upload_evidence(audit(claim), claim, "policy.pdf", None)
        self.assertTrue(all(item["status"] == "NO_EVIDENCE" for item in rows))

    def test_unavailable_model_and_wrong_reference(self):
        claim = original(s=settlement_letter.replace("reference: Clause 2", "reference: Clause 5"))
        with patch("rag_evidence.make_upload_search", side_effect=ConnectionError):
            rows, warning = upload_evidence(audit(claim), claim, "policy.pdf", None)
        self.assertIn("unavailable", warning)
        self.assertEqual(rows[0]["status"], "NO_EVIDENCE")
        self.assertEqual(rows[1]["method"], "Direct clause lookup")

    def test_reject_other_rules_and_missing_daily_unit(self):
        for p in (policy.replace("No proportionate", "A proportionate"),
                  policy.replace("5000 per day", "5000"),
                  policy.replace("First apply", "Sometimes apply"),
                  policy.replace("10 percent", "110 percent"),
                  policy + "\nExclusion: Medicines are excluded."):
            with self.subTest(p=p), self.assertRaises(LayoutError):
                original(p=p)

    def test_reject_duplicate_fields_and_ids(self):
        for change in [dict(b=hospital_bill + "\nGrand total: 100000"),
                       dict(b=hospital_bill.replace("DEMO-POL-001", "ANOTHER-ID")),
                       dict(p=policy + "\nPolicy Number: OTHER-ID"),
                       dict(p=policy.replace("Clause 3:", "Clause 2:")),
                       dict(s=settlement_letter.replace("Copayment", "Room rent"))]:
            with self.subTest(change=change), self.assertRaises(LayoutError):
                original(**change)

    def test_reject_invalid_numbers_and_totals(self):
        for value in ("1,0,000", "-10000", "10000.999", "10000x", "9999"):
            with self.subTest(value=value), self.assertRaises(LayoutError):
                original(b=hospital_bill.replace("Doctor fees: INR 10000", "Doctor fees: INR " + value))
        with self.assertRaises(LayoutError):
            original(s=settlement_letter.replace("77400", "77401"))
        with self.assertRaises(LayoutError):
            original(b=hospital_bill.replace("3 days", "4 days"))

    def test_reject_missing_marker_and_excess_pages(self):
        with self.assertRaises(LayoutError):
            original(marker="")
        with self.assertRaises(LayoutError):
            original(b="\f".join([hospital_bill] * 9))

    def test_all_deductions_match(self):
        s = settlement_letter.replace("12000", "9000").replace("8600", "8900")
        s = s.replace("22600", "19900").replace("77400", "80100")
        result = audit(original(s=s))
        self.assertEqual(result["status"], "MATCH")
        self.assertEqual(result["payout_gap"], 0)


if __name__ == "__main__":
    unittest.main()
