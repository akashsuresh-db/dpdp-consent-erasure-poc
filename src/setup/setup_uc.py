# Databricks notebook source
# DPDP POC — Unity Catalog setup (idempotent)
# Creates the governance + domain schemas, the domain tables, the consent_state
# enforcement table, the downstream_usage_log, the email-masking UDFs, and applies
# the column masks. Run as a DAB job: `databricks bundle run dpdp_setup`.

dbutils.widgets.text("catalog", "omnigent_mdm_catalog")
CAT = dbutils.widgets.get("catalog").strip()
print("Using catalog:", CAT)

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CAT}.dpdp_governance COMMENT 'DPDP consent state + masking + audit'")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CAT}.dpdp_domains COMMENT 'DPDP domain data tables with PII'")

# ---- enforcement + audit tables ----
spark.sql(f"""CREATE TABLE IF NOT EXISTS {CAT}.dpdp_governance.consent_state (
  principal_id STRING, purpose_code STRING, status STRING, updated_at TIMESTAMP) USING DELTA""")
spark.sql(f"""CREATE TABLE IF NOT EXISTS {CAT}.dpdp_governance.downstream_usage_log (
  run_ts TIMESTAMP, domain STRING, purpose_code STRING, principal_id STRING,
  email_seen STRING, is_masked BOOLEAN) USING DELTA""")

# ---- domain tables (email is the PII) ----
for tbl, extra in [
    ("marketing_engagement", "campaign STRING, opens INT"),
    ("product_analytics", "event_type STRING, event_count INT"),
    ("payroll_records", "cost_center STRING, base_band STRING"),
]:
    spark.sql(f"""CREATE TABLE IF NOT EXISTS {CAT}.dpdp_domains.{tbl} (
      principal_id STRING, email STRING, full_name STRING, {extra}) USING DELTA""")

# ---- consent-driven email mask UDFs ----
for fn, purpose in [("mask_email_marketing", "marketing_comms"),
                    ("mask_email_analytics", "product_analytics")]:
    spark.sql(f"""
    CREATE OR REPLACE FUNCTION {CAT}.dpdp_governance.{fn}(email STRING)
    RETURNS STRING
    RETURN CASE WHEN EXISTS (
        SELECT 1 FROM {CAT}.dpdp_governance.consent_state cs
        WHERE cs.principal_id = email AND cs.purpose_code = '{purpose}' AND cs.status = 'granted')
      THEN email
      ELSE concat(substr(email, 1, 1), '***@', substr(email, instr(email, '@') + 1)) END
    """)

# ---- apply column masks (payroll intentionally NOT masked — mandatory processing) ----
for tbl, fn in [("marketing_engagement", "mask_email_marketing"),
                ("product_analytics", "mask_email_analytics")]:
    try:
        spark.sql(f"ALTER TABLE {CAT}.dpdp_domains.{tbl} ALTER COLUMN email DROP MASK")
    except Exception:
        pass  # no existing mask
    spark.sql(f"ALTER TABLE {CAT}.dpdp_domains.{tbl} "
              f"ALTER COLUMN email SET MASK {CAT}.dpdp_governance.{fn}")

print("UC setup complete: schemas, tables, mask UDFs and column masks are in place.")
