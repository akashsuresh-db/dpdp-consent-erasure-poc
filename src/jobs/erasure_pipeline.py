# Databricks notebook source
# DPDP POC — Right-to-Erasure Downstream Pipeline (§12 DPDP Act 2023)
# Triggered by the app AFTER a DPO approves an erasure request.
# Deletes the principal's records from EVERY domain table, clears consent state,
# and clears the downstream-usage snapshot. Emits a JSON summary the app records.

import json

dbutils.widgets.text("principal_id", "")
dbutils.widgets.text("request_id", "")
dbutils.widgets.text("catalog", "main")
pid = dbutils.widgets.get("principal_id").strip()
req = dbutils.widgets.get("request_id").strip()
CAT = dbutils.widgets.get("catalog").strip()
assert pid, "principal_id is required"

DOMAIN_TABLES = [
    "dpdp_domains.marketing_engagement",
    "dpdp_domains.product_analytics",
    "dpdp_domains.payroll_records",
]

summary = {"principal_id": pid, "request_id": req, "deleted": {}}

for t in DOMAIN_TABLES:
    row = spark.sql(f"DELETE FROM {CAT}.{t} WHERE principal_id = '{pid}'").first()
    n = row["num_affected_rows"] if row is not None and "num_affected_rows" in row.asDict() else 0
    summary["deleted"][t] = int(n)

# Clear governance traces for this principal
spark.sql(f"DELETE FROM {CAT}.dpdp_governance.consent_state WHERE principal_id = '{pid}'")
spark.sql(f"DELETE FROM {CAT}.dpdp_governance.downstream_usage_log WHERE principal_id = '{pid}'")

summary["total_rows_deleted"] = sum(summary["deleted"].values())
print("ERASURE_SUMMARY " + json.dumps(summary))
dbutils.notebook.exit(json.dumps(summary))
