# Databricks notebook source
# DPDP POC — Lakebase database initialisation (DAB-run, idempotent)
# The Lakebase *instance* is created by the bundle's `database_instances` resource.
# This job creates the logical `dpdp` database inside it and grants access so the
# app's service principal can connect and own its tables.
#   Run as a DAB job:  databricks bundle run dpdp_lakebase_init
# %pip install "psycopg[binary]"

dbutils.widgets.text("lakebase_instance", "")
dbutils.widgets.text("database_name", "dpdp")
INSTANCE = dbutils.widgets.get("lakebase_instance").strip()
DBNAME = dbutils.widgets.get("database_name").strip()
assert INSTANCE, "lakebase_instance is required"

import subprocess, sys, uuid, time
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "psycopg[binary]"], check=True)
import psycopg
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

# Wait until the instance (created by the bundle) is AVAILABLE, then read its host.
host = None
for _ in range(60):
    inst = w.api_client.do("GET", f"/api/2.0/database/instances/{INSTANCE}")
    state = inst.get("state")
    host = inst.get("read_write_dns")
    if state == "AVAILABLE" and host:
        break
    print("waiting for instance", INSTANCE, "state=", state)
    time.sleep(10)
assert host, f"instance {INSTANCE} not available"

cred = w.api_client.do("POST", "/api/2.0/database/credentials",
                       body={"instance_names": [INSTANCE], "request_id": str(uuid.uuid4())})
token = cred["token"]
me = w.current_user.me().user_name

def connect(db):
    return psycopg.connect(host=host, port=5432, dbname=db, user=me, password=token,
                           sslmode="require", autocommit=True)

# 1) create the logical database if missing
with connect("databricks_postgres") as conn, conn.cursor() as cur:
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (DBNAME,))
    if not cur.fetchone():
        cur.execute(f'CREATE DATABASE "{DBNAME}"')
        print("created database", DBNAME)
    else:
        print("database already exists", DBNAME)

# 2) grant connect/create + table privileges so the app SP can connect and own tables
with connect(DBNAME) as conn, conn.cursor() as cur:
    cur.execute(f'GRANT CONNECT, CREATE ON DATABASE "{DBNAME}" TO PUBLIC')
    cur.execute("GRANT USAGE, CREATE ON SCHEMA public TO PUBLIC")
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO PUBLIC")
    cur.execute("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE,SELECT ON SEQUENCES TO PUBLIC")
print(f"Lakebase {INSTANCE}/{DBNAME} initialised and granted.")
