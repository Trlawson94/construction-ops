# MVP architecture and evolution guide

## Primary flow
1. PM creates project and custom field schema; inputs persisted in PostgreSQL.
2. Estimator chooses material stock, enters quantities (including basic length × width / per-unit-area calculation), waste, crew hours/rate, equipment and subcontract estimates.
3. Browser requests `/pricing/preview` for deterministic instant feedback; no AI in the calculation loop.
4. Save quote stores a pricing snapshot, line items, dynamic field values and scope notes.
5. PDF endpoint renders quote with AcroForm client-name, signature-name, and date fields. Draft invoice uses same snapshot.
6. Material takeoff joins quoted material inputs to inventory to show quantity, projected cost, and shortages. This does **not** decrement stock.
7. RFQ draft persists vendor request with line items; project context notes persist cross-session.

## Organization access and field submissions

Each Organization Admin is the root of one organization. Reporting lines link PMs to their Organization Admin and Field Hands to their creating PM. The Org Chart shows the full organization to the admin, the PM branch and its parent to each PM, and the signed-in Field Hand’s reporting path to that Field Hand.

Project scope follows the creator’s organization. PM access also requires project membership. Organization Admins can assign multiple PMs to a project in their organization, and the first review decision by an assigned PM records the reviewer and review time. A Field Hand can submit on projects where their direct PM has PM membership. Submitted summaries and photos stay in the submission record with their review status. Photo access follows submission access.

The new tables are additive. Organization inventory is scoped by organization, and legacy inventory remains available to legacy accounts. Photos are validated, resized to at most 2,400 pixels on the longest side, and stored as JPEGs in the database. Set an appropriate request body limit at the deployment proxy for photo uploads, which accept up to five files of 8 MB each.

## Recommended next iterations
- Organization invitations and membership lifecycle, migration tooling (Alembic), audit log and document versioning.
- Dedicated dimension calculators (board feet, linear feet, sheet counts, concrete volume, roofing squares, fabric/textile roll yield) and unit-conversion engine with waste factors per material.
- Cost catalog with supplier quotes, price effective dates, region, labor burden, crew productivity, and markup policies.
- Vendor-specific RFQ documents and outbound email queue, PO and vendor invoice lifecycle, inventory transactions/reservations, cost reconciliation.
- Client-facing public quote link, approved e-sign provider, enforceable jurisdiction-specific contract forms and payments.
- Async PDF jobs, object-storage archive, expiration, revisions and contract acceptance verification.
- Scoped retrieval/embeddings for persistent project context. Current MVP memory is **structured notes in the SQL database**, not an LLM memory system.
- Security: HTTPS, mandatory secrets management, account registration/invitations, password reset, rate limiting, org isolation, role testing, CSRF considerations, centralized logging, data retention and backups.

## Important constraints
- Tax calculation is an illustrative *materials-only* tax, not tax advice. Configure by job jurisdiction.
- `profit_pct` represents **markup on direct cost**, not sales gross margin; company policy may differ.
- The invoice is **pro forma** and not an accounts-receivable invoice.
- AcroForm signature-name field is **not** an authenticated e-signature or executed contract.
- Quote is a snapshot; re-pricing on edit should create a revision rather than rewrite an approved quote.
- RFQ PDF in this shell reuses quote formatting; build a separate vendor document template before sending.
