# Autonomous Insurance Policy Configurator

[![Live API](https://img.shields.io/badge/Live%20Backend-Render-46E3B7?style=for-the-badge&logo=render&logoColor=black)](https://insurance-ai-configurator.onrender.com/docs)
[![GitHub Repo](https://img.shields.io/badge/GitHub-NavyaSree572-181717?style=for-the-badge&logo=github)](https://github.com/NavyaSree572/Insurance-AI-Configurator)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C?style=for-the-badge)](https://langchain-ai.github.io/langgraph/)
[![React](https://img.shields.io/badge/Frontend-React%20%2B%20TypeScript-61DAFB?style=for-the-badge&logo=react&logoColor=black)](https://react.dev/)

An enterprise-grade **Agentic AI system** for regulated insurance policy administration and underwriting workflows. The platform ingests unstructured insurance product specification PDFs, retrieves regulatory and product rules via semantic RAG, and orchestrates specialized extraction, validation, and self-correction agents through a stateful **LangGraph** workflow. It enforces **Human-in-the-Loop (HITL)** underwriter approval gates for high-risk rules and exports versioned `.json` and `.pdf` policy configuration artifacts.

---

## Table of Contents

- [Live Deployment & Links](#live-deployment--links)
- [Business Problem & Engineering Solution](#business-problem--engineering-solution)
- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Demo Scenarios](#demo-scenarios)
- [Local Setup & Installation](#local-setup--installation)
- [Verification, Benchmarking & MCP Server](#verification-benchmarking--mcp-server)
- [Key REST API Endpoints](#key-rest-api-endpoints)
- [Repository Structure](#repository-structure)

---

## Live Deployment & Links

| Resource | Link |
|---|---|
| Interactive Backend API (Swagger UI) | https://insurance-ai-configurator.onrender.com/docs |
| Backend Health Check | https://insurance-ai-configurator.onrender.com/health |
| Live Frontend Workbench | https://insurance-ai-configurator.vercel.app/ |
| Source Repository | https://github.com/NavyaSree572/Insurance-AI-Configurator |

> **Note:** The backend runs on Render's free tier and typically takes about 30–50 seconds to wake up on the first request after 15 minutes of inactivity.

---

## Business Problem & Engineering Solution

Translating multi-page insurance product specifications into core policy administration configurations is traditionally manual, slow, and error-prone. A single hallucinated deductible, miscalculated coverage ratio, or missing exclusion creates financial and regulatory compliance risk.

This system addresses that challenge with four layers of defense:

1. **Page-Indexed Document Provenance (`PyMuPDF`)**
   Preserves exact 1-based page numbers and verbatim quotes for every extracted coverage, eligibility criterion, and exclusion.

2. **Citation-Grounded Semantic RAG (`ChromaDB` + `all-MiniLM-L6-v2`)**
   Verifies extracted claims against vector-indexed source chunks before committing configuration rules.

3. **Deterministic Guardrails & Bounded Self-Correction (`LangGraph`)**
   Separates LLM semantic extraction from deterministic Python underwriting checks (such as `deductible <= 10% of coverage limit`). Violations trigger a bounded self-correction loop (`max_retries = 3`) that repairs the rule and explicitly marks it as a system proposal (`is_system_proposal = True`).

4. **Persistent Human-in-the-Loop Governance (`SqliteSaver` + `interrupt()`)**
   Pauses execution asynchronously whenever liability exposure exceeds `$750,000` or AI-proposed adjustments occur. Senior underwriters can inspect citations, approve or reject, or modify terms before final artifacts are exported.

---

## System Architecture

```text
[Insurance Product Specification PDF]
                 │
                 ▼
[PyMuPDF Page-Indexed Ingestion] ──► [ChromaDB Vector Store (all-MiniLM-L6-v2)]
                 │
                 ▼
[LangGraph Stateful Workflow (SQLite Checkpoints)]
  ├─ 1. RequirementAnalysisAgent    (Google Gemini structured Pydantic extraction)
  ├─ 2. RAGResearchAgent            (Citation & evidence grounding verification)
  ├─ 3. InsuranceConfigurationAgent (Canonical PolicyConfiguration assembly)
  ├─ 4. ValidationAgent             (Deterministic underwriting & financial guardrails)
  ├─ 5. CorrectionAgent             (Bounded cyclic self-repair loop, max 3 retries)
  ├─ 6. HumanReviewAgent            (LangGraph interrupt() gate for high-risk rules)
  └─ 7. Export & Versioning Node    (SQLite audit trail + JSON & PDF artifact export)
                 │
                 ▼
[FastAPI REST Backend] ◄───► [React + TypeScript + Tailwind Enterprise Workbench]
```

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Backend & API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 |
| **Agent Orchestration** | LangGraph (`StateGraph`, conditional cyclic edges, `SqliteSaver`, `interrupt()` / `Command(resume=...)`) |
| **LLM & Embeddings** | Google Gemini (`google-genai` structured outputs with deterministic mock fallback), `sentence-transformers` (`all-MiniLM-L6-v2`) |
| **Vector Database & Persistence** | ChromaDB (persistent local vector store), SQLAlchemy + SQLite (relational product catalog, version diffs, audit logs) |
| **Document Processing & Reporting** | PyMuPDF (`fitz`) for page-preserving PDF ingestion, `fpdf2` for formatted policy configuration PDF exports |
| **Protocol Interoperability** | Model Context Protocol (FastMCP server in `mcp_server.py`) |
| **Frontend Workbench** | React, TypeScript, Vite, Tailwind CSS, Lucide Icons |
| **Testing & Evaluation** | Pytest (`tests/test_configurator.py`), custom RAG & schema evaluation suite (`evaluate_pipeline.py`) |

---

## Demo Scenarios

Two synthetic multi-page insurance specification PDFs are included in `sample_documents/` so reviewers can test both governance workflows immediately.

### Scenario 1: High-Value Underwriter Approval

**File:** `demo_motor_insurance_spec.pdf`
**Product ID:** `AUTO-DEMO-001` (Comprehensive Commercial & Personal Auto Shield)

**What happens:** The system extracts all coverages and rules cleanly with page citations (p.1–p.2) and passes validation. It then automatically pauses at **Human Approvals**, because Third-Party Liability Coverage (`$1,000,000`) exceeds the `$750,000` senior underwriter sign-off threshold.

**What to do:**
1. Review citations in **AI Config Workspace**.
2. Click **Approve & Export Artifacts** in **Human Approvals**.
3. Download the generated `.json` and `.pdf` files in **Explorer & Audit**.

### Scenario 2: Cyclic Self-Correction Loop

**File:** `demo_commercial_property_spec.pdf`
**Product ID:** `PROP-COMM-002` (Commercial Retail Property Shield)

**What happens:** The document contains an intentional underwriting violation. Business Interruption Loss Coverage specifies a `$90,000` deductible on a `$600,000` coverage limit (15%, above the 10% underwriting limit).

**The workflow:**
1. `ValidationAgent` detects `DEDUCTIBLE_RATIO_VIOLATION`.
2. It routes to `CorrectionAgent`, which caps the deductible at `$60,000` (10%), sets `is_system_proposal = True`, and logs an assumption note.
3. The configuration is re-validated cleanly.
4. It is routed to **Human Approvals** for final underwriter review.

---

## Local Setup & Installation

Follow these steps to run the full-stack application locally on Windows, macOS, or Linux.

### Prerequisites

- Python 3.11+
- Node.js 18+ and npm
- Google Gemini API key from [Google AI Studio](https://aistudio.google.com/) *(optional: the system falls back to deterministic mock execution if no key is provided)*

### 1. Clone the Repository

```bash
git clone https://github.com/NavyaSree572/Insurance-AI-Configurator.git
cd Insurance-AI-Configurator
```

### 2. Set Up & Start the FastAPI Backend (Terminal 1)

```bash
# Create a virtual environment
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Install dependencies and configure environment variables:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

```bash
# Windows (PowerShell)
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

Open `.env` and add your Gemini API key:

```env
GEMINI_API_KEY=your_google_gemini_api_key_here
DATABASE_URL=sqlite:///./insurance_configurator.db
```

Start the backend server:

```bash
uvicorn main:app --reload
```

- Backend API: http://127.0.0.1:8000
- Interactive Swagger Docs: http://127.0.0.1:8000/docs

### 3. Set Up & Start the React Frontend (Terminal 2)

Open a second terminal window and keep Uvicorn running in Terminal 1:

```bash
cd frontend
npm install
npm run dev
```

- Frontend Workbench: http://localhost:5173

> **Note:** By default, the frontend connects to `http://127.0.0.1:8000`. To point your local frontend at a deployed backend, set `VITE_API_BASE_URL` in `frontend/.env`.

---

## Verification, Benchmarking & MCP Server

### 1. Run the Automated Pytest Suite

Verifies PDF page extraction, ChromaDB semantic retrieval, cyclic deductible auto-correction, LangGraph `interrupt()` pause/resume checkpointing, and FastAPI endpoints:

```bash
pytest -v
```

### 2. Run the Quantitative RAG & Extraction Benchmark

Evaluates retrieval performance across labeled golden insurance queries and reports Recall@3, Mean Reciprocal Rank (MRR), citation page accuracy, and average query latency:

```bash
python evaluate_pipeline.py
```

### 3. Run or Inspect the Model Context Protocol (FastMCP) Server

Exposes `mcp_search_policy_documents`, `mcp_retrieve_document_evidence`, and `mcp_validate_policy_configuration` over standard MCP stdio transport:

```bash
# Verify registered MCP tools
python -c "import asyncio; from mcp_server import mcp; print([t.name for t in asyncio.run(mcp.list_tools())])"

# Start the MCP stdio server
python mcp_server.py
```

---

## Key REST API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service health check |
| `GET` | `/api/dashboard` | Aggregated KPIs (products, docs, pending approvals, recent runs) |
| `POST` | `/api/workflows/start` | Upload a specification PDF, index it into ChromaDB, and run LangGraph |
| `GET` | `/api/configurations` | List all configured insurance products, versions, and statuses |
| `GET` | `/api/configurations/{thread_id}` | Inspect full `PolicyConfiguration`, citations, validation report, and trace |
| `POST` | `/api/workflows/{thread_id}/approve` | Resume a paused HITL workflow (approved or rejected) and export artifacts |
| `GET` | `/api/exports/{product_id}/{version}/{fmt}` | Download generated `.json` or `.pdf` configuration artifacts |

---

## Repository Structure

```text
Insurance-AI-Configurator/
├── app/
│   ├── agents/
│   │   └── insurance_agents.py      # Requirement, RAG, Config, Validation, Correction & Review agents
│   ├── database/
│   │   └── db.py                    # SQLAlchemy ORM models, version diffs, JSON & PDF exporters
│   ├── rag/
│   │   └── rag_service.py           # ChromaDB indexing & page-level semantic citation retrieval
│   ├── schemas/
│   │   └── policy_schema.py         # Pydantic v2 PolicyConfiguration, Coverage, Rule & Report models
│   ├── services/
│   │   ├── llm_service.py           # Google Gemini structured output client + mock fallback
│   │   └── pdf_service.py           # PyMuPDF page-preserving text extraction
│   ├── tools/
│   │   └── policy_tools.py          # MCP-compatible retrieval, verification & validation tools
│   └── workflows/
│       └── configurator_graph.py    # LangGraph StateGraph, cyclic retry edges & SQLite checkpointer
├── frontend/
│   ├── src/
│   │   ├── App.tsx                  # 7-view Enterprise Workbench (Dashboard, Upload, Config, HITL, Audit, Monitor)
│   │   └── types.ts                 # TypeScript interfaces mirroring backend Pydantic schemas
│   └── package.json                 # React + TypeScript + Vite + Tailwind CSS configuration
├── sample_documents/
│   ├── generate_sample_pdf.py       # Generator for Motor Insurance spec (AUTO-DEMO-001)
│   ├── generate_property_pdf.py     # Generator for Commercial Property spec with violation (PROP-COMM-002)
│   ├── demo_motor_insurance_spec.pdf
│   └── demo_commercial_property_spec.pdf
├── tests/
│   └── test_configurator.py         # End-to-end Pytest integration suite
├── evaluate_pipeline.py             # Quantitative RAG Recall@3, MRR & latency evaluator
├── main.py                          # FastAPI application, CORS middleware & REST endpoints
├── mcp_server.py                    # Standard Model Context Protocol (FastMCP) server
├── render.yaml                      # Render cloud deployment blueprint
├── runtime.txt                      # Python runtime pin for cloud builds
└── requirements.txt                 # Cross-platform Python dependencies
```
