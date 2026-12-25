import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path, PureWindowsPath
from threading import Lock
from types import SimpleNamespace
from typing import Literal

import httpx
from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pymongo.errors import ConnectionFailure, PyMongoError

from audit_store import AuditStore
from auditor import audit_settlement
from extractor import (
    extract_hospital_bill, extract_pdf_text, extract_policy, extract_settlement_letter,
)
from pdf_layouts import MARKER, LayoutError, parse_claim
from rag_evidence import build_evidence, upload_evidence
from rules_engine import calculate_expected_settlement
from validator import extract_required, validate_policy, validate_settlement

DATA = Path(__file__).resolve().parent.parent / "data"
MAX_FILE = 2 * 1024 * 1024
audit_lock = Lock()
logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Keep the audit routes available when MongoDB is offline or misconfigured.
    try:
        store = AuditStore()
    except (PyMongoError, ValueError, OSError) as error:
        logger.warning("Could not configure MongoDB (%s)", type(error).__name__)
        store = None
    app.state.store = store
    try:
        yield
    finally:
        if store is not None:
            store.close()


app = FastAPI(
    title="ClaimLens", version="0.4.0", lifespan=lifespan,
    description="Local synthetic claims only. Completed reports are saved to MongoDB when available.",
)


def history_store() -> AuditStore:
    store = getattr(app.state, "store", None)
    if store is None:
        raise ConnectionFailure("MongoDB client is unavailable.")
    return store


@app.exception_handler(PyMongoError)
async def database_error(request: Request, error: PyMongoError):
    logger.warning("MongoDB operation failed (%s)", type(error).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "MongoDB unavailable. Check the server, URI and database permissions."},
    )


# 1. Both routes return the same response. Decimal amounts stay exact in JSON.
class Deduction(BaseModel):
    category: str
    letter: Decimal
    engine: Decimal
    difference: Decimal
    finding: Literal["MATCH", "REVIEW", "BASE_CHANGED"]


class Citation(BaseModel):
    category: str
    status: Literal["REVIEW", "BASE_CHANGED"]
    explanation: str
    source: str
    page: int
    end_page: int | None = None
    clause: str
    quote: str
    method: str


class MissingEvidence(BaseModel):
    category: str
    status: Literal["NO_EVIDENCE"]
    reason: str


class PreviewField(BaseModel):
    label: str
    value: str
    page: int
    kind: Literal["money", "days", "percent", "text"]


class PreviewDocument(BaseModel):
    role: Literal["policy", "bill", "settlement"]
    pages: int
    fields: list[PreviewField]


class PdfPreview(BaseModel):
    documents: list[PreviewDocument]


class AuditReport(BaseModel):
    claim_number: str
    status: Literal["MATCH", "REVIEW"]
    currency: Literal["INR"] = "INR"
    total_bill: Decimal
    expected_settlement: Decimal
    settled_amount: Decimal
    payout_gap: Decimal
    deductions: list[Deduction]
    evidence_status: Literal["COMPLETE", "INCOMPLETE", "UNAVAILABLE", "NOT_NEEDED"]
    evidence: list[Citation | MissingEvidence]
    warning: str | None = None


class AuditRun(AuditReport):
    audit_id: str | None
    created_at: datetime
    source: Literal["demo", "upload"]
    saved: bool
    storage_warning: str | None = None


class AuditSummary(BaseModel):
    audit_id: str
    created_at: datetime
    source: Literal["demo", "upload"]
    claim_number: str
    status: Literal["MATCH", "REVIEW"]
    currency: Literal["INR"]
    total_bill: Decimal
    expected_settlement: Decimal
    settled_amount: Decimal
    payout_gap: Decimal
    evidence_status: str


@app.get("/health")
def health():
    """Check the web server without contacting Ollama."""
    return {"service": "ClaimLens", "status": "ok"}


@app.get("/health/db", tags=["History"])
def database_health():
    """Ping MongoDB. A 503 here does not prevent new calculations."""
    return history_store().ping()


@app.get("/audits", response_model=list[AuditSummary], tags=["History"])
def list_audits(
    claim_number: str | None = Query(None, min_length=1, max_length=128),
    status: Literal["MATCH", "REVIEW"] | None = None,
    skip: int = Query(0, ge=0, le=100000),
    limit: int = Query(20, ge=1, le=100),
):
    """List saved audits, newest first. Filters are optional."""
    return history_store().recent(
        claim_number=claim_number, status=status, skip=skip, limit=limit,
    )


@app.get("/audits/{audit_id}", response_model=AuditRun, tags=["History"])
def read_audit(audit_id: str):
    """Reopen a saved report with its original evidence, without running Ollama."""
    if not re.fullmatch(r"[0-9a-fA-F]{24}", audit_id):
        raise HTTPException(422, "Use the 24-character audit_id from /audits.")
    report = history_store().get(audit_id)
    if report is None:
        raise HTTPException(404, "No saved audit has this ID.")
    return AuditRun(**report, saved=True)


