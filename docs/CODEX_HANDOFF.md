# Codex handoff — next development thread

Use this prompt to start a focused Codex work session:

> You are extending the provided FieldQuote monorepo, a Construction CRM rapid-estimating MVP. Read README.md and docs/ARCHITECTURE.md first. Preserve the FastAPI / SQLAlchemy / PostgreSQL (Aiven) backend and React / TypeScript / Vite frontend. The core workflow is site scope -> itemized cost engine -> saved quote snapshot -> client-ready fillable PDF and rough pro forma invoice -> inventory material takeoff -> vendor RFQ. Only PMs may configure project-specific fields; estimators may quote, and viewers have read-only access. Maintain cross-session per-project context and robust project authorization. Do not treat AI-generated numbers as trusted pricing. First establish reproducible integration tests and a migration baseline; then evolve toward trade-specific takeoffs, supplier pricing, quote revision history, verified e-signatures, vendor RFQ/PO/invoice flows and stock transactions. Every change must include tests and updated documentation. Keep the estimator usable from a phone on a jobsite.

## Suggested development threads

1. **Quote and dimension rules:** unit conversion, board feet, sheet count, textile coverage, deck/fence/roofing templates, regional costs and field-level formulas.
2. **Inventory:** transaction ledger, suppliers, batch costs, purchase ordering, committed/reserved/on-hand and re-order warnings.
3. **Documents and contracts:** branded versioned PDF templates, contract terms, project custom values, acceptance state, e-sign vendor integration and document storage.
4. **Workflow:** supplier RFQ responses, comparison table, owner approvals, rough-to-final invoice reconciliation, project lifecycle.
5. **Platform:** Alembic, per-organization tenancy, invitation/auth, audit trail, permission tests, queue workers and Aiven deployment.
6. **Persistent agent context:** curated jobsite facts, source-backed retrieval, per-project scoped semantic search, and safe natural-language extraction with human review.

## Integration invariants

- Every quote belongs to one project; access checks must precede any project-linked read/write.
- No user-facing PDF may silently change when catalog costs update; store immutable quote revision snapshots.
- Tax, markup, margin, discounts, retention and change orders must have distinct explicit formulas and test coverage.
- Material *estimation* must not silently decrement real stock; use explicit reservations and inventory transactions.
- RFQs should expose requested supplier quantities/specifications, **not** private contractor margin/profit calculations.
- A PDF name field is not an authenticated legal signature. Use a compliant service for contractual acceptance.
