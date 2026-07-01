# DPDP Consent & Erasure — Databricks Prototype

A self-contained, Databricks-native prototype that demonstrates the **consent lifecycle** required by
India's **Digital Personal Data Protection (DPDP) Act, 2023**: an employee gives or withdraws consent,
that choice **immediately governs how their PII is exposed downstream**, and they can exercise their
**Right to Erasure** — which flows through a **DPO approval workflow** and then deletes their data from
every system. Built for a Privacy-team proof-of-value, Deloitte-branded.

> **Live app:** https://<APP_URL>
> (workspace `<WORKSPACE_NAME>`; SSO required) · **Evidence:** [`evidence/EVIDENCE.md`](evidence/EVIDENCE.md)

---

## Contents
1. [Problem statement](#1-problem-statement)
2. [Solution](#2-solution)
3. [What the prototype can do](#3-what-the-prototype-can-do)
4. [Architecture](#4-architecture)
5. [Process flows (consent & erasure)](#5-process-flows-consent--erasure)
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
  (`a***@example.com`), domain kept; payroll stays visible (mandatory processing).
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
        state for masking   └────────────▶ │  Unity Catalog (<UC_CATALOG>)      │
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
| OLTP / logs | **Lakebase** (Postgres, `<LAKEBASE_INSTANCE>` / db `dpdp`) | consent & erasure logs, current state, alerts, employees |
| Governance / enforcement | **Unity Catalog** | domain tables, `consent_state`, **column-mask UDFs**, audit |
| Orchestration | **Workflows (Jobs)** | downstream-usage + erasure pipelines |
| Packaging | **Asset Bundle (DAB)** | one-command deploy of all of the above |

**Masking mechanism.** Each governed domain has a SQL UDF (e.g. `mask_email_marketing(email)`) attached
as a **UC column mask**. The UDF reveals the email only if `consent_state` holds a `granted` row for that
`(principal, purpose)`, else it masks the username. Because it's a column mask, the rule applies to
**every** reader (SQL editor, AI/BI, notebooks, jobs) automatically — including the table owner.

## 5. Process flows (consent & erasure)

Two roles interact with the system:

- **👤 Data Principal** — the internal employee whose personal data is processed. Sees only the
  **My Consent** page (their own consent choices + a Right-to-Erasure box).
- **🛡️ Data Fiduciary** — the **DPO / admin**. Sees the **DPO Console** (enforcement monitor, alerts,
  approval workflow). Configured via `ADMIN_EMAILS`.

Everything between them — the ledgers, masking and pipelines — is automated on Databricks.

> **Note on screenshots:** images below were captured in a Databricks reference environment; any
> workspace/catalog names or email addresses shown are **synthetic demo data** and will be your own
> values when you reproduce the prototype.

### 5.1 Consent management workflow

```mermaid
flowchart TD
  subgraph P["👤 Data Principal (Employee)"]
    A1[Log in via SSO] --> A2[Open 'My Consent']
    A2 --> A3[Toggle optional consents<br/>mandatory are locked]
    A3 --> A4[Save my choices]
  end
  subgraph DB["⚙️ Databricks — automated, behind the scenes"]
    B1[Append event to consent_log<br/>Lakebase] --> B2[Upsert consent_state<br/>Lakebase + Unity Catalog]
    B2 --> B3[Trigger Downstream Usage pipeline]
    B3 --> B4[UC column masks enforce<br/>at query time for every consumer]
  end
  subgraph F["🛡️ Data Fiduciary (DPO / Admin)"]
    C1[Open DPO Console] --> C2[Enforcement Monitor:<br/>email VISIBLE where consented,<br/>MASKED where not]
  end
  A4 --> B1
  B4 --> C2
```

**Data Principal's view** — choose consents, save (the consumer never sees any backend operation):

![Consent page](evidence/01_consent_page.png)
*The My Consent page: required processing (locked) and optional consents. Two purposes are tagged “Affects your data visibility”.*

![Consent saved](evidence/02_consent_saved.png)
*After toggling Marketing on and saving — “✓ Your privacy choices have been saved and applied.”*

**Data Fiduciary's view** — the same choices, enforced and visible in the DPO Console:

![DPO enforcement monitor](evidence/05_dpo_console.png)
*Consent Enforcement Monitor: each employee's email is **VISIBLE** in domains they consented to and **MASKED** where they declined (payroll is mandatory, always visible).*

| Step | Actor | Action / result |
|---|---|---|
| 1 | Data Principal | Logs in (SSO) → identity drives the page (no user picker) |
| 2 | Data Principal | Toggles optional consents, clicks **Save my choices** |
| 3 | Databricks | Appends to `consent_log`, upserts `consent_state` (Lakebase + UC), triggers the downstream pipeline |
| 4 | Databricks | UC column masks now reveal/mask the email per purpose — for **every** query, no app change |
| 5 | Data Fiduciary | Opens **DPO Console → Enforcement Monitor** and sees the masked/visible result |

### 5.2 Right to Erasure workflow (DPDP §12)

```mermaid
flowchart TD
  subgraph P["👤 Data Principal (Employee)"]
    A1[Click 'Request erasure of my data'] --> A2[Read modal:<br/>what erasure does]
    A2 --> A3[Confirm 'Yes, erase my data']
  end
  subgraph DB1["⚙️ Databricks — automated"]
    B1[Create erasure_request = PENDING] --> B2[Log ERASURE_INVOKED<br/>+ raise HIGH alert for DPO]
  end
  subgraph F["🛡️ Data Fiduciary (DPO / Admin)"]
    C1[See alert + PENDING request] --> C2[Approve & erase]
  end
  subgraph DB2["⚙️ Erasure pipeline — automated"]
    E1[Delete principal from<br/>ALL domain tables] --> E2[Clear consent + usage rows]
    E2 --> E3[Mark COMPLETED<br/>+ write immutable audit]
  end
  A3 --> B1
  B2 --> C1
  C2 --> E1
```

**Data Principal's view** — request erasure with an explicit confirmation:

![Erasure modal](evidence/03_erasure_modal.png)
*The confirmation modal explains exactly what happens before anything is deleted.*

![Erasure requested](evidence/04_erasure_requested.png)
*“✓ Request #N submitted. Your Data Protection Officer has been notified for approval.”*

**Data Fiduciary's view** — review the alert, approve, and the pipeline deletes downstream:

![DPO approval](evidence/06_erasure_pipeline_running.png)
*DPO Console: the HIGH erasure alert and the PENDING request. Clicking **Approve & erase** triggers the pipeline (“Erasing…”).*

![Erasure completed](evidence/07_erasure_completed.png)
*After the pipeline finishes: request is **COMPLETED** and the employee has disappeared from the enforcement monitor — deleted from every domain table.*

| Step | Actor | Action / result |
|---|---|---|
| 1 | Data Principal | Clicks **Request erasure**, reads the modal, confirms |
| 2 | Databricks | Creates `PENDING` `erasure_request`, logs `ERASURE_INVOKED`, raises a **HIGH** alert |
| 3 | Data Fiduciary | Sees the alert + request in the DPO Console, clicks **Approve & erase** |
| 4 | Databricks | Erasure pipeline deletes the principal from all domain tables + clears consent/usage |
| 5 | Databricks | Marks request `COMPLETED`, writes `ERASURE_APPROVED` + `ERASURE_COMPLETED` audit, acknowledges the alert |

### 5.3 The same Delta table — before consent → after consent → after erasure

This is the heart of the prototype: **one principal's row in one Delta table**
(`<UC_CATALOG>.dpdp_domains.marketing_engagement`), queried in the **Databricks SQL Editor** at
three points in the lifecycle. The query never changes — only the consent state does.

**① Before consent — PII is masked**

![Delta before consent — masked](evidence/db_02_delta_before_consent_masked.png)
*`neha.gupta@example.com`'s email is returned as `n***@example.com`. The UC column mask hides the
username because there is no `granted` consent for the marketing purpose.*

**② After granting consent — PII is revealed**

![Delta after consent — visible](evidence/db_03_delta_after_consent_visible.png)
*The exact same query now returns the full email `neha.gupta@example.com` — the mask reveals it the
instant consent is granted, with no change to the data or the query.*

**③ After Right to Erasure — the row is gone**

![Delta after erasure — no rows](evidence/db_05_delta_after_erasure_gone.png)
*Once the erasure pipeline runs, the principal's record is **physically deleted** from the Delta table —
the query returns **“No rows returned.”***

### 5.4 The Databricks pipelines (Workflows)

The consent and erasure actions are carried out by real Databricks Jobs, visible in **Jobs & Pipelines**:

![DPDP pipelines](evidence/db_01_pipelines.png)
*`dpdp_setup`, `dpdp_generate_sample_data`, `dpdp_downstream_usage`, `dpdp_erasure_pipeline`,
`dpdp_grant_app_sp` — the full bundle, with recent successful runs.*

![Erasure pipeline run](evidence/db_04_erasure_pipeline_run.png)
*The Right-to-Erasure pipeline run: **Succeeded**, output `total_rows_deleted: 3` (deleted from
marketing, analytics and payroll) — triggered with `principal_id = neha.gupta@example.com`.*

![Downstream usage pipeline run](evidence/db_06_downstream_pipeline_run.png)
*The Downstream Usage pipeline run that records what a consumer sees after a consent change.*

> See [`evidence/EVIDENCE.md`](evidence/EVIDENCE.md) for the full annotated screenshot set (app UI + the
> Databricks-native captures above) and the raw pipeline-run records.

## 6. Data model

**Lakebase (Postgres, db `dpdp`)** — created automatically by the app on startup (`app/lakebase_ddl.sql`):
`employees`, `consent_log` (append-only), `consent_state`, `erasure_request`, `erasure_log`, `alerts`.

**Unity Catalog (`<catalog>.dpdp_governance` / `.dpdp_domains`)** — created by `dpdp_setup`:
`consent_state`, `downstream_usage_log`; domain tables `marketing_engagement`, `product_analytics`,
`payroll_records` (each: `principal_id`, `email` (PII), `full_name`, + domain columns); mask UDFs
`mask_email_marketing`, `mask_email_analytics`.

## 7. Reproduce it from scratch (DABs)

The whole prototype is a Databricks Asset Bundle. **Nothing in the repo is hard-coded to a specific
workspace** — you supply your environment through the values below.

### Variables & parameters to set per environment

**A. Bundle variables** (`databricks.yml` `variables:` — override per command with `--var name=value`,
or edit the `default:`):

| Variable | Used by | Example |
|---|---|---|
| `catalog` | all jobs (schemas, tables, masks, pipelines) | `--var catalog=main` |
| `lakebase_instance` | the **`database_instances`** resource the bundle **creates**, and the app | `--var lakebase_instance=dpdp-lakebase` |
| `lakebase_capacity` | size of the created Lakebase instance | `--var lakebase_capacity=CU_1` |
| `warehouse_id` | `dpdp_grant_app_sp` (warehouse `CAN_USE` grant) | `--var warehouse_id=abc123def456` |

> The **deploy target host is taken from your CLI profile** (`databricks auth login --host … --profile …`),
> so there's no workspace URL to edit in the repo. **The Lakebase instance, the UC objects, sample data and
> grants are all created by the bundle** — no manual resource creation. The app creates and owns its own
> `dpdp` schema (tables) inside the instance's default `databricks_postgres` database on first start.

**B. App runtime env** (`app/app.yaml` `env:` — edit these placeholders once to your values):

| Env var | Meaning |
|---|---|
| `UC_CATALOG` | same catalog as the `catalog` bundle var |
| `LAKEBASE_INSTANCE` | your Lakebase instance name (same as the bundle var) |
| `WAREHOUSE_ID` | SQL warehouse the app queries UC through |
| `ADMIN_EMAILS` | comma-separated emails that get the **DPO Console** (everyone else = consumer) |

> `PGHOST` / `PGUSER` / `PGPORT` are **auto-injected** by the app's Lakebase `database` resource (and the
> app also resolves the host from `LAKEBASE_INSTANCE` as a fallback) — no endpoint to hard-code. Tables
> live in a `dpdp` schema the app creates inside the default `databricks_postgres` database.

**C. Runtime job parameter** (passed when you run the grant job, not stored in the repo):

| Parameter | Job | How to get it |
|---|---|---|
| `app_sp_id` | `dpdp_grant_app_sp` | `databricks apps get dpdp-consent-poc -o json \| jq -r .service_principal_client_id` (after Step 4) |

`principal_id` / `request_id` on the pipelines are supplied automatically by the app at run time.

### Prerequisites
- A **serverless-enabled** Databricks workspace + **Databricks CLI** authenticated to a profile.
- A **UC catalog** you can create schemas in, and a **SQL warehouse**.
- Entitlement to create a **Lakebase** instance (the bundle creates one). *(everything is created by the bundle — no `psql`, no manual resource creation.)*

### Step 0 — set your values
Either edit the `default:`s in `databricks.yml` and the `env:` placeholders in `app/app.yaml`, **or** pass
`--var` on each command (shown below). Set `app/app.yaml` env (table B) to your values before Step 3 (start app).

### Step 1 — deploy the bundle (creates the Lakebase instance, jobs + app)
```bash
databricks bundle deploy -p <DATABRICKS_PROFILE> \
  --var catalog=<your_catalog> --var lakebase_instance=<your_instance> --var warehouse_id=<your_warehouse_id>
```
> **First run:** creating a brand-new Lakebase instance takes ~1–2 min. If the deploy errors with
> *"Database instance … does not exist / not available"* (the app attaching before the instance finishes
> provisioning), just **re-run the same `bundle deploy`** once the instance is `AVAILABLE` — it's idempotent.

### Step 2 — initialise Lakebase + UC objects + sample data (all via bundle jobs)
```bash
databricks bundle run dpdp_setup                -p <DATABRICKS_PROFILE> --var catalog=<your_catalog>
databricks bundle run dpdp_generate_sample_data -p <DATABRICKS_PROFILE> --var catalog=<your_catalog>
```

### Step 3 — start the app (provisions its service principal)
```bash
databricks bundle run dpdp_consent_poc -p <DATABRICKS_PROFILE> --var lakebase_instance=<your_instance>
APP_SP=$(databricks apps get dpdp-consent-poc -p <DATABRICKS_PROFILE> -o json | jq -r .service_principal_client_id)
echo "App SP client id: $APP_SP"
```

### Step 4 — grant the app's service principal what it needs
```bash
databricks bundle run dpdp_grant_app_sp -p <DATABRICKS_PROFILE> \
  --var catalog=<your_catalog> --var warehouse_id=<your_warehouse_id> \
  --params app_sp_id=$APP_SP
```
Grants UC `USE`/`SELECT`/`MODIFY` + `EXECUTE` on the mask UDFs, warehouse `CAN_USE`, and `CAN_MANAGE_RUN`
on the two pipelines. (Lakebase access is provisioned by the app's `database` resource; the app owns its own
Lakebase tables.)

### Step 5 — use it
```bash
databricks apps get dpdp-consent-poc -p <DATABRICKS_PROFILE> -o json | jq -r .url   # open in browser (SSO)
```
Open **My Consent**, toggle consents, save, watch masking in the **DPO Console**, then exercise **Right to
Erasure** and approve it. To reset the demo, re-run `dpdp_generate_sample_data`.

## 8. Sample data generation

`dpdp_generate_sample_data` (notebook `src/jobs/generate_sample_data.py`) is a small **data-generation
pipeline**: it builds N synthetic employees (Indian first/last-name combinations → `name@example.com`),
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
└── README.md
```

## 10. Configuration reference

All workspace-specific values are placeholders you replace with your own.

| Setting | Where | Value to set |
|---|---|---|
| UC catalog | `databricks.yml` var `catalog`; `app.yaml` `UC_CATALOG` | `<UC_CATALOG>` |
| Lakebase instance | `app.yaml` `LAKEBASE_INSTANCE` | `<LAKEBASE_INSTANCE>` |
| Lakebase endpoint host | `app.yaml` `PGHOST` | (<LAKEBASE_INSTANCE> endpoint) |
| Lakebase database | `app.yaml` `PGDATABASE` | `dpdp` |
| SQL warehouse | `app.yaml` `WAREHOUSE_ID`; grant job param | `<SQL_WAREHOUSE_ID>` |
| Admin/DPO emails | `app.yaml` `ADMIN_EMAILS` | `<ADMIN_EMAIL>` |
| Pipeline job names | `app.yaml` `DOWNSTREAM_JOB_NAME` / `ERASURE_JOB_NAME` | `dpdp_downstream_usage` / `dpdp_erasure_pipeline` |

## 11. Prototype scope & simplifications
- **PII = email only** (username masked, domain kept). The pattern generalises to any column/UDF.
- **Two purposes drive masking** (Marketing, Product Analytics → their domain tables); payroll is
  mandatory and never masked. Other optional consents are logged for completeness.
- Identity is the **SSO user**; `ADMIN_EMAILS` decides who sees the DPO Console.
- The erasure approval is **synchronous** in the app for demo clarity (it waits for the pipeline).
- This is a POV prototype — not production: no DR/HA, no SDF/breach modules, single-region.
