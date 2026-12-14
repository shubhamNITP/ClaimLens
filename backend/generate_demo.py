
from pathlib import Path
import pymupdf

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"

DATA_DIR.mkdir(exist_ok=True)


def create_pdf(filename, title, content):

    document = pymupdf.open()

    page = document.new_page()

    page.insert_text(
        (50, 50),
        title,
        fontsize=18,
        fontname="hebo"
    )

    page.insert_text(
        (50, 80),
        "SYNTHETIC DOCUMENT - FOR TESTING ONLY",
        fontsize=10,
        color=(0.8, 0, 0)
    )

    remaining = page.insert_textbox(
        pymupdf.Rect(50, 110, 545, 790),
        content.strip(),
        fontsize=12,
        fontname="helv"
    )

    if remaining < 0:
        document.close()
        raise ValueError("Content does not fit on page.")

    path = DATA_DIR / filename

    document.save(str(path))
    document.close()

    print("Created:", path)


# Document 1: Insurance Policy

policy = """
Policy Number: DEMO-POL-001

Clause 1: Sum Insured
Maximum sum insured is INR 500000.
The available sum insured is INR 500000.

Clause 2: Room Rent
Room rent is limited to INR 5000 per day.
Only excess room rent shall be deducted.
No proportionate deduction applies to other
hospital expenses due to excess room rent.

Clause 3: Deductible
A deductible of INR 2000 applies per claim.

Clause 4: Copayment
A copayment of 10 percent applies after the
room rent adjustment and deductible.

Clause 5: Calculation Order
First apply the room rent adjustment.
Next apply the deductible.
Then apply the copayment.
Finally apply the available sum insured limit.

Clause 6: Coverage
Surgery, medicines, diagnostic tests and
doctor fees in the demo bill are fully eligible
before the adjustments described above.
"""


# Document 2: Hospital Bill

hospital_bill = """
Bill Number: DEMO-BILL-001
Policy Number: DEMO-POL-001
Patient: Demo Patient

Hospitalization duration: 3 days

Room rent per day: INR 8000
Total room rent: INR 24000

Surgery charges: INR 50000
Medicine charges: INR 10000
Diagnostic tests: INR 6000
Doctor fees: INR 10000

Total hospital bill: INR 100000
"""


# Document 3: Settlement Letter

settlement_letter = """
Claim Number: DEMO-CLAIM-001
Policy Number: DEMO-POL-001

Claimed amount: INR 100000

Deduction 1:
Category: Room rent
Amount: INR 12000
Reason: Room rent exceeded the policy limit.
Policy reference: Clause 2

Deduction 2:
Category: Deductible
Amount: INR 2000
Reason: Mandatory policy deductible.
Policy reference: Clause 3

Deduction 3:
Category: Copayment
Amount: INR 8600
Reason: 10 percent copayment after adjustments.
Policy reference: Clause 4

Total deductions: INR 22600

Final settled amount: INR 77400

Claim status: Partially settled
"""


if __name__ == "__main__":

    create_pdf(
        "synthetic_policy.pdf",
        "Health Insurance Policy",
        policy
    )

    create_pdf(
        "hospital_bill.pdf",
        "Hospital Bill",
        hospital_bill
    )

    create_pdf(
        "settlement_letter.pdf",
        "Claim Settlement Letter",
        settlement_letter
    )
