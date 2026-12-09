# AuditFlow AI

**A Hybrid AI and Rule-Based Framework for Explainable Cross-Document Compliance Verification in International Trade.**

> **Disclaimer**: AuditFlow AI is an internal pre-filing document verification and review support platform. It does **not** represent an official customs authority, does **not** certify legal compliance, and a document discrepancy does **not** automatically constitute a legal violation or evidence of fraud.

## Key Capabilities
- **Authentication & Organization Isolation**: Argon2id password hashing, JWT access/refresh sessions, backend-enforced RBAC (`org_admin`, `trade_operator`, `compliance_reviewer`, `auditor`), and strict organization-level data isolation.
- **Document Intelligence & OCR**: PyMuPDF native PDF text & word bounding-box extraction, Tesseract / RapidOCR fallback for scanned PDFs and images, SHA-256 deduplication, magic-byte upload validation, and immutable document versioning.
- **Modular AI Provider Abstraction**: Supports `none` (local deterministic), `gemini` (Google Gemini REST), and `ollama` (local LLM) with strict Pydantic schema validation, prompt-injection delimiters, and source-evidence grounding verification.
- **Normalization & Reconciliation**: ISO country normalization, decimal-safe monetary/quantity math, unit conversions (kg/tonnes), ambiguous date detection, and role-aware party matching.
- **10 Deterministic Verification Rules (R1–R10)**: Document completeness, origin consistency, quantity reconciliation, weight reconciliation, certificate validity, HS code presence/format, product description consistency, party consistency, container/transport IDs, and date chronology.
- **Explainable Evidence & Risk Priority**: Page-level evidence snippets, bounding-box coordinates, absolute/relative differences, and reproducible 0–100 internal review priority scoring.
- **Human-in-the-Loop & Audit Trail**: Split-screen cross-document comparison viewer, finding review decisions, correction request workflow, PDF/CSV/JSON report exports, and append-oriented audit logging.
- **Research Evaluation**: Built-in reproducible benchmark runner (`DEMO-001` & `C1`–`C7`) measuring precision, recall, F1, confusion matrix, latency, and peak memory.

## Architecture
```mermaid
flowchart LR
  UI["Next.js App Router UI"] --> API["FastAPI REST API (/api/v1)"]
  API --> DB[("PostgreSQL / SQLite")]
  API --> Storage[("Private Document Storage")]
  API --> Queue["Redis / In-Process Worker"]
  Queue --> OCR["PyMuPDF + Tesseract / RapidOCR"]
  OCR --> AI["AI Provider (None / Gemini / Ollama)"]
  AI --> Norm["Normalization & Reconciliation"]
  Norm --> Rules["10 Deterministic Rules (R1-R10)"]
  Rules --> Risk["Explainability & Risk Scorer"]
```

## Quick Start (Docker Compose)
```bash
cp .env.example .env
# Edit .env and set a strong SECRET_KEY
docker compose up --build
```
- Frontend: http://localhost:3000
- Backend OpenAPI Docs: http://localhost:8000/api/v1/docs

## Local Development (Without Docker)
### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

## Testing & Quality Checks
### Backend
```bash
cd backend
ruff check app tests
pytest --cov=app --cov-report=term-missing
```
### Frontend
```bash
cd frontend
npx tsc --noEmit
npm run lint
npm run build
npx playwright test
```

## Known Limitations
- External AI extraction is disabled by default (`AI_PROVIDER=none`) and requires explicit organization authorization plus a valid `GEMINI_API_KEY` or running `ollama` instance.
- Without Tesseract CLI installed locally, scanned OCR uses `rapidocr-onnxruntime` as a pure-Python local fallback.
- HS code checks (R6) validate structural 6–10 digit presence and format only, not legal tariff classification.
