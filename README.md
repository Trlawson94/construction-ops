# FieldQuote — Fast Construction Pricing & Professional Quotes

**Runnable MVP scaffold** for contractor field estimates: React + TypeScript + Vite, Python FastAPI, SQLAlchemy/PostgreSQL (Aiven compatible), durable context notes, per-project custom quote fields, costing, inventory takeoffs, vendor RFQ drafts, and fillable client PDF quotes + pro forma invoices.

## Quick start (local SQLite — no external services required)

**Backend (Python 3.11+)**
```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```
The demo admin is **pm@example.com / DemoPass123!** when `SEED_DEMO=true` (development only).
API explorer: http://localhost:8000/docs

**Frontend (Node.js 20+)**
```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```
Open http://localhost:5173. Create a project, add catalog inventory, enter job scope and cost lines, save the quote, then download its fillable PDF and pro forma invoice.

## Organization workspaces

From `backend`, with the backend environment active, run `python create_user.py` and choose `org_admin` to create an Organization Admin. Each Organization Admin account starts its own organization.

| Role | Workspace and permissions |
|---|---|
| Organization Admin | Add PM accounts from Org Chart, assign PMs to organization projects from Projects, and view counts for projects, quotes, team members, and submission decisions in Reporting. |
| Project Manager | Use the existing estimating workspace, add Field Hands from Org Chart, and approve or reject updates on projects where they have PM access. |
| Field Hand | See their own reporting path and submit a summary with one to five JPEG, PNG, or WebP photos on their direct PM's projects. They can check the status of their own submissions. |

Account creation attaches the new account to its creator. Share initial credentials directly with the person receiving the account. The app creates accounts immediately and uses the existing sign-in flow.

The backend creates the new tables on startup. Existing accounts, projects, and inventory remain in the legacy workspace. Existing PM accounts can add Field Hands in that workspace. Organization Admins and the PMs they create start with an empty organization project list and catalog.

## Aiven PostgreSQL connection
1. Create an Aiven PostgreSQL service and database. Obtain host, port, user, password, database, and the TLS requirements from Aiven Console.
2. In `backend/.env`, set: `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:PORT/DBNAME?sslmode=require` (URL-encode special password characters).
3. Set a strong unique `JWT_SECRET`; set `SEED_DEMO=false` outside local testing.
4. Start the FastAPI backend. Tables are created automatically in this MVP; migrate to Alembic before production.

For a local PostgreSQL alternative: `docker compose up -d db`, then set `DATABASE_URL=postgresql+psycopg://construction:localdevonly@localhost:5432/construction`.

## Feature coverage
| Request | Included in this MVP | Limitations / next step |
|---|---|---|
| Fast field scope -> price | Real-time cost-plus preview | Basic area-to-quantity support; trade-specific takeoffs next |
| Modular cost model | Material, waste, hours/rate, equipment, subcontract, overhead, contingency, profit, tax | Cost policy versions / supplier price histories next |
| Client quote | AcroForm PDF name/date/typed-signature fields | Not a verified e-signature or contract |
| Accompanying invoice | Pro forma PDF | Not a payable AR invoice |
| Inventory persistence | SQL item catalog, required quantities, shortages and costs | Not actual stock ledger/reservation |
| Vendor RFQs | Persisted RFQ drafts + basic PDF | Supplier-specific RFQ formatting and sending next |
| Persistent memory | Authenticated per-project notes in SQL | Not an LLM conversational memory engine |
| Custom per-project fields | PM-configured types and required checks | No field-based conditional pricing rules yet |
| Roles | Organization chart, scoped workspaces, and per-project gates | Local account provisioning and demo seed |
| Aiven | PostgreSQL connection supported via SQLAlchemy | Provision Aiven and configure secrets yourself |

## Project map
```text
backend/app/main.py       API routes and permissions
backend/app/models.py     Persistent SQL entities
backend/app/pricing.py    Auditable deterministic pricing engine
backend/app/pdf.py        Quote, invoice & RFQ draft PDF renderer
backend/app/auth.py       Auth & project access policy
backend/tests/            Basic pricing tests
frontend/src/main.tsx     Mobile-responsive estimator workspace
frontend/src/api.ts       Typed API transport
frontend/src/style.css    App UI styling
docs/ARCHITECTURE.md       Design decisions & next milestones
```

## Verification
```bash
cd backend && python -m pytest -q
cd frontend && npm run build
```

## Do not ship directly to production
This is an extensible **development shell**, not an accounting, legal-contract, or production identity system. Before real clients: secure and rotate credentials, remove demo accounts, use database migrations, add audit logs and validate organization isolation in deployment, implement enforceable contracts/e-sign, validate taxes by jurisdiction, store approved document versions and test authorization thoroughly. See `docs/ARCHITECTURE.md`.
# construction-ops
