"""Read supported synthetic claims by visual row, with source pages for every field.

Parsing a layout and deciding which coverage rules apply are separate steps.
Only the six supported policy rules may reach the settlement calculator.
"""
from dataclasses import dataclass, field
from decimal import Decimal
import re

import pymupdf

MARKER = "SYNTHETIC DOCUMENT - FOR TESTING ONLY"
MAX_PAGES = 8
MAX_TEXT = 48_000
TITLES = {
    "policy": {"health insurance policy", "policy schedule", "health insurance schedule"},
    "bill": {"hospital bill", "hospital invoice", "itemised hospital bill", "hospital statement"},
    "settlement": {"claim settlement letter", "settlement advice", "claim settlement statement"},
}
# No signed amounts, fractions of a paisa, or guessing at invalid grouping.
NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}|[0-9]+)(?:\.[0-9]{1,2})?"
MONEY = rf"(?:(?:INR|Rs\.?|₹)\s*)?({NUMBER})"
SEP = r"(?:\s*[:=|]\s*|\s+)"
IDENTIFIER = r"[a-zA-Z0-9][a-zA-Z0-9_/-]{0,95}"
ID_LABEL = r"policy (?:number|no\.?|id|#)"


class LayoutError(ValueError):
    """Safe message for the person choosing the PDFs."""


@dataclass(frozen=True)
class Row:
    page: int
    text: str


@dataclass
class Document:
    role: str
    pages: int
    rows: list[Row]
    values: dict = field(default_factory=dict)
    fields: list[dict] = field(default_factory=list)

    def add(self, key, label, value, page, kind="money"):
        if key in self.values:
            raise LayoutError(f"{self.role.title()}, page {page}. Repeated {label.lower()}. Use one value.")
        self.values[key] = value
        self.fields.append(dict(label=label, value=str(value), page=page, kind=kind))

    def require(self, keys):
        missing = [key.replace("_", " ") for key in keys if key not in self.values]
        if missing:
            raise LayoutError(f"{self.role.title()}. Missing " + ", ".join(missing) + ".")

    def preview(self):
        return dict(role=self.role, pages=self.pages, fields=self.fields)


def visual_rows(page):
    """Join words on the same printed line, including separately drawn table cells."""
    words = page.get_text("words")
    if len(words) > 5000:
        raise LayoutError(f"Page {page.number + 1} exceeds 5,000 words.")
    if not words:
        raise LayoutError(f"Page {page.number + 1} needs readable digital text. Scans are unsupported.")
    # Each tuple contains x0, y0, x1, y1, word and the PDF's internal indices.
    ordered = sorted(words, key=lambda w: (w[1] + w[3]) / 2)
    group = []
    for word in ordered:
        mid = (word[1] + word[3]) / 2
        if group and mid - anchor > 3.5:
            yield " ".join(w[4] for w in sorted(group, key=lambda w: w[0]))
            group = []
        if not group:
            anchor = mid
        group.append(word)
    if group:
        yield " ".join(w[4] for w in sorted(group, key=lambda w: w[0]))


def read_document(raw, role):
    """Keep only text in memory. A filename never identifies a policy or a local path."""
    rows, ids = [], []
    marker = title = False
    size = 0
    try:
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            if not pdf.is_pdf or pdf.needs_pass or pdf.is_encrypted or not 1 <= len(pdf) <= MAX_PAGES:
                raise LayoutError(f"Choose an unencrypted PDF with 1–{MAX_PAGES} text pages.")
            count = len(pdf)
            for number, page in enumerate(pdf, 1):
                before = len(rows)
                for line in visual_rows(page):
                    text = " ".join(line.split())
                    size += len(text)
                    if size > MAX_TEXT or len(text) > 1200:
                        raise LayoutError("This document is too long. Use a short synthetic sample.")
                    # Running footers can share the row with the synthetic marker.
                    text = re.sub(r"\s+page\s+\d+(?:\s*(?:of|/)\s*\d+)?$", "", text, flags=re.I)
                    if text.casefold() in TITLES[role]:
                        title = True
                    elif re.fullmatch(r"synthetic document\s*[-–—]\s*for testing only", text, re.I):
                        marker = True
                    elif re.fullmatch(r"(?:page\s*)?\d+\s*(?:of|/)\s*\d+|page\s+\d+", text, re.I):
                        continue
                    elif match := re.fullmatch(ID_LABEL + SEP + f"({IDENTIFIER})", text, re.I):
                        ids.append((match[1], number))
                    else:
                        rows.append(Row(number, text))
                if len(rows) == before:
                    raise LayoutError(f"Page {number} has no readable content beyond its header.")
    except LayoutError as exc:
        raise LayoutError(f"{role.title()}. {exc}") from exc
    except (ValueError, RuntimeError, OSError) as exc:
        raise LayoutError(f"Cannot read the {role} PDF. Check the file.") from exc
    if not marker:
        raise LayoutError(f"{role.title()}. Only synthetic demo PDFs marked '{MARKER}' are supported.")
    if not title:
        raise LayoutError(f"Check the upload order. The {role} title is missing or unsupported.")
    if not ids or len({value for value, _ in ids}) != 1:
        raise LayoutError(f"{role.title()}. Missing or conflicting policy numbers.")
    doc = Document(role, count, rows)
    doc.add("policy_number", "Policy number", *ids[0], "text")
    return doc


