# Databricks notebook source
# DPDP POC — grant the Databricks App's service principal everything it needs.
# Run AFTER the app is created (so its SP exists):
#   databricks bundle run dpdp_grant_app_sp --params app_sp_id=<client-id>,catalog=<cat>
# Grants: UC USE/SELECT/MODIFY + EXECUTE on mask UDFs, SQL warehouse CAN_USE,
#         CAN_MANAGE_RUN on the downstream + erasure jobs.
# (Lakebase access is handled by the app's `database` resource, which provisions the
#  SP's Postgres role; the app then creates/owns its own Lakebase tables on startup.)

from databricks.sdk import WorkspaceClient

dbutils.widgets.text("catalog", "omnigent_mdm_catalog")
dbutils.widgets.text("app_sp_id", "")
dbutils.widgets.text("warehouse_id", "")
CAT = dbutils.widgets.get("catalog").strip()
SP = dbutils.widgets.get("app_sp_id").strip()
WH = dbutils.widgets.get("warehouse_id").strip()
assert SP, "app_sp_id is required (the app's service_principal_client_id)"

w = WorkspaceClient()

# ---- Unity Catalog grants ----
grants = [
    f"GRANT USE CATALOG ON CATALOG {CAT} TO `{SP}`",
    f"GRANT USE SCHEMA ON SCHEMA {CAT}.dpdp_governance TO `{SP}`",
    f"GRANT USE SCHEMA ON SCHEMA {CAT}.dpdp_domains TO `{SP}`",
    f"GRANT SELECT, MODIFY ON TABLE {CAT}.dpdp_domains.marketing_engagement TO `{SP}`",
    f"GRANT SELECT, MODIFY ON TABLE {CAT}.dpdp_domains.product_analytics TO `{SP}`",
    f"GRANT SELECT, MODIFY ON TABLE {CAT}.dpdp_domains.payroll_records TO `{SP}`",
    f"GRANT SELECT, MODIFY ON TABLE {CAT}.dpdp_governance.consent_state TO `{SP}`",
    f"GRANT SELECT, MODIFY ON TABLE {CAT}.dpdp_governance.downstream_usage_log TO `{SP}`",
    f"GRANT EXECUTE ON FUNCTION {CAT}.dpdp_governance.mask_email_marketing TO `{SP}`",
    f"GRANT EXECUTE ON FUNCTION {CAT}.dpdp_governance.mask_email_analytics TO `{SP}`",
]
for g in grants:
    spark.sql(g)
    print("OK:", g)

# ---- Warehouse CAN_USE ----
if WH:
    w.api_client.do("PATCH", f"/api/2.0/permissions/warehouses/{WH}",
                    body={"access_control_list": [{"service_principal_name": SP, "permission_level": "CAN_USE"}]})
    print("OK: warehouse CAN_USE", WH)

# ---- Jobs CAN_MANAGE_RUN (looked up by name) ----
for j in w.jobs.list():
    name = j.settings.name or ""
    if "dpdp_downstream_usage" in name or "dpdp_erasure_pipeline" in name:
        w.api_client.do("PATCH", f"/api/2.0/permissions/jobs/{j.job_id}",
                        body={"access_control_list": [{"service_principal_name": SP, "permission_level": "CAN_MANAGE_RUN"}]})
        print("OK: job CAN_MANAGE_RUN", name, j.job_id)

print("App service principal is fully provisioned.")
