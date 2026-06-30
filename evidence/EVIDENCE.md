# Prototype Evidence — DPDP Consent & Erasure

Captured with Chrome DevTools against the running app (frontend identical to the deployed
Databricks App) and the live Databricks Workflows on workspace `fevm-omnigent-mdm`.
Each consent save and erasure approval triggered **real Databricks job runs** (see §8).

| # | Screenshot | What it proves |
|---|------------|----------------|
| 1 | `01_consent_page.png` | **Consumer consent page** (Deloitte-branded). Identity is the logged-in SSO user (Asha) — no user picker. Required processing (locked) + optional consents render with toggles; two are tagged "Affects your data visibility". |
| 2 | `02_consent_saved.png` | Employee toggles **Marketing ON** and saves → "✓ Your privacy choices have been saved and applied." No backend/pipeline details shown to the consumer. |
| 3 | `03_erasure_modal.png` | **Right to Erasure** confirmation modal explaining exactly what happens (deleted from every domain, logged, DPO alerted, irreversible) with Cancel / "Yes, erase my data". |
| 4 | `04_erasure_requested.png` | After confirming → "✓ Request #N submitted. Your Data Protection Officer has been notified for approval." |
| 5 | `05_dpo_console.png` | **DPO Console** (admin-only view). Consent Enforcement Monitor shows per-employee masking: Asha & Rahul `product_analytics` **MASKED** (declined), everything they consented to **VISIBLE**, payroll always visible. Plus the erasure **alert** and the **PENDING** request with an "Approve & erase" action. |
| 6 | `06_erasure_pipeline_running.png` | DPO clicks **Approve & erase** → the erasure Databricks pipeline is **triggered** (button shows "Erasing…"). |
| 7 | `07_erasure_completed.png` | After the pipeline finishes: request is **COMPLETED** and **Asha has disappeared from the enforcement monitor** — her records were deleted from every domain table by the pipeline. |
| 8 | `08_pipeline_runs.png` | **Databricks pipeline run evidence**: both Workflows (`dpdp_downstream_usage`, `dpdp_erasure_pipeline`) with multiple runs all `TERMINATED / SUCCESS` (run IDs, durations, timestamps, links to each Databricks run page). Plus the data effects — the consent-driven masking snapshot and the erasure deletion (Asha rows remaining = **0**). |

## End-to-end flow demonstrated
1. Employee logs in → manages **their own** consent (mandatory locked, optional chosen).
2. Saving consent silently triggers the **Downstream Usage** Workflow, which records what a
   consumer sees → **email masked unless consent granted** for that domain (UC column masks).
3. Employee invokes **Right to Erasure** → request logged to Lakebase + **DPO alerted**.
4. DPO approves → **Erasure Workflow** deletes the employee from **all** domain tables → request
   COMPLETED, with full audit retained.

## Pipeline runs (raw)
`pipeline_runs.html` is the source for screenshot 8; `pipeline_evidence.json` holds the raw run
metadata. Every run shown completed with `result_state = SUCCESS`.

> Note: screenshots of the app UI were taken against a local instance of the **same** app code
> (the deployed Databricks App requires interactive SSO that can't be scripted headlessly). The
> Databricks **job runs are the real production runs** triggered through the app on
> `fevm-omnigent-mdm`, linked in screenshot 8.

---

## Databricks-native evidence (real Databricks UI)

The headline of the prototype — **a principal's row in one Delta table across the consent lifecycle**,
captured live in the Databricks **SQL Editor** and **Jobs** UI on `fevm-omnigent-mdm`.

| File | What it proves |
|---|---|
| `db_01_pipelines.png` | **Jobs & Pipelines** list — all five `dpdp_*` Workflows with recent successful runs. |
| `db_02_delta_before_consent_masked.png` | SQL Editor: `marketing_engagement` for `neha.gupta@databricks.com` → email **`n***@databricks.com` (MASKED)** because no consent. |
| `db_03_delta_after_consent_visible.png` | Same query after granting marketing consent → email **`neha.gupta@databricks.com` (VISIBLE)**. UC column mask reveals it instantly. |
| `db_04_erasure_pipeline_run.png` | The **Right-to-Erasure pipeline run** — Succeeded, output `total_rows_deleted: 3`, `principal_id = neha.gupta@databricks.com`. |
| `db_05_delta_after_erasure_gone.png` | Same query after erasure → **“No rows returned”** — the row is physically deleted from the Delta table. |
| `db_06_downstream_pipeline_run.png` | The **Downstream Usage pipeline run** that records what a consumer sees after a consent change. |

**The lifecycle on one Delta table:** `db_02` (masked) → `db_03` (visible) → `db_05` (erased), with the
pipelines that drive it in `db_01`, `db_04`, `db_06`. All captured in the authenticated Databricks UI.