def amount(raw):
    # The caller has already verified the entire currency token using MONEY.
    value = Decimal(raw.replace(",", ""))
    if value > 999_999_999_999:
        raise LayoutError("Amount outside the supported demo range.")
    return value


@dataclass(frozen=True)
class Clause:
    number: str
    topic: str
    heading: Row
    lines: tuple[Row, ...]

    @property
    def body(self):
        return " ".join(row.text for row in self.lines)

    @property
    def text(self):
        return self.heading.text + "\n" + self.body

    def pages_for(self, quote):
        """Locate an exact extract in the original rows, even across a page break."""
        start = self.body.find(quote)
        if not quote or start < 0 or self.body.count(quote) != 1:
            raise LayoutError(f"Ambiguous evidence in clause {self.number}.")
        offset, pages = 0, []
        for row in self.lines:
            if offset < start + len(quote) and offset + len(row.text) > start:
                pages.append(row.page)
            offset += len(row.text) + 1
        return pages[0], pages[-1]


TOPICS = {
    "Sum insured limit": ("sum insured", "coverage limit", "sum insured limit"),
    "Room rent": ("room rent", "room and board", "room charges", "room rent limit"),
    "Deductible": ("deductible", "per-claim deductible"),
    "Copayment": ("copayment", "co-payment", "co-pay", "copay"),
    "Order": ("calculation order", "order of deductions", "calculation sequence"),
    "Coverage": ("coverage", "eligible expenses", "covered charges"),
}
HEADING = re.compile(r"(?:(?:clause|section)\s+)?(\d{1,4})\s*[:.)–—-]\s*([a-z].*)", re.I)
# Full matches prevent extra exclusions, riders or changed deduction order going unnoticed.
RULES = {
    "Sum insured limit": (
        rf"(?:maximum sum insured is |sum insured\s*:\s*){MONEY}\.?\s+"
        rf"(?:the available sum insured is |available cover\s*:\s*){MONEY}\.?",
        [("sum_insured", "Sum insured"), ("available_sum_insured", "Available cover")]),
    "Room rent": (
        rf"(?:room rent is limited to |daily room rent limit\s*:\s*){MONEY}(?: per day)?\.? "
        r"(?:only excess room rent shall be deducted|deduct only the excess room rent)\. "
        r"(?:no proportionate deduction applies to other hospital expenses due to excess room rent|"
        r"other hospital charges are not reduced proportionately)\.?",
        [("room_rent_limit", "Daily room limit")]),
    "Deductible": (
        rf"(?:a deductible of |deductible\s*:\s*){MONEY} (?:applies )?per claim\.?",
        [("deductible", "Deductible")]),
    "Copayment": (
        r"(?:a co-?payment of |co-?payment\s*:\s*)(\d{1,3}(?:\.\d{1,4})?)\s*(?:percent|%) "
        r"(?:applies )?after (?:the )?room rent adjustment and (?:the )?deductible\.?",
        [("copayment_percentage", "Copayment")]),
    "Order": (
        r"(?:first apply the room rent adjustment\. next apply the deductible\. "
        r"then apply the copayment\. finally apply the available sum insured limit|"
        r"room rent adjustment, deductible, copayment, then available cover)\.?", []),
    "Coverage": (
        r"surgery, medicines, diagnostic tests and doctor fees (?:in the demo bill )?"
        r"are fully eligible before (?:the )?adjustments(?: described above)?\.?", []),
}


