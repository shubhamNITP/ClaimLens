
from decimal import Decimal, ROUND_HALF_UP


def money(value):

    if value is None:
        raise ValueError("Required financial value is missing.")

    return Decimal(str(value))


def round_money(value):

    return value.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def calculate_expected_settlement(
    policy,
    bill,
    available_sum_insured
):

    # Step 1: Get financial values

    total_bill = money(bill.total_bill)

    actual_room_rent = money(
        bill.room_rent_per_day
    )

    allowed_room_rent = money(
        policy.room_rent_limit
    )

    days = money(bill.hospitalization_days)

    deductible = money(policy.deductible)

    copayment_percentage = money(
        policy.copayment_percentage
    )

    available_limit = money(
        available_sum_insured
    )

    sum_insured = money(policy.sum_insured)

    zero = Decimal("0")

    # Step 2: Validate hospital bill arithmetic

    calculated_room_rent = actual_room_rent * days

    if calculated_room_rent != money(bill.total_room_rent):
        raise ValueError("Room rent amount mismatch.")

    calculated_bill = (
        money(bill.total_room_rent)
        + money(bill.surgery_charges)
        + money(bill.medicine_charges)
        + money(bill.diagnostic_charges)
        + money(bill.doctor_fees)
    )

    if calculated_bill != total_bill:
        raise ValueError("Hospital bill total mismatch.")

    if not zero <= available_limit <= sum_insured:
        raise ValueError("Invalid available sum insured.")

    # Step 3: Calculate room rent deduction

    room_rent_deduction = (
        max(zero, actual_room_rent - allowed_room_rent)
        * days
    )

    remaining_amount = total_bill - room_rent_deduction

    # Step 4: Apply deductible

    deductible_applied = min(
        deductible,
        remaining_amount
    )

    remaining_amount -= deductible_applied

    # Step 5: Calculate copayment

    copayment = round_money(
        remaining_amount
        * copayment_percentage
        / Decimal("100")
    )

    remaining_amount -= copayment

    # Step 6: Apply available sum insured limit

    expected_settlement = min(
        remaining_amount,
        available_limit
    )

    limit_deduction = (
        remaining_amount - expected_settlement
    )

    total_deductions = (
        total_bill - expected_settlement
    )

    # Step 7: Return calculation results

    return {
        "total_bill": round_money(total_bill),

        "room_rent_deduction": round_money(
            room_rent_deduction
        ),

        "deductible": round_money(
            deductible_applied
        ),

        "copayment": copayment,

        "sum_insured_limit_deduction": round_money(
            limit_deduction
        ),

        "total_deductions": round_money(
            total_deductions
        ),

        "expected_settlement": round_money(
            expected_settlement
        )
    }
