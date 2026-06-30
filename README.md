# DPDP Consent & Erasure — Prototype (Privacy team POV)

A Databricks-native baseline showing the DPDP Act consent lifecycle: **consent capture →
consent-driven downstream PII masking → revocation → right-to-erasure with an approval workflow →
downstream deletion** — no external dependencies.

## Evidence
See [`evidence/EVIDENCE.md`](evidence/EVIDENCE.md) for annotated screenshots of the full flow
(consent → masking → erasure approval → downstream deletion) and the real Databricks pipeline runs.

## Live app
**URL:** https://dpdp-consent-poc-7474654626151019.aws.databricksapps.com
(Workspace `fe-vm-omnigent-mdm`, FEVM. SSO required.)

## Architecture (all backed by Databricks)
- **Lakebase** (Postgres instance `mdm-ops`, db `dpdp`) — OLTP logs/state: `consent_log`,
  `consent_state`, `erasure_request`, `erasure_log`, `alerts`, `employees`.
- **Unity Catalog** (`omnigent_mdm_catalog.dpdp_*`) — governed domain tables + enforcement:
  - `dpdp_domains.{marketing_engagement, product_analytics, payroll_records}` — email is the PII.
  - `dpdp_governance.consent_state` — drives masking; `downstream_usage_log` — what consumers saw.
  - Column-mask UDFs `mask_email_marketing` / `mask_email_analytics`: reveal email only if consent
    is `granted` for that purpose, else mask the username and keep the domain (`a***@databricks.com`).
    Payroll is mandatory processing → never masked.
- **Workflows (Jobs)** — `dpdp_downstream_usage` (mimics a downstream consumer reading the masked
  tables) and `dpdp_erasure_pipeline` (deletes a principal from every domain table on approval).
- **Databricks App** (FastAPI + static JS, Deloitte-branded). **Identity = the logged-in SSO user**
  (no user picker); on first visit the app auto-provisions that user's rows in each domain table.
  **Role-based UI:**
  - **Employees (consumers)** see only their own **consent page** + a **Right to Erasure** box that opens
    a confirmation modal explaining what erasure does. They never see backend operations.
  - **DPO/admins** (in `ADMIN_EMAILS`) additionally get a **DPO Console** view: consent-enforcement
    monitor (masking across employees), alerts, and the erasure approval workflow.

## Demo flow
1. Log in. The **My Consent** page shows your required + optional consents (Marketing / Product Analytics
   drive masking). Toggle and **Save** — choices are logged to Lakebase, mirrored to UC, and enforced
   silently (the consumer sees only a "saved" confirmation).
2. Click **Right to Erasure** → a modal explains the effect → **confirm** → raises a DPO alert + PENDING request.
3. As an admin, switch to **DPO Console**:
   - **Enforcement Monitor** — each employee's email is masked in domains they didn't consent to, visible where they did; payroll always visible.
   - **Approve & erase** a request → erasure pipeline deletes the person from all domain tables; full audit retained.

## Deploy (portable via DABs)
```bash
# 1. Create UC schemas + tables + masks + grants (one-time)
./sqlfile.sh src/setup/01_tables_and_seed.sql
./sqlfile.sh src/setup/02_masks.sql
./sqlfile.sh src/setup/03_grants.sql        # after the app SP exists
# 2. Lakebase tables are auto-created by the app on startup (app/lakebase_ddl.sql)
# 3. Deploy jobs + app
databricks bundle deploy  --profile fe-vm-omnigent-mdm
databricks bundle run dpdp_consent_poc --profile fe-vm-omnigent-mdm
```

## Notes / simplifications (prototype)
- PII = email only; username masked, domain kept.
- Lakebase grants include PUBLIC on the `dpdp` db for simplicity (throwaway prototype DB).
- App SP `d4cb4854-2ec0-4b12-8501-e06132c2bd47` granted: UC SELECT/MODIFY + EXECUTE on masks,
  warehouse CAN_USE, jobs CAN_MANAGE_RUN, Lakebase CAN_CONNECT_AND_CREATE.