# 2. The demo uses files on disk. Uploads never replace those files.
def read_demo():
    texts = []
    for name in ("synthetic_policy.pdf", "hospital_bill.pdf", "settlement_letter.pdf"):
        path = DATA / name
        if not path.is_file():
            raise HTTPException(503, f"Missing data/{name}. Check the demo files.")
        try:
            texts.append(extract_pdf_text(path))
        except (ValueError, OSError, RuntimeError) as error:
            raise HTTPException(422, f"Cannot read {name}. Check the demo PDF.") from error
    return texts


def read_upload(upload: UploadFile, role: str) -> bytes:
    """Read a bounded, text-based PDF. Never use the submitted name as a path."""
    raw = upload.file.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise HTTPException(413, f"{role} exceeds 2 MiB.")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(415, f"{role} must be a PDF file.")
    return raw


def validate_documents(texts):
    """Enforce the rule order and coverage supported by the Day 8 engine."""
    from generate_demo import policy as template

    titles = ("Health Insurance Policy", "Hospital Bill", "Claim Settlement Letter")
    for title, text in zip(titles, texts):
        if MARKER not in text:
            raise HTTPException(422, "Only synthetic demo PDFs are supported.")
        if not text.strip().startswith(title):
            raise HTTPException(422, f"Wrong file in the {title} field. Check the upload order.")
    ids = [extract_required(r"^Policy Number:[ \t]*([\w-]+)[ \t]*$", t, "policy number")
           for t in texts]
    if len(set(ids)) != 1:
        raise HTTPException(422, "The three PDFs have different policy numbers.")

    # Vary the ID and numeric parameters, but refuse unfamiliar policy semantics.
    def shape(body):
        body = " ".join(body.split())
        body = re.sub(r"^Policy Number: [\w-]+ ", "Policy Number: ID ", body)
        body = re.sub(r"INR \d+\b", "INR NUM", body)
        return re.sub(r"copayment of \d+(?:\.\d+)? percent", "copayment of NUM percent", body)

    if shape(texts[0].split(MARKER, 1)[1]) != shape(template):
        raise HTTPException(422, "Unsupported policy wording. Use the six-clause synthetic template.")


# 3. Check the extracted values even if the calculated result appears to match.
def check_amounts(policy, bill, letter, texts):
    p, b, s = texts
    checks = [
        ("sum insured", policy.sum_insured, p, r"Maximum sum insured is INR (\d+)\."),
        ("daily limit", policy.room_rent_limit, p, r"limited to INR (\d+) per day\b"),
        ("deductible", policy.deductible, p, r"deductible of INR (\d+) applies per claim\b"),
        ("stay", bill.hospitalization_days, b, r"^Hospitalization duration: (\d+) days?\b"),
        ("daily rent", bill.room_rent_per_day, b, r"^Room rent per day: INR (\d+)$"),
        ("room total", bill.total_room_rent, b, r"^Total room rent: INR (\d+)$"),
        ("surgery", bill.surgery_charges, b, r"^Surgery charges: INR (\d+)$"),
        ("medicine", bill.medicine_charges, b, r"^Medicine charges: INR (\d+)$"),
        ("diagnostics", bill.diagnostic_charges, b, r"^Diagnostic tests: INR (\d+)$"),
        ("doctor fees", bill.doctor_fees, b, r"^Doctor fees: INR (\d+)$"),
        ("bill total", bill.total_bill, b, r"^Total hospital bill: INR (\d+)$"),
        ("paid amount", letter.settled_amount, s, r"^Final settled amount: INR (\d+)$"),
        ("deductions total", letter.total_deductions, s, r"^Total deductions: INR (\d+)$"),
    ]
    for label, value, source, pattern in checks:
        if value != int(extract_required(pattern, source, label)):
            raise HTTPException(422, f"Check the extracted {label} against the PDF.")


# 4. Uploads use the current file. The built-in demo keeps its original index.
def collect_evidence(report, policy, texts=None, *, claim=None, source=None):
    if report["status"] == "MATCH":
        return "NOT_NEEDED", [], None
    warning = None
    try:
        if claim is not None:
            from extractor import llm
            rows, warning = upload_evidence(report, claim, source, llm)
        else:
            from rag import PDF_PATH, llm
            if Path(PDF_PATH).resolve() != (DATA / "synthetic_policy.pdf").resolve():
                return "UNAVAILABLE", [], "Check the synthetic policy path in rag.py."
            from hybrid_rag import hybrid_search
            rows = build_evidence(report, policy, *texts, search=hybrid_search, llm=llm)
    except Exception as error:
        logger.warning("Policy retrieval failed (%s)", type(error).__name__)
        return "UNAVAILABLE", [], "Policy retrieval failed. Check the source PDF and local models."

    if any(row["status"] == "CHECK_INPUT" for row in rows):
        raise HTTPException(422, "Policy evidence conflicts with the extracted data.")
    flagged = {r["category"] for r in report["deductions"] if r["finding"] != "MATCH"}
    supported = {r["category"] for r in rows if r.get("quote")}
    if supported != flagged:
        return "INCOMPLETE", rows, "Some flagged deductions have no matching clause. " + (warning or "")
    return "COMPLETE", rows, warning


