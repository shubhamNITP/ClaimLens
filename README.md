# ClaimLens

**AI-assisted health insurance settlement auditor** built with React, FastAPI, LangChain, Ollama, hybrid retrieval, and a deterministic Python rules engine.

ClaimLens is a learning and portfolio project that analyses a supported set of **synthetic health-insurance documents**. It extracts policy terms, hospital-bill values, and insurer deductions; independently calculates an expected settlement; compares the result with the settlement letter; and presents policy-clause evidence for items that need review.

> **Important:** ClaimLens is a prototype, not an insurer, medical provider, legal service, or financial adviser. It is currently designed for synthetic demonstration documents only. Do not upload real patient, policyholder, or confidential insurance documents.

## Features

- **PDF intake and preview** for a policy, hospital bill, and settlement letter.
- **Structured extraction** using a local Ollama language model and Pydantic schemas.
- **Input validation** for required fields, document consistency, bill arithmetic, and supported policy wording.
- **Deterministic settlement calculation** using Python's `Decimal` type rather than asking an LLM to calculate money.
- **Hybrid retrieval** combining BM25 keyword search and dense vector retrieval.
- **Reciprocal Rank Fusion (RRF)** to combine the two retrieval rankings.
- **Cross-Encoder reranking** with `cross-encoder/ms-marco-MiniLM-L6-v2`.
- **Evidence-backed findings** with policy clause references, source quotes, and page numbers.
- **Audit history** stored in MongoDB, with endpoints to list and reopen saved reports.
- **React interface** for document upload, report review, history, and PDF export.
- **Automated tests** for PDF parsing, document validation, and reranker behavior.

## How it works

1. **Upload:** The user supplies a policy PDF, hospital bill PDF, and settlement-letter PDF.
2. **Parse and validate:** ClaimLens extracts text and structured values, checks document identifiers, and validates arithmetic and supported document structure.
3. **Retrieve policy evidence:** BM25 and dense retrieval find candidate policy clauses. RRF merges their rankings, then a Cross-Encoder reranks the candidates.
4. **Calculate independently:** The rules engine applies the supported sequence: room-rent adjustment, deductible, copayment, and available sum-insured limit.
5. **Reconcile:** ClaimLens compares the calculated result with the insurer's settlement and identifies deduction differences.
6. **Report and save:** The API returns a report with evidence and saves the audit to MongoDB when the database is available.

### Retrieval pipeline

```text
User question
    ├── BM25 keyword retrieval
    └── Dense vector retrieval (nomic-embed-text)
                 |
                 v
     Reciprocal Rank Fusion (RRF, k = 60)
                 |
                 v
       Cross-Encoder reranking
                 |
                 v
        Ranked policy clauses
                 |
                 v
      Evidence and source citations
```

The Cross-Encoder scores each query-document pair. Its scores are ranking scores, not calibrated probabilities.

## Technology stack

| Layer | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript, CSS |
| Backend API | Python, FastAPI, Uvicorn, Pydantic |
| LLM extraction | Ollama, LangChain, `qwen2.5:3b` |
| Embeddings | Ollama, `nomic-embed-text` |
| Retrieval | ChromaDB, BM25, Reciprocal Rank Fusion |
| Reranking | Sentence Transformers Cross-Encoder |
| Calculation | Python `Decimal` |
| PDF processing | PyMuPDF |
| Persistence | MongoDB, PyMongo |

## Project structure

```text
ClaimLens/
├── backend/
│   ├── claimlens_api.py       # FastAPI application and audit endpoints
│   ├── extractor.py           # PDF text and structured extraction
│   ├── pdf_layouts.py         # Supported multi-page PDF parsing
│   ├── rules_engine.py        # Deterministic settlement calculation
│   ├── auditor.py             # Settlement reconciliation
│   ├── rag.py                 # Dense retrieval and LLM chain
│   ├── hybrid_rag.py          # BM25 + dense retrieval + RRF + reranking
│   ├── rag_evidence.py        # Policy evidence and citations
│   ├── reranker.py            # Cross-Encoder reranking
│   ├── audit_store.py         # MongoDB persistence
│   ├── validator.py           # Extraction and input validation
│   ├── test_pdf_layouts.py
│   └── test_reranker.py
├── data/
│   ├── synthetic_policy.pdf
│   ├── hospital_bill.pdf
│   ├── settlement_letter.pdf
│   └── layout_demo/           # Synthetic multi-page test documents
├── frontend/
│   ├── src/
│   ├── package.json
│   └── vite.config.js
├── .gitignore
└── README.md
```