def parse_policy(doc):
    blocks = []
    for row in doc.rows:
        match = HEADING.fullmatch(row.text)
        if match:
            # Some PDFs put the first sentence on the same line as its title.
            parts = re.split(r"\s*:\s*|\s+[—–-]\s+", match[2], maxsplit=1)
            heading = row
            body = []
            if len(parts) == 2:
                heading = Row(row.page, row.text[:-len(parts[1])].rstrip())
                body.append(Row(row.page, parts[1]))
            blocks.append((match[1], parts[0].casefold(), heading, body))
        elif blocks:
            blocks[-1][3].append(row)
        else:
            raise LayoutError(f"Policy, page {row.page}. Expected a numbered clause heading.")
    clauses, seen = {}, set()
    for number, title, heading, lines in blocks:
        topic = next((t for t, names in TOPICS.items() if title in names), None)
        if not topic or topic in seen or number in clauses or not lines:
            raise LayoutError(f"Policy, page {heading.page}. Unknown, repeated or empty clause {number}.")
        seen.add(topic)
        clause = Clause(number, topic, heading, tuple(lines))
        rule, keys = RULES[topic]
        match = re.fullmatch(rule, clause.body, re.I)
        if (not match or (topic == "Room rent" and "daily room rent limit" not in clause.body.casefold()
                          and " per day" not in clause.body.casefold())):
            raise LayoutError(f"Policy, page {heading.page}. Unsupported wording in clause {number} "
                              f"({title}). Check the synthetic policy rules before auditing.")
        for i, (key, label) in enumerate(keys, 1):
            # The same sum can occur twice, so locate it by its matched character offset.
            position = match.start(i)
            for row in lines:
                if position < len(row.text):
                    break
                position -= len(row.text) + 1
            doc.add(key, label, amount(match[i]), row.page,
                    "percent" if key == "copayment_percentage" else "money")
        clauses[number] = clause
    if seen != set(TOPICS):
        raise LayoutError("Policy. Missing clauses for " + ", ".join(sorted(set(TOPICS) - seen)) + ".")
    if doc.values["copayment_percentage"] > 100:
        raise LayoutError("Policy. Copayment must be between 0% and 100%.")
    if doc.values["available_sum_insured"] > doc.values["sum_insured"]:
        raise LayoutError("Policy. Available cover exceeds the sum insured.")
    return clauses

# Each entry describes a field, not a fixed position on the page.
BILL = {
    "hospitalization_days": ("Stay", r"hospitali[sz]ation duration|length of stay|stay duration|stay"),
    "room_rent_per_day": ("Daily room rent", r"room rent per day|daily room (?:rent|rate)|room rate per day"),
    "total_room_rent": ("Room total", r"total room (?:rent|charges)|room (?:rent total|total|charges)"),
    "surgery_charges": ("Surgery", r"surgery(?: charges)?|surgical (?:charges|fees)"),
    "medicine_charges": ("Medicines", r"medicine charges|medicines|pharmacy(?: charges)?"),
    "diagnostic_charges": ("Diagnostics", r"diagnostic (?:tests|charges)|diagnostics|lab tests"),
    "doctor_fees": ("Doctor fees", r"doctors?'? fees|consultation (?:charges|fees)|physician fees"),
    "total_bill": ("Hospital bill", r"total hospital bill|bill total|total bill|grand total|invoice total"),
}
LETTER = {
    "claim_number": ("Claim number", r"claim (?:number|no\.?|id|#)"),
    "claimed_amount": ("Amount claimed", r"claimed amount|amount claimed|claim amount|gross claim"),
    "total_deductions": ("Total deductions", r"total deductions|deductions total|total adjustments"),
    "settled_amount": ("Settled amount", r"final settled amount|net (?:payable|payout)|amount paid|settled amount"),
}
CATEGORY = {
    "Room rent": r"room rent(?: excess)?|excess room rent|room charges",
    "Deductible": r"deductible|policy deductible",
    "Copayment": r"co-?pay(?:ment)?",
    "Sum insured limit": r"sum insured limit|cover limit",
}
REFERENCE = r"(?:clause|section)\s+(\d{1,4})"


def field_row(doc, row, aliases):
    for key, (label, names) in aliases.items():
        pattern = {"hospitalization_days": r"(\d{1,4})\s*days?", "claim_number": f"({IDENTIFIER})"}.get(key, MONEY)
        match = re.fullmatch(f"(?:{names}){SEP}{pattern}", row.text, re.I)
        if match:
            if key == "hospitalization_days":
                if not int(match[1]):
                    raise LayoutError("Hospital bill. The stay must be at least one day.")
                doc.add(key, label, int(match[1]), row.page, "days")
            elif key == "claim_number":
                doc.add(key, label, match[1], row.page, "text")
            else:
                doc.add(key, label, amount(match[1]), row.page)
            return True
    return False


def joined_rows(doc, aliases):
    """Also allow a label and its value to occupy consecutive lines of a page."""
    rows = iter(doc.rows)
    for row in rows:
        if any(re.fullmatch(rf"(?:{names})\s*[:=]?", row.text, re.I) for _, names in aliases.values()):
            value = next(rows, None)
            if not value or value.page != row.page:
                raise LayoutError(f"{doc.role.title()}, page {row.page}. A labelled value is missing.")
            row = Row(row.page, row.text + " " + value.text)
        yield row