def finish_audit(policy, bill, letter, available, *, texts=None, claim=None, source=None):
    """Both input paths share the original calculator and settlement reconciliation."""
    calculation = calculate_expected_settlement(policy, bill, available)
    report = audit_settlement(policy, letter, calculation)
    if report["status"] == "CHECK_INPUT":
        raise HTTPException(422, report["reason"])
    state, evidence, warning = collect_evidence(
        report, policy, texts, claim=claim, source=source,
    )
    return AuditReport(
        claim_number=letter.claim_number, total_bill=calculation["total_bill"],
        evidence_status=state, evidence=evidence, warning=warning, **report,
    )


# 5. Keep LangChain structured extraction in the original demo.
def audit_texts(texts):
    validate_documents(texts)
    policy_text, bill_text, letter_text = texts
    policy = validate_policy(extract_policy(policy_text), policy_text)
    bill = extract_hospital_bill(bill_text)
    letter = validate_settlement(extract_settlement_letter(letter_text), letter_text)
    check_amounts(policy, bill, letter, texts)
    available = int(extract_required(
        r"available sum insured is\s+INR\s+(\d+)\.?\s*$",
        policy_text, "available sum insured"
    ))
    return finish_audit(policy, bill, letter, available, texts=texts)


def run_audit(files=None, *, preview=False):
    # One audit at a time on a single local Uvicorn worker.
    if not audit_lock.acquire(blocking=False):
        raise HTTPException(429, "An audit is running. Wait for it to finish.")
    try:
        if files is None:
            return audit_texts(read_demo())
        policy, bill, settlement = files
        claim = parse_claim(
            read_upload(policy, "policy"), read_upload(bill, "hospital bill"),
            read_upload(settlement, "settlement letter"),
        )
        if preview:
            return claim.preview()
        name = PureWindowsPath(policy.filename or "uploaded_policy.pdf").name
        label = re.sub(r"[^a-zA-Z0-9_. -]", "_", name)[:120]
        return finish_audit(
            SimpleNamespace(**claim.policy.values), SimpleNamespace(**claim.bill.values),
            SimpleNamespace(**claim.settlement.values), claim.policy.values["available_sum_insured"],
            claim=claim, source=label or "uploaded_policy.pdf",
        )
    except LayoutError as error:
        raise HTTPException(422, str(error)) from error
    except HTTPException:
        raise
    except (ConnectionError, httpx.RequestError, TimeoutError) as error:
        raise HTTPException(503, "Cannot reach Ollama. Check that it is running.") from error
    except (ValueError, ArithmeticError) as error:
        raise HTTPException(422, "Check the PDF fields, extracted amounts and totals.") from error
    except Exception as error:
        logger.error("Audit failed (%s)", type(error).__name__)
        raise HTTPException(500, "Audit failed. Check the local server and Ollama.") from error
    finally:
        audit_lock.release()


# 6. Save only the validated report. Never pass file data or full PDF texts to MongoDB.
def record_run(report: AuditReport, source: Literal["demo", "upload"]) -> AuditRun:
    now = datetime.now(timezone.utc)
    # BSON dates use milliseconds. Align the POST and later GET timestamps.
    created = now.replace(microsecond=(now.microsecond // 1000) * 1000)
    snapshot = report.model_dump(mode="python")
    snapshot.update(source=source, created_at=created)
    try:
        audit_id = history_store().save(snapshot)
    except (PyMongoError, ArithmeticError) as error:
        logger.warning("MongoDB save not confirmed (%s)", type(error).__name__)
        return AuditRun(
            **snapshot, audit_id=None, saved=False,
            storage_warning="Save not confirmed. Check /health/db and /audits before retrying.",
        )
    return AuditRun(**snapshot, audit_id=audit_id, saved=True)


@app.post("/audit/demo", response_model=AuditRun)
def audit_demo():
    """Run the local demo. Check saved and audit_id to confirm persistence."""
    return record_run(run_audit(), "demo")


@app.post("/audit/preview", response_model=PdfPreview)
def preview_upload(
    policy: UploadFile = File(..., json_schema_extra={"format": "binary"}),
    bill: UploadFile = File(..., json_schema_extra={"format": "binary"}),
    settlement: UploadFile = File(..., json_schema_extra={"format": "binary"}),
):
    """Check synthetic PDF fields and page numbers without inference or saving an audit."""
    return run_audit((policy, bill, settlement), preview=True)


@app.post("/audit/upload", response_model=AuditRun)
def audit_upload(
    policy: UploadFile = File(..., description="Synthetic six-clause policy",
                              json_schema_extra={"format": "binary"}),
    bill: UploadFile = File(..., description="Synthetic hospital bill",
                              json_schema_extra={"format": "binary"}),
    settlement: UploadFile = File(..., description="Synthetic claim settlement letter",
                              json_schema_extra={"format": "binary"}),
):
    """Upload three synthetic PDFs, each with 1–8 digital text pages up to 2 MiB.

    Supports the original claim and the alternate layouts in data/layout_demo.

    All policy numbers must match. A positive payout_gap is a difference to review.
    """
    return record_run(run_audit((policy, bill, settlement)), "upload")