## Prerequisites

Install the following before running ClaimLens:

- Python 3.13 (the project has been tested in a Python 3.13 virtual environment).
- Node.js **20.19+** or **22.12+**.
- Ollama.
- MongoDB Community Server for persistent audit history.

## Local setup

### 1. Clone the repository

```powershell
git clone https://github.com/shubhamNITP/ClaimLens.git
cd ClaimLens
```

### 2. Download the local Ollama models

Start Ollama, then run:

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

ClaimLens uses `qwen2.5:3b` for structured extraction and `nomic-embed-text` for embeddings. The Cross-Encoder model is downloaded from Hugging Face the first time reranking is used; subsequent runs can use the local cache.

### 3. Set up the backend

Open a terminal in the project root:

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install fastapi uvicorn python-multipart pymongo pymupdf httpx pydantic langchain langchain-core langchain-ollama langchain-chroma langchain-community chromadb rank-bm25 sentence-transformers
```

The MongoDB connection defaults to:

```text
mongodb://127.0.0.1:27017/
```

To use a different MongoDB instance, set `CLAIMLENS_MONGODB_URI` in your environment. Do not commit credentials or `.env` files.

Start the API from the `backend` directory:

```powershell
python -m uvicorn claimlens_api:app --reload
```

The API runs at `http://127.0.0.1:8000`. Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

### 4. Set up the frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api/` requests to the FastAPI server at `127.0.0.1:8000`.

### 5. Check service health

- API: `http://127.0.0.1:8000/health`
- MongoDB: `http://127.0.0.1:8000/health/db`

MongoDB is used for persistent audit history. The calculation API can start if MongoDB is unavailable, but history and persistence will not be available until the database connection is restored.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Check API health |
| `GET` | `/health/db` | Check MongoDB connectivity |
| `POST` | `/audit/demo` | Run the bundled synthetic demo |
| `POST` | `/audit/preview` | Preview uploaded PDF extraction |
| `POST` | `/audit/upload` | Audit the supplied synthetic PDFs |
| `GET` | `/audits` | List saved audit summaries |
| `GET` | `/audits/{audit_id}` | Retrieve a saved audit report |

## Run tests

From the `backend` directory, with the virtual environment activated:

```powershell
python -m unittest discover -v
```

The current backend test suite contains **21 tests** covering PDF layouts, multi-page parsing, validation, evidence-page checks, and Cross-Encoder reranking logic.

## Current scope and limitations

- The upload workflow accepts **text-based PDFs**, not scanned documents requiring OCR.
- Each uploaded PDF is limited to **2 MiB** by the current API.
- The upload parser intentionally supports a defined synthetic six-clause policy template and matching synthetic bill and settlement-letter formats. It does **not** support arbitrary real-world insurer documents yet.
- The Cross-Encoder is a general passage-ranking model, not a model fine-tuned on insurance policies. Its value should be measured on a labelled retrieval benchmark before claiming an accuracy improvement.
- Authentication, production deployment, and broad real-world document support are not implemented.
- Audit findings are intended to highlight items for human review. They do not establish that an insurer has acted incorrectly or determine legal entitlement to a claim.

## Development status

The project currently demonstrates the local document-to-audit workflow: structured extraction, deterministic calculation, hybrid retrieval, Cross-Encoder reranking, source-linked evidence, MongoDB audit history, and a React reporting interface.

Further work includes a labelled retrieval-quality benchmark, authentication, deployment, and support for more document formats.

## Author

**Shubham Chaudhary**  
GitHub: [@shubhamNITP](https://github.com/shubhamNITP)

---

*ClaimLens is an educational software project. All bundled demonstration claims and documents are synthetic.*
