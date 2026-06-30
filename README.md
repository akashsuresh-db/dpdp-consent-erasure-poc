# DPDP Consent & Erasure — Databricks Prototype

A self-contained, Databricks-native prototype that demonstrates the **consent lifecycle** required by
India's **Digital Personal Data Protection (DPDP) Act, 2023**: an employee gives or withdraws consent,
that choice **immediately governs how their PII is exposed downstream**, and they can exercise their
**Right to Erasure** — which flows through a **DPO approval workflow** and then deletes their data from
every system. Built for a Privacy-team proof-of-value, Deloitte-branded.

> **Live app:** https://dpdp-consent-poc-7474654626151019.aws.databricksapps.com
> (workspace `fevm-omnigent-mdm`; SSO required) · **Evidence:** [`evidence/EVIDENCE.md`](evidence/EVIDENCE.md)

---

## Contents
1. [Problem statement](#1-problem-statement)
2. [Solution](#2-solution)
3. [What the prototype can do](#3-what-the-prototype-can-do)
4. [Architecture](#4-architecture)
5. [What happens when you click](#5-what-happens-when-you-click)
6. [Data model](#6-data-model)
7. [Reproduce it from scratch (DABs)](#7-reproduce-it-from-scratch-dabs)
8. [Sample data generation](#8-sample-data-generation)
9. [Project structure](#9-project-structure)
10. [Configuration reference](#10-configuration-reference)
11. [Prototype scope & simplifications](#11-prototype-scope--simplifications)

---

## 1. Problem statement

Under the **DPDP Act 2023**, an organisation (Data Fiduciary) may process a person's (Data Principal's)
personal data only for purposes they have **consented** to, must let them **withdraw** consent as easily
as they gave it, and must honour the **Right to Erasure** (§12). In practice this is hard because:

- **Consent is captured in one place but enforced nowhere.** A person opts out of marketing, yet their
  email still sits in plain text across the marketing, analytics and other domain tables.
- **Withdrawal doesn't propagate.** Revoking a purpose should instantly change what every downstream
  query, dashboard and model can see — most architectures can't do this without app rewrites.
- **Erasure is manual and unauditable.** "Delete me everywhere" becomes a weeks-long ticket with no
  proof of completion and no approval trail.

## 2. Solution

Treat **Databricks as the single governance + enforcement plane**:

- Consent is captured from the **logged-in employee** and written to an **append-only ledger**.
- The current consent state drives **Unity Catalog column masks** so PII (here, **email**) is revealed
  only for purposes the person consented to — **enforced at query time, for every consumer, with no
  application change** ("set once, enforced everywhere").
- **Right to Erasure** is a one-click request that is **logged, alerts the DPO, and — once approved —
  runs a pipeline that deletes the person from every domain table**, leaving a full audit trail.

Everything is backed by Databricks primitives — no external dependencies — and packaged as a
**Databricks Asset Bundle (DAB)** so it is portable and reproducible.

## 3. What the prototype can do

- ☑ **Consent sourcing page** for the **logged-in** internal employee (identity from SSO — no user picker),
  with DPDP-style **mandatory** (necessary processing) and **optional** consents.
- ☑ **Consent ledger + current state in Lakebase** (Postgres) — every grant/withdraw is logged.
- ☑ **Consent-driven PII masking** in domain tables via **UC column masks** — email username masked
  (`a***@databricks.com`), domain kept; payroll stays visible (mandatory processing).
- ☑ **Consent revocation** re-masks instantly.
- ☑ **Downstream "data usage" pipeline** that mimics a consumer reading the data and records what it
  actually saw (proof of enforcement).
- ☑ **Right to Erasure** with an explanatory **confirmation modal**.
- ☑ **DPO approval workflow** + **alerts**; on approval a pipeline **deletes the person from all domains**.
- ☑ **Role-based UI**: employees see only their consent page; DPO/admins see the **DPO Console**.

## 4. Architecture

```
                         ┌────────────────────────────────────────────────────┐
   Employee (SSO) ─────▶ │  Databricks App  (FastAPI + static JS, Deloitte UI)  │
                         │   • My Consent (consumer)   • DPO Console (admin)    │
                         └───────┬───────────────────────────────┬─────────────┘
                                 │ writes consent / DSR           │ triggers
                                 ▼                                ▼
              ┌───────────────────────────┐        ┌──────────────────────────────┐
              │  Lakebase (Postgres)       │        │  Databricks Workflows (Jobs)  │
              │  OLTP logs & state         │        │  • dpdp_downstream_usage      │
              │  consent_log, consent_state│        │  • dpdp_erasure_pipeline      │
              │  erasure_request/_log,     │        └───────────────┬──────────────┘
              │  alerts, employees         │                        │ read/delete
              └─────────────┬──────────────┘                        ▼
        app mirrors consent │              ┌───────────────────────────────────────────┐
        state for masking   └────────────▶ │  Unity Catalog (omnigent_mdm_catalog)      │
                                           │  dpdp_governance.consent_state  ◀── masks   │
                                           │  dpdp_governance.downstream_usage_log       │
                                           │  dpdp_domains.{marketing_engagement,        │
                                           │      product_analytics, payroll_records}    │
                                           │  + email-mask UDFs (read consent_state)     │
                                           └───────────────────────────────────────────┘
```

**Planes**

| Plane | Databricks primitive | Role |
|---|---|---|
| UI | **Databricks App** (FastAPI + static JS) | consent page + DPO console; identity via `X-Forwarded-Email` |
| OLTP / logs | **Lakebase** (Postgres, `mdm-ops` / db `dpdp`) | consent & erasure logs, current state, alerts, employees |
| Governance / enforcement | **Unity Catalog** | domain tables, `consent_state`, **column-mask UDFs**, audit |
| Orchestration | **Workflows (Jobs)** | downstream-usage + erasure pipelines |
| Packaging | **Asset Bundle (DAB)** | one-command deploy of all of the above |

**Masking mechanism.** Each governed domain has a SQL UDF (e.g. `mask_email_marketing(email)`) attached
as a **UC column mask**. The UDF reveals the email only if `consent_state` holds a `granted` row for that
`(principal, purpose)`, else it masks the username. Because it's a column mask, the rule applies to
**every** reader (SQL editor, AI/BI, notebooks, jobs) automatically — including the table owner.

## 5. What happens when you click

**My Consent (employee)**
- **Toggle an optional consent + “Save my choices”** → the app (a) appends a row to Lakebase `consent_log`,
  (b) upserts Lakebase `consent_state`, (c) mirrors the masking-relevant purposes into UC `consent_state`,
  (d) triggers the **downstream-usage** Workflow. The employee just sees *“✓ saved and applied.”*
- **“Request erasure of my data”** → opens a **modal** explaining the effect (delete from every domain,
  logged, DPO alerted, irreversible). **“Yes, erase my data”** → creates a `PENDING` `erasure_request`,
  writes an `ERASURE_INVOKED` log, and raises a **HIGH alert** for the DPO.

**DPO Console (admin only)**
- **Consent Enforcement Monitor** → reads UC `downstream_usage_log`: per employee/domain, the email a
  consumer saw, flagged **VISIBLE** or **MASKED**.
- **“Approve & erase”** on a request → marks `APPROVED`, triggers the **erasure** Workflow (deletes the
  principal from all three domain tables + clears their consent/usage rows), waits for it, then marks the
  request `COMPLETED`, writes `ERASURE_APPROVED` + `ERASURE_COMPLETED` logs and acknowledges the alert.

## 6. Data model

**Lakebase (Postgres, db `dpdp`)** — created automatically by the app on startup (`app/lakebase_ddl.sql`):
`employees`, `consent_log` (append-only), `consent_state`, `erasure_request`, `erasure_log`, `alerts`.

**Unity Catalog (`<catalog>.dpdp_governance` / `.dpdp_domains`)** — created by `dpdp_setup`:
`consent_state`, `downstream_usage_log`; domain tables `marketing_engagement`, `product_analytics`,
`payroll_records` (each: `principal_id`, `email` (PII), `full_name`, + domain columns); mask UDFs
`mask_email_marketing`, `mask_email_analytics`.

## 7. Reproduce it from scratch (DABs)

The whole prototype is a Databricks Asset Bundle. From a clean workspace:

### Prerequisites
- An **FEVM serverless** Databricks workspace and the **Databricks CLI** (`databricks auth login --host <ws> --profile <p>`).
- An existing **UC catalog** you can create schemas in (default `omnigent_mdm_catalog`; set `--var catalog=<yours>`).
- A **Lakebase** instance (default `mdm-ops`) and a **SQL warehouse**.
- `psql` (only for the one-time Lakebase database creation below).

### Step 0 — point the bundle at your environment
Edit two files:
- `databricks.yml` → `targets.dev.workspace.host` and `variables.catalog.default`.
- `app/app.yaml` env → `UC_CATALOG`, `LAKEBASE_INSTANCE`, `PGHOST` (your Lakebase endpoint), `WAREHOUSE_ID`.

### Step 1 — create the Lakebase database (one-time)
```bash
PROFILE=<your-profile>; INSTANCE=mdm-ops
HOST=$(databricks database get-database-instance $INSTANCE -p $PROFILE -o json | jq -r .read_write_dns)
TOKEN=$(databricks database generate-database-credential -p $PROFILE -o json \
        --json "{\"instance_names\":[\"$INSTANCE\"]}" | jq -r .token)
EMAIL=$(databricks current-user me -p $PROFILE -o json | jq -r .userName)
PGPASSWORD=$TOKEN psql "host=$HOST port=5432 dbname=databricks_postgres user=$EMAIL sslmode=require" \
  -c "CREATE DATABASE dpdp;"
# (the app creates its own tables on first start)
```

### Step 2 — deploy the bundle (jobs + app)
```bash
databricks bundle deploy -p <your-profile>          # add --var catalog=<yours> if not default
```

### Step 3 — build the UC objects + sample data
```bash
databricks bundle run dpdp_setup -p <your-profile>                 # schemas, tables, mask UDFs, masks
databricks bundle run dpdp_generate_sample_data -p <your-profile>  # synthetic employees (see §8)
```

### Step 4 — start the app (provisions its service principal)
```bash
databricks bundle run dpdp_consent_poc -p <your-profile>
APP_SP=$(databricks apps get dpdp-consent-poc -p <your-profile> -o json | jq -r .service_principal_client_id)
echo "App SP: $APP_SP"
```

### Step 5 — grant the app's service principal what it needs
```bash
databricks bundle run dpdp_grant_app_sp -p <your-profile> \
  --params app_sp_id=$APP_SP,warehouse_id=<warehouse-id>,catalog=<yours>
```
This grants UC `USE`/`SELECT`/`MODIFY` + `EXECUTE` on the mask UDFs, warehouse `CAN_USE`, and
`CAN_MANAGE_RUN` on the two pipelines. (Lakebase access is provisioned by the app's `database` resource
in `databricks.yml`; the app then owns its own Lakebase tables.)

### Step 6 — use it
```bash
databricks apps get dpdp-consent-poc -p <your-profile> -o json | jq -r .url   # open in browser (SSO)
```
Open **My Consent**, toggle consents, save, watch masking in the **DPO Console**, then exercise **Right to
Erasure** and approve it. To reset the demo, re-run `dpdp_generate_sample_data`.

> **One-shot:** `databricks bundle deploy && databricks bundle run dpdp_setup && databricks bundle run dpdp_generate_sample_data && databricks bundle run dpdp_consent_poc` then do Steps 4-5 for the SP grant.

## 8. Sample data generation

`dpdp_generate_sample_data` (notebook `src/jobs/generate_sample_data.py`) is a small **data-generation
pipeline**: it builds N synthetic employees (Indian first/last-name combinations → `name@databricks.com`),
clears and repopulates the three domain tables with randomised campaign/event/payroll attributes, and
resets consent state so **everyone starts fully masked** (no optional consent) — the natural demo start.

```bash
# default 8 employees
databricks bundle run dpdp_generate_sample_data -p <profile>
# custom volume
databricks bundle run dpdp_generate_sample_data -p <profile> --params num_employees=20,catalog=<yours>
```
It is idempotent (delete-then-insert), so re-running it is also how you **reset the demo**.

## 9. Project structure
```
dpdp-consent-poc/
├── databricks.yml                 # DAB: 5 jobs + the app + Lakebase resource
├── app/
│   ├── app.py                     # FastAPI: identity, consent, erasure, admin (role-gated)
│   ├── app.yaml                   # app runtime config (env)
│   ├── lakebase_ddl.sql           # Lakebase tables (auto-applied on app startup)
│   ├── requirements.txt
│   └── static/                    # index.html, app.js, styles.css (Deloitte-branded)
├── src/
│   ├── setup/
│   │   ├── setup_uc.py            # schemas, domain tables, consent_state, mask UDFs + masks
│   │   ├── grant_app_sp.py        # grants for the app service principal
│   │   ├── 01_tables_and_seed.sql # (SQL equivalents, for manual/warehouse runs)
│   │   ├── 02_masks.sql
│   │   └── 03_grants.sql
│   └── jobs/
│       ├── generate_sample_data.py  # sample-data generation pipeline
│       ├── downstream_usage.py      # mimics a downstream consumer (records masked/visible)
│       └── erasure_pipeline.py      # deletes a principal from all domain tables
├── evidence/                      # annotated screenshots + EVIDENCE.md + pipeline run report
├── sqlrun.sh / sqlfile.sh         # helpers to run SQL via the Statement Execution API
└── README.md
```

## 10. Configuration reference

| Setting | Where | Default |
|---|---|---|
| UC catalog | `databricks.yml` var `catalog`; `app.yaml` `UC_CATALOG` | `omnigent_mdm_catalog` |
| Lakebase instance | `app.yaml` `LAKEBASE_INSTANCE` | `mdm-ops` |
| Lakebase endpoint host | `app.yaml` `PGHOST` | (mdm-ops endpoint) |
| Lakebase database | `app.yaml` `PGDATABASE` | `dpdp` |
| SQL warehouse | `app.yaml` `WAREHOUSE_ID`; grant job param | `f80d49755336635e` |
| Admin/DPO emails | `app.yaml` `ADMIN_EMAILS` | `akash.s@databricks.com` |
| Pipeline job names | `app.yaml` `DOWNSTREAM_JOB_NAME` / `ERASURE_JOB_NAME` | `dpdp_downstream_usage` / `dpdp_erasure_pipeline` |

## 11. Prototype scope & simplifications
- **PII = email only** (username masked, domain kept). The pattern generalises to any column/UDF.
- **Two purposes drive masking** (Marketing, Product Analytics → their domain tables); payroll is
  mandatory and never masked. Other optional consents are logged for completeness.
- Identity is the **SSO user**; `ADMIN_EMAILS` decides who sees the DPO Console.
- The erasure approval is **synchronous** in the app for demo clarity (it waits for the pipeline).
- This is a POV prototype — not production: no DR/HA, no SDF/breach modules, single-region.