def parse_bill(doc):
    for row in joined_rows(doc, BILL):
        if re.fullmatch(r"(?:bill|invoice) (?:no\.?|number|id)" + SEP + IDENTIFIER +
                        r"|patient(?: name)?\s*:\s*.{1,80}|(?:item|service|description|particulars) "
                        r"(?:amount|value)(?: \(?INR\)?)?|itemised charges|stay details|charges", row.text, re.I):
            continue
        if not field_row(doc, row, BILL):
            raise LayoutError(f"Hospital bill, page {row.page}. Unrecognized charge, label or amount.")
    doc.require(BILL)
    b = doc.values
    if b["room_rent_per_day"] * b["hospitalization_days"] != b["total_room_rent"]:
        raise LayoutError("Hospital bill. Room total differs from the daily rate times the stay.")
    charges = ("total_room_rent", "surgery_charges", "medicine_charges", "diagnostic_charges", "doctor_fees")
    if sum(b[key] for key in charges) != b["total_bill"]:
        raise LayoutError("Hospital bill. The itemized charges and total differ.")


def parse_letter(doc):
    """Support numbered blocks and tables with category, amount and clause columns."""
    deductions = []
    current = None
    seen = set()

    def commit(item):
        if not {"category", "amount"} <= item.keys():
            raise LayoutError("Settlement. Each deduction needs a category and amount.")
        category = item["category"]
        if category in seen:
            raise LayoutError(f"Settlement. Repeated {category.lower()} deduction.")
        seen.add(category)
        deductions.append(dict(category=category, amount=item["amount"], reference=item.get("reference")))
        doc.fields.append(dict(label=category, value=str(item["amount"]), page=item["page"], kind="money"))

    for row in joined_rows(doc, LETTER):
        line = row.text
        if field_row(doc, row, LETTER):
            continue
        if re.fullmatch(r"claim status[: ]+.{1,60}|deductions|"
                        r"(?:category|deduction) amount(?: \(?INR\)?)? (?:policy reference|reference|clause)"
                        r"(?: reason)?", line, re.I):
            continue
        if re.fullmatch(r"deduction\s+\d+\s*[:.]?", line, re.I):
            if current is not None:
                commit(current)
            current = {}
            continue
        if current is not None:
            if m := re.fullmatch(r"category" + SEP + r"(.+)", line, re.I):
                category = next((c for c, pat in CATEGORY.items() if re.fullmatch(pat, m[1], re.I)), None)
                if category is None:
                    raise LayoutError(f"Settlement, page {row.page}. Unsupported deduction category.")
                key, value = "category", category
            elif m := re.fullmatch(r"amount" + SEP + MONEY, line, re.I):
                key, value = "amount", amount(m[1])
                current["page"] = row.page
            elif m := re.fullmatch(r"(?:policy )?reference" + SEP + REFERENCE, line, re.I):
                key, value = "reference", m[1]
            elif re.fullmatch(r"reason" + SEP + r".+", line, re.I):
                key, value = "reason", True
            else:
                raise LayoutError(f"Settlement, page {row.page}. Check the deduction fields.")
            if key in current:
                raise LayoutError(f"Settlement, page {row.page}. Duplicate {key} in a deduction.")
            current[key] = value
            continue
        for category, pattern in CATEGORY.items():
            m = re.fullmatch(rf"(?:{pattern}){SEP}{MONEY}{SEP}{REFERENCE}(?:\s+(.+))?", line, re.I)
            if m:
                if m[3] and re.search(REFERENCE, m[3], re.I):
                    raise LayoutError(f"Settlement, page {row.page}. Conflicting policy references.")
                commit(dict(category=category, amount=amount(m[1]), reference=m[2], page=row.page))
                break
        else:
            raise LayoutError(f"Settlement, page {row.page}. Unrecognized row or amount.")
    if current is not None:
        commit(current)
    doc.require(LETTER)
    s = doc.values
    if (sum(item["amount"] for item in deductions) != s["total_deductions"]
            or s["claimed_amount"] - s["total_deductions"] != s["settled_amount"]):
        raise LayoutError("Settlement. Claimed amount, itemized deductions and net payment do not reconcile.")
    s["deductions"] = deductions


@dataclass
class Claim:
    policy: Document
    bill: Document
    settlement: Document
    clauses: dict[str, Clause]

    def preview(self):
        return {"documents": [d.preview() for d in (self.policy, self.bill, self.settlement)]}


def parse_claim(policy_pdf, bill_pdf, settlement_pdf):
    policy = read_document(policy_pdf, "policy")
    bill = read_document(bill_pdf, "bill")
    letter = read_document(settlement_pdf, "settlement")
    if len({d.values["policy_number"] for d in (policy, bill, letter)}) != 1:
        raise LayoutError("The three PDFs have different policy numbers.")
    clauses = parse_policy(policy)
    parse_bill(bill)
    parse_letter(letter)
    if bill.values["total_bill"] != letter.values["claimed_amount"]:
        raise LayoutError("The letter's claimed amount differs from the hospital bill.")
    return Claim(policy, bill, letter, clauses)
