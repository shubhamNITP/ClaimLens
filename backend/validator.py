 
import re


def extract_required(pattern, text, field_name):

    matches = re.findall(
        pattern,
        text,
        flags=re.IGNORECASE | re.MULTILINE
    )

    if len(matches) != 1:
        raise ValueError(
            f"Missing or ambiguous evidence for {field_name}"
        )

    return matches[0]


def validate_policy(policy, policy_text):

    copayment = extract_required(
        r"copayment of\s+(\d+(?:\.\d+)?)\s*(?:percent|%)",
        policy_text,
        "copayment_percentage"
    )

    data = policy.model_dump()

    verified_value = float(copayment)

    if data["copayment_percentage"] != verified_value:
        print("Corrected copayment using source evidence.")

    data["copayment_percentage"] = verified_value

    return type(policy).model_validate(data)


def validate_settlement(settlement, settlement_text):

    claim_number = extract_required(
        r"^Claim Number:[ \t]*([\w-]+)",
        settlement_text,
        "claim_number"
    )

    claimed_amount = extract_required(
        r"^Claimed amount:[ \t]*INR[ \t]+(\d+)",
        settlement_text,
        "claimed_amount"
    )

    data = settlement.model_dump()

    data["claim_number"] = claim_number
    data["claimed_amount"] = int(claimed_amount)

    if not data["deductions"]:
        raise ValueError("No deductions extracted.")

    blocks = re.split(
        r"^[ \t]*Deduction[ \t]+\d+[ \t]*:",
        settlement_text,
        flags=re.IGNORECASE | re.MULTILINE
    )[1:]

    evidence = {}

    for block in blocks:

        category = extract_required(
            r"^Category:[ \t]*(.+)$",
            block,
            "deduction category"
        ).strip().lower()

        amount = extract_required(
            r"^Amount:[ \t]*INR[ \t]+(\d+)",
            block,
            "deduction amount"
        )

        reason = extract_required(
            r"^Reason:[ \t]*(.+)$",
            block,
            "deduction reason"
        ).strip()

        if category in evidence:
            raise ValueError("Ambiguous deduction category.")

        evidence[category] = {
            "amount": int(amount),
            "reason": reason
        }

    if len(data["deductions"]) != len(evidence):
        raise ValueError("Deduction count mismatch.")

    seen = set()

    for deduction in data["deductions"]:

        category = deduction["category"].strip().lower()

        if category not in evidence or category in seen:
            raise ValueError("Unverified deduction category.")

        seen.add(category)

        source = evidence[category]

        if deduction["amount"] != source["amount"]:
            raise ValueError(
                f"Deduction amount mismatch: {category}"
            )

        deduction["reason"] = source["reason"]

    return type(settlement).model_validate(data)
