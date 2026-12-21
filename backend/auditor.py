

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PAISA = Decimal("0.01")
ZERO = Decimal("0.00")

# Keys on the left come from the settlement letter. Values come from the engine.
CATEGORIES = {
    "Room rent": "room_rent_deduction",
    "Deductible": "deductible",
    "Copayment": "copayment",
    "Sum insured limit": "sum_insured_limit_deduction",
}


def _field(record, key):
    """Support both a Pydantic object and a dictionary."""
    value = record.get(key) if isinstance(record, dict) else getattr(record, key, None)
    if value is None:
        raise ValueError(f"Missing {key}")
    return value


def _number(record, key, *, percentage=False):
    try:
        number = Decimal(str(_field(record, key)))
        if not number.is_finite() or number < 0:
            raise ValueError(f"Invalid {key}")
        if percentage:
            if number > 100:
                raise ValueError(f"{key} cannot exceed 100")
            return number
        if number != number.quantize(PAISA):
            raise ValueError(f"{key} has a fraction of a paisa")
        return number.quantize(PAISA)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid number for {key}") from exc


def audit_settlement(policy, settlement, result):
    """Return a report. An inconsistent input produces no payout estimate."""
    try:
        return _compare(policy, settlement, result)
    except ValueError as exc:
        return {"status": "CHECK_INPUT", "reason": str(exc)}


def _compare(policy, settlement, result):
    claimed = _number(settlement, "claimed_amount")
    paid = _number(settlement, "settled_amount")
    target = _number(result, "expected_settlement")
    if claimed != _number(result, "total_bill"):
        raise ValueError("Claimed amount and engine bill differ. Check the claim scope.")

    # Step 1. Reconcile the letter before interpreting any differences.
    lines = _field(settlement, "deductions")
    if not isinstance(lines, (list, tuple)):
        raise ValueError("Expected an itemized list of deductions")
    labels = {name.casefold(): name for name in CATEGORIES}
    actual = {}
    for item in lines:
        raw = str(_field(item, "category")).strip()
        name = labels.get(raw.casefold())
        if name is None:
            raise ValueError(f"Unrecognized deduction category: {raw}")
        if name in actual:
            raise ValueError(f"Repeated category: {name}. Check for duplicates.")
        actual[name] = _number(item, "amount")

    total = _number(settlement, "total_deductions")
    if sum(actual.values(), ZERO) != total or claimed - total != paid:
        raise ValueError("Letter deductions, claimed amount and payout do not reconcile.")

    expected = {name: _number(result, key) for name, key in CATEGORIES.items()}
    engine_total = _number(result, "total_deductions")
    if sum(expected.values(), ZERO) != engine_total or claimed - engine_total != target:
        raise ValueError("Rules engine deductions and payout do not reconcile.")

    # Step 2. Test the same policy percentage against each side's own base.
    rate = _number(policy, "copayment_percentage", percentage=True) / 100

    def copay_for(amounts):
        base = claimed - amounts.get("Room rent", ZERO) - amounts.get("Deductible", ZERO)
        return (base * rate).quantize(PAISA, rounding=ROUND_HALF_UP)

    if copay_for(expected) != expected["Copayment"]:
        raise ValueError("Engine copayment does not match the demo policy rate and order.")

    # Step 3. A line difference is the letter deduction minus the engine deduction.
    # After totals reconcile, an unlisted category contributes zero to the letter.
    rows = []
    for name, calculated in expected.items():
        reported = actual.get(name, ZERO)
        difference = reported - calculated
        finding = "MATCH" if difference == 0 else "REVIEW"
        if name == "Copayment":
            if reported != copay_for(actual):
                finding = "REVIEW"
            elif difference:
                finding = "BASE_CHANGED"
        rows.append({"category": name, "letter": reported, "engine": calculated,
                     "difference": difference, "finding": finding})

    return {
        "status": "REVIEW" if any(row["finding"] != "MATCH" for row in rows) else "MATCH",
        "deductions": rows,
        "expected_settlement": target,
        "settled_amount": paid,
        "payout_gap": target - paid,
    }


def print_audit(report):
    """Print plain text compatible with Windows PowerShell."""
    print("\n========== SETTLEMENT AUDIT ==========")
    print("Status:", report["status"])
    if report["status"] == "CHECK_INPUT":
        print(report["reason"])
        return

    print(f"{'Deduction (INR)':<20}{'Letter':>12}{'Engine':>12}{'Difference':>13}  Finding")
    for row in report["deductions"]:
        print(f"{row['category']:<20}{row['letter']:>12,.2f}{row['engine']:>12,.2f}"
              f"{row['difference']:>+13,.2f}  {row['finding']}")
    if any(row["finding"] == "BASE_CHANGED" for row in report["deductions"]):
        print("The copayment matches the policy rate on the letter's adjusted amount.")
    print(f"Engine payout minus letter payout: INR {report['payout_gap']:+,.2f}")
