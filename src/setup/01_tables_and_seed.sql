-- ============================================================
-- DPDP Consent & Erasure POC — Unity Catalog data model + seed
-- Catalog: omnigent_mdm_catalog
-- ============================================================

-- Enforcement source of truth: current consent per (principal, purpose).
-- The app mirrors Lakebase consent_state into this table; column masks read it.
CREATE TABLE IF NOT EXISTS omnigent_mdm_catalog.dpdp_governance.consent_state (
  principal_id STRING,
  purpose_code STRING,
  status       STRING,        -- 'granted' | 'revoked'
  updated_at   TIMESTAMP
) USING DELTA;

-- What downstream consumers actually saw (proof of enforcement)
CREATE TABLE IF NOT EXISTS omnigent_mdm_catalog.dpdp_governance.downstream_usage_log (
  run_ts       TIMESTAMP,
  domain       STRING,
  purpose_code STRING,
  principal_id STRING,
  email_seen   STRING,
  is_masked    BOOLEAN
) USING DELTA;

-- ---- Domain tables (each row = one employee; email is the PII) ----
CREATE TABLE IF NOT EXISTS omnigent_mdm_catalog.dpdp_domains.marketing_engagement (
  principal_id STRING,
  email        STRING,
  full_name    STRING,
  campaign     STRING,
  opens        INT
) USING DELTA;

CREATE TABLE IF NOT EXISTS omnigent_mdm_catalog.dpdp_domains.product_analytics (
  principal_id STRING,
  email        STRING,
  full_name    STRING,
  event_type   STRING,
  event_count  INT
) USING DELTA;

CREATE TABLE IF NOT EXISTS omnigent_mdm_catalog.dpdp_domains.payroll_records (
  principal_id STRING,
  email        STRING,
  full_name    STRING,
  cost_center  STRING,
  base_band    STRING
) USING DELTA;

-- ---- Seed (idempotent: clear then insert) ----
DELETE FROM omnigent_mdm_catalog.dpdp_domains.marketing_engagement WHERE 1=1;
DELETE FROM omnigent_mdm_catalog.dpdp_domains.product_analytics WHERE 1=1;
DELETE FROM omnigent_mdm_catalog.dpdp_domains.payroll_records WHERE 1=1;

INSERT INTO omnigent_mdm_catalog.dpdp_domains.marketing_engagement VALUES
  ('asha.menon@databricks.com','asha.menon@databricks.com','Asha Menon','Summer Promo',12),
  ('rahul.iyer@databricks.com','rahul.iyer@databricks.com','Rahul Iyer','Summer Promo',5),
  ('priya.nair@databricks.com','priya.nair@databricks.com','Priya Nair','Webinar Series',20),
  ('vikram.rao@databricks.com','vikram.rao@databricks.com','Vikram Rao','Webinar Series',3),
  ('sara.khan@databricks.com','sara.khan@databricks.com','Sara Khan','Summer Promo',8);

INSERT INTO omnigent_mdm_catalog.dpdp_domains.product_analytics VALUES
  ('asha.menon@databricks.com','asha.menon@databricks.com','Asha Menon','dashboard_view',140),
  ('rahul.iyer@databricks.com','rahul.iyer@databricks.com','Rahul Iyer','query_run',88),
  ('priya.nair@databricks.com','priya.nair@databricks.com','Priya Nair','dashboard_view',201),
  ('vikram.rao@databricks.com','vikram.rao@databricks.com','Vikram Rao','export_csv',12),
  ('sara.khan@databricks.com','sara.khan@databricks.com','Sara Khan','query_run',47);

INSERT INTO omnigent_mdm_catalog.dpdp_domains.payroll_records VALUES
  ('asha.menon@databricks.com','asha.menon@databricks.com','Asha Menon','CC-ENG','L5'),
  ('rahul.iyer@databricks.com','rahul.iyer@databricks.com','Rahul Iyer','CC-SAL','L4'),
  ('priya.nair@databricks.com','priya.nair@databricks.com','Priya Nair','CC-MKT','L4'),
  ('vikram.rao@databricks.com','vikram.rao@databricks.com','Vikram Rao','CC-FIN','L6'),
  ('sara.khan@databricks.com','sara.khan@databricks.com','Sara Khan','CC-HR','L3');
