-- Grant the Databricks App service principal the UC privileges it needs.
-- SP application id: d4cb4854-2ec0-4b12-8501-e06132c2bd47
GRANT USE CATALOG ON CATALOG omnigent_mdm_catalog TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT USE SCHEMA ON SCHEMA omnigent_mdm_catalog.dpdp_governance TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT USE SCHEMA ON SCHEMA omnigent_mdm_catalog.dpdp_domains TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
-- SELECT + MODIFY: app auto-provisions the logged-in user's rows into each domain table
GRANT SELECT, MODIFY ON TABLE omnigent_mdm_catalog.dpdp_domains.marketing_engagement TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT SELECT, MODIFY ON TABLE omnigent_mdm_catalog.dpdp_domains.product_analytics TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT SELECT, MODIFY ON TABLE omnigent_mdm_catalog.dpdp_domains.payroll_records TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT SELECT, MODIFY ON TABLE omnigent_mdm_catalog.dpdp_governance.consent_state TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT SELECT, MODIFY ON TABLE omnigent_mdm_catalog.dpdp_governance.downstream_usage_log TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT EXECUTE ON FUNCTION omnigent_mdm_catalog.dpdp_governance.mask_email_marketing TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
GRANT EXECUTE ON FUNCTION omnigent_mdm_catalog.dpdp_governance.mask_email_analytics TO `d4cb4854-2ec0-4b12-8501-e06132c2bd47`;
