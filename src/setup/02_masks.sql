-- ============================================================
-- DPDP POC — consent-driven email masking
-- Email username is masked (first char + ***), domain kept intact,
-- UNLESS consent_state has a 'granted' row for that principal+purpose.
-- ============================================================

CREATE OR REPLACE FUNCTION omnigent_mdm_catalog.dpdp_governance.mask_email_marketing(email STRING)
RETURNS STRING
COMMENT 'Reveal email only if marketing_comms consent granted, else mask username and keep domain'
RETURN CASE
  WHEN EXISTS (
    SELECT 1 FROM omnigent_mdm_catalog.dpdp_governance.consent_state cs
    WHERE cs.principal_id = email AND cs.purpose_code = 'marketing_comms' AND cs.status = 'granted'
  ) THEN email
  ELSE concat(substr(email, 1, 1), '***@', substr(email, instr(email, '@') + 1))
END;

CREATE OR REPLACE FUNCTION omnigent_mdm_catalog.dpdp_governance.mask_email_analytics(email STRING)
RETURNS STRING
COMMENT 'Reveal email only if product_analytics consent granted, else mask username and keep domain'
RETURN CASE
  WHEN EXISTS (
    SELECT 1 FROM omnigent_mdm_catalog.dpdp_governance.consent_state cs
    WHERE cs.principal_id = email AND cs.purpose_code = 'product_analytics' AND cs.status = 'granted'
  ) THEN email
  ELSE concat(substr(email, 1, 1), '***@', substr(email, instr(email, '@') + 1))
END;

-- Apply column masks to the email column of the two consent-governed domains.
-- Payroll is mandatory processing -> intentionally NOT masked.
ALTER TABLE omnigent_mdm_catalog.dpdp_domains.marketing_engagement
  ALTER COLUMN email SET MASK omnigent_mdm_catalog.dpdp_governance.mask_email_marketing;

ALTER TABLE omnigent_mdm_catalog.dpdp_domains.product_analytics
  ALTER COLUMN email SET MASK omnigent_mdm_catalog.dpdp_governance.mask_email_analytics;
