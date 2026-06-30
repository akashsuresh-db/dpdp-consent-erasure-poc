-- Grant the Databricks App service principal the UC privileges it needs.
-- SP application id: <APP_SP_CLIENT_ID>
GRANT USE CATALOG ON CATALOG <UC_CATALOG> TO `<APP_SP_CLIENT_ID>`;
GRANT USE SCHEMA ON SCHEMA <UC_CATALOG>.dpdp_governance TO `<APP_SP_CLIENT_ID>`;
GRANT USE SCHEMA ON SCHEMA <UC_CATALOG>.dpdp_domains TO `<APP_SP_CLIENT_ID>`;
-- SELECT + MODIFY: app auto-provisions the logged-in user's rows into each domain table
GRANT SELECT, MODIFY ON TABLE <UC_CATALOG>.dpdp_domains.marketing_engagement TO `<APP_SP_CLIENT_ID>`;
GRANT SELECT, MODIFY ON TABLE <UC_CATALOG>.dpdp_domains.product_analytics TO `<APP_SP_CLIENT_ID>`;
GRANT SELECT, MODIFY ON TABLE <UC_CATALOG>.dpdp_domains.payroll_records TO `<APP_SP_CLIENT_ID>`;
GRANT SELECT, MODIFY ON TABLE <UC_CATALOG>.dpdp_governance.consent_state TO `<APP_SP_CLIENT_ID>`;
GRANT SELECT, MODIFY ON TABLE <UC_CATALOG>.dpdp_governance.downstream_usage_log TO `<APP_SP_CLIENT_ID>`;
GRANT EXECUTE ON FUNCTION <UC_CATALOG>.dpdp_governance.mask_email_marketing TO `<APP_SP_CLIENT_ID>`;
GRANT EXECUTE ON FUNCTION <UC_CATALOG>.dpdp_governance.mask_email_analytics TO `<APP_SP_CLIENT_ID>`;
