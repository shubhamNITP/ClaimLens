# ClaimLens · Day 14

This React dashboard connects to your local Day 13 FastAPI backend. Use synthetic ClaimLens PDFs only. A difference is a reason to check the documents. It does not establish that money is owed.

## Run on Windows

Copy the contents of this frontend folder into your existing `ClaimLens\frontend` folder. Keep the backend and data folders in place. You should see `ClaimLens\frontend\package.json`.

Keep MongoDB and Ollama running. If FastAPI is already running at [port 8000](http://127.0.0.1:8000/docs), leave that terminal open and go to the second terminal.

In the first PowerShell terminal, start the backend if needed.

```powershell
Set-Location "$HOME\Documents\ClaimLens\backend"
.\venv\Scripts\Activate.ps1
python -m uvicorn claimlens_api:app --reload
```

In a second PowerShell terminal, run the following commands. Use Node.js 20.19+ on the 20.x line or 22.12 or newer. Node.js 24 is a suitable choice.

```powershell
Set-Location "$HOME\Documents\ClaimLens\frontend"
node --version
npm.cmd ci
npm.cmd test
npm.cmd run dev
```

Open [ClaimLens](http://127.0.0.1:5173/). The first install needs network access. The dashboard serves fonts and icons locally. On later starts, you can skip installation and tests. Keep FastAPI on port 8000. Vite forwards requests under `/api/` to that local server. You do not need to change CORS or expose MongoDB to the browser.

## Reproduce your result

1. Open **History** and search for **DEMO-CLAIM-001**. Select **Open**. The full report loads from MongoDB without running the model again. If the database is empty, choose **Run demo** on the new audit page.
2. Switch between **Expected** and **Letter** on the waterfall. The original letter deducts ₹3,000 more for room rent and ₹300 less for copayment. The net difference is ₹2,700.
3. Follow **Clause 2** and **Clause 4** in the table. The evidence panel displays the source page, original text and quote selection method. The copayment base changed when the room rent deduction changed.
4. Choose **Export report** to download the original JSON or open the browser print dialog. Choose **Save as PDF** to save a report with all returned clauses. A4 portrait at standard scale works for the demo.
5. Select **New audit** to try other documents. Use three one-page text PDFs up to 2 MiB each, with matching policy numbers and the synthetic six-clause format.

Use the original hospital bill for all four tests. The two variants came with Day 12.

| Policy | Letter | Expected status | Payout gap |
| --- | --- | --- | ---: |
| synthetic_policy.pdf | settlement_letter.pdf | REVIEW | ₹2,700 |
| synthetic_policy.pdf | settlement_match.pdf | MATCH | ₹0 |
| policy_6000.pdf | settlement_letter.pdf | REVIEW | ₹5,400 |
| policy_6000.pdf | settlement_match.pdf | REVIEW | ₹2,700 |

## Learn the code in order

1. In `src/api.js`, trace the calls to FastAPI. File uploads use a FormData object with the keys `policy`, `bill` and `settlement`. The browser fills in the multipart boundary.
2. In `src/main.jsx`, find the effect that reads the newest summary and its full report. Only a button press creates an audit. Follow the state that switches between report, history and document upload.
3. In `src/Intake.jsx`, follow a file from the input to the upload request. Browser validation is for convenience. FastAPI checks the actual document content.
4. In `src/Report.jsx` and `src/format.js`, trace how values from Python become the table, waterfall and evidence. The chart uses integer paise for display. The backend determines the payout and review status.
5. In `src/History.jsx`, see how a summary is selected by audit ID. One claim can have several audit runs. The list requests one extra row to decide whether to enable the next page.

## Debugging

- **API offline** means the health check failed. Check [FastAPI health](http://127.0.0.1:8000/health) and the Uvicorn terminal. The status indicator only checks FastAPI.
- **Save unconfirmed** means a write was not acknowledged. Export the report before leaving the page. Check [MongoDB health](http://127.0.0.1:8000/health/db) and [history](http://127.0.0.1:8000/audits) before retrying. A retry creates a separate run.
- If the API reports missing routes, confirm you are running Day 13 and see the History section in [Swagger](http://127.0.0.1:8000/docs).
- When the policy evidence is incomplete, the report retains the calculation and shows a warning. Check Ollama and the local retrieval index.
- Use `npm.cmd test` for display tests. Use `npm.cmd run build` followed by `npm.cmd run preview` for the compiled UI at [port 4173](http://127.0.0.1:4173/). A standalone web server serving only the dist folder would also need an API proxy.

The app is for one local user. Keep it on loopback and use synthetic claims. The saved reports and exported files can contain claim numbers and policy quotes.
