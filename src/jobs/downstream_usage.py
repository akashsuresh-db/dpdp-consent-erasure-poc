# Databricks notebook source
# DPDP POC — Downstream Usage Workflow
# Mimics a downstream consumer reading the domain tables. Because UC column masks
# enforce consent at query time, this job records exactly what a consumer SEES
# (masked vs revealed email) into governance.downstream_usage_log.
# Triggered by the app after a consent grant/revoke.

dbutils.widgets.text("principal_id", "")
dbutils.widgets.text("catalog", "main")
pid = dbutils.widgets.get("principal_id").strip()
CAT = dbutils.widgets.get("catalog").strip()
DOMAINS = [
    ("marketing_engagement", "marketing_comms"),
    ("product_analytics", "product_analytics"),
    ("payroll_records", "payroll"),
]

where = f"WHERE principal_id = '{pid}'" if pid else ""

# Refresh the snapshot for the principal(s) in scope
if pid:
    spark.sql(f"DELETE FROM {CAT}.dpdp_governance.downstream_usage_log WHERE principal_id = '{pid}'")
else:
    spark.sql(f"DELETE FROM {CAT}.dpdp_governance.downstream_usage_log WHERE 1=1")

for tbl, purpose in DOMAINS:
    spark.sql(f"""
        INSERT INTO {CAT}.dpdp_governance.downstream_usage_log
        SELECT current_timestamp() AS run_ts,
               '{tbl}'     AS domain,
               '{purpose}' AS purpose_code,
               principal_id,
               email       AS email_seen,
               (email <> principal_id) AS is_masked
        FROM {CAT}.dpdp_domains.{tbl}
        {where}
    """)

snap = spark.sql(f"""
    SELECT domain, principal_id, email_seen, is_masked
    FROM {CAT}.dpdp_governance.downstream_usage_log
    {where}
    ORDER BY principal_id, domain
""")
print(f"Downstream usage snapshot complete for: {pid or 'ALL'}")
snap.show(50, truncate=False)
