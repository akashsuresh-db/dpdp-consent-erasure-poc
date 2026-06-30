"""
DPDP Consent & Erasure POC — Databricks App (FastAPI)

Surfaces the full prototype flow for the Privacy team demo:
  * Consent sourcing page (mandatory + optional DPDP consents)
  * Consent log + state in Lakebase (Postgres)
  * Consent-driven downstream PII masking (UC column masks)
  * Consent revocation
  * Right to erasure -> alert + log + approval workflow + downstream deletion

Data planes:
  * Lakebase (Postgres, instance from LAKEBASE_INSTANCE, db 'dpdp')  -> OLTP logs / state
  * Unity Catalog (<UC_CATALOG>.dpdp_*)                              -> governed domain tables + masking
All workspace-specific values come from environment variables (see app.yaml).
"""
import os
import time
import uuid
import datetime as dt
from contextlib import asynccontextmanager

import psycopg
from psycopg_pool import ConnectionPool
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from databricks.sdk import WorkspaceClient

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
CATALOG = os.environ.get("UC_CATALOG", "main")
INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", "")
PGHOST = os.environ.get("PGHOST", "")
PGDATABASE = os.environ.get("PGDATABASE", "databricks_postgres")
PGSCHEMA = os.environ.get("PGSCHEMA", "dpdp")
PGPORT = os.environ.get("PGPORT", "5432")
PGSSLMODE = os.environ.get("PGSSLMODE", "require")
DOWNSTREAM_JOB = os.environ.get("DOWNSTREAM_JOB_NAME", "dpdp_downstream_usage")
ERASURE_JOB = os.environ.get("ERASURE_JOB_NAME", "dpdp_erasure_pipeline")

IS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))
PROFILE = os.environ.get("DATABRICKS_PROFILE", "DEFAULT")

w = WorkspaceClient() if IS_APP else WorkspaceClient(profile=PROFILE)
PGUSER = os.environ.get("PGUSER") or (w.config.client_id if IS_APP else "you@example.com")

# Privacy/DPO admins who can see the DPO console. Everyone else is a consumer.
ADMIN_EMAILS = {e.strip().lower() for e in
                os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()}
# Local dev: no SSO header, so impersonate this user
LOCAL_USER = os.environ.get("LOCAL_USER", "you@example.com")


def current_user(request: Request) -> str:
    """The logged-in employee — taken from the Databricks Apps SSO header."""
    email = (request.headers.get("x-forwarded-email")
             or request.headers.get("x-forwarded-preferred-username")
             or ("" if IS_APP else LOCAL_USER))
    return email.strip().lower()


def display_name(email: str) -> str:
    local = email.split("@")[0]
    return " ".join(p.capitalize() for p in local.replace(".", " ").replace("_", " ").split())


# ----------------------------------------------------------------------------
# Consent catalog — DPDP Act 2023 grounded (mandatory = necessary processing)
# Only purposes with a `domain` drive live PII masking in this prototype.
# ----------------------------------------------------------------------------
CONSENT_CATALOG = [
    {"code": "payroll", "name": "Payroll & Compensation Processing",
     "desc": "Process salary, PF, and reimbursements. Necessary for employment.",
     "mandatory": True, "domain": "payroll_records"},
    {"code": "statutory", "name": "Statutory & Tax Compliance (TDS/PF)",
     "desc": "Meet legal obligations to tax and provident-fund authorities.",
     "mandatory": True, "domain": None},
    {"code": "identity", "name": "Identity & Access Management",
     "desc": "Provision corporate identity, SSO and building access.",
     "mandatory": True, "domain": None},
    {"code": "marketing_comms", "name": "Marketing & Internal Communications",
     "desc": "Send newsletters, campaign and event invitations to your work email.",
     "mandatory": False, "domain": "marketing_engagement"},
    {"code": "product_analytics", "name": "Product Analytics & Telemetry",
     "desc": "Analyse product usage events linked to your identity to improve tools.",
     "mandatory": False, "domain": "product_analytics"},
    {"code": "talent_ai", "name": "Talent & Career AI Recommendations",
     "desc": "Use your profile in AI models that suggest internal roles and learning.",
     "mandatory": False, "domain": None},
    {"code": "wellness", "name": "Health & Wellness Program (third party)",
     "desc": "Share contact details with a third-party wellness provider.",
     "mandatory": False, "domain": None},
    {"code": "location", "name": "Office Access & Location Analytics",
     "desc": "Analyse badge/location data for workplace planning.",
     "mandatory": False, "domain": None},
]
CODE_TO_PURPOSE = {c["code"]: c for c in CONSENT_CATALOG}

SEED_EMPLOYEES = [
    ("asha.menon@example.com", "Asha Menon", "Engineering"),
    ("rahul.iyer@example.com", "Rahul Iyer", "Sales"),
    ("priya.nair@example.com", "Priya Nair", "Marketing"),
    ("vikram.rao@example.com", "Vikram Rao", "Finance"),
    ("sara.khan@example.com", "Sara Khan", "People"),
]


# ----------------------------------------------------------------------------
# Lakebase connection pool (fresh OAuth token per connection)
# ----------------------------------------------------------------------------
def get_db_token():
    """Generate a Lakebase OAuth token. Uses the raw REST endpoint so it works
    regardless of databricks-sdk version (w.database may be absent on some)."""
    res = w.api_client.do(
        "POST", "/api/2.0/database/credentials",
        body={"instance_names": [INSTANCE], "request_id": str(uuid.uuid4())},
    )
    return res["token"]


class OAuthConnection(psycopg.Connection):
    @classmethod
    def connect(cls, conninfo="", **kwargs):
        kwargs["password"] = get_db_token()
        kwargs["options"] = f"-c search_path={PGSCHEMA},public"
        return super().connect(conninfo, **kwargs)


# Resolve the Lakebase endpoint host from the instance name when it isn't supplied.
# (The DAB's `database` app-resource injects PGHOST automatically; this fallback also
#  works for any bundle-created instance whose host isn't hard-coded anywhere.)
if not PGHOST and INSTANCE:
    try:
        PGHOST = w.api_client.do("GET", f"/api/2.0/database/instances/{INSTANCE}").get("read_write_dns", "")
        print("Resolved Lakebase host from instance:", PGHOST)
    except Exception as e:
        print("WARN could not resolve Lakebase host from instance:", e)


pool = ConnectionPool(
    conninfo=f"dbname={PGDATABASE} user={PGUSER} host={PGHOST} port={PGPORT} sslmode={PGSSLMODE}",
    connection_class=OAuthConnection,
    min_size=1, max_size=5, max_lifetime=2700, open=False,
)


def pg(sql, params=None, fetch=False):
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or ())
            rows = cur.fetchall() if fetch else None
            cols = [d[0] for d in cur.description] if (fetch and cur.description) else []
        conn.commit()
    if fetch:
        return [dict(zip(cols, r)) for r in rows]
    return None


def uc_sql(statement):
    """Run a statement on the SQL warehouse via Statement Execution API."""
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID, statement=statement, wait_timeout="50s",
    )
    state = resp.status.state.value if resp.status and resp.status.state else "UNKNOWN"
    if state != "SUCCEEDED":
        msg = resp.status.error.message if (resp.status and resp.status.error) else state
        raise RuntimeError(f"UC SQL failed ({state}): {msg}")
    data = resp.result.data_array if (resp.result and resp.result.data_array) else []
    return data


def ensure_lakebase_schema():
    ddl = os.path.join(os.path.dirname(__file__), "lakebase_ddl.sql")
    if os.path.exists(ddl):
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(f"CREATE SCHEMA IF NOT EXISTS {PGSCHEMA}")
                cur.execute(open(ddl).read())
            conn.commit()
    # seed employees
    existing = pg("SELECT count(*) AS n FROM employees", fetch=True)[0]["n"]
    if existing == 0:
        for pid, name, dept in SEED_EMPLOYEES:
            pg("INSERT INTO employees(principal_id, full_name, department) VALUES (%s,%s,%s) "
               "ON CONFLICT (principal_id) DO NOTHING", (pid, name, dept))


def find_job_id(name_substr):
    for j in w.jobs.list(expand_tasks=False):
        if name_substr in (j.settings.name or ""):
            return j.job_id
    return None


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open(wait=True, timeout=30.0)
    try:
        ensure_lakebase_schema()
    except Exception as e:
        print("WARN ensure_lakebase_schema:", e)
    yield
    pool.close()


app = FastAPI(title="DPDP Consent & Erasure POC", lifespan=lifespan)


# ----------------------------------------------------------------------------
# Models
# ----------------------------------------------------------------------------
class ConsentSubmit(BaseModel):
    grants: dict  # {purpose_code: bool}
    lang: str = "en"


# ----------------------------------------------------------------------------
# Identity / provisioning
# ----------------------------------------------------------------------------
def is_admin(email: str) -> bool:
    return email.lower() in ADMIN_EMAILS


def require_admin(request: Request) -> str:
    email = current_user(request)
    if not is_admin(email):
        raise HTTPException(403, "DPO/admin access required")
    return email


def ensure_principal(email: str):
    """Make sure the logged-in employee exists in Lakebase + every domain table,
    so their consent choices have data to act on. Idempotent."""
    if not email:
        return
    name = display_name(email)
    pg("INSERT INTO employees(principal_id, full_name, department) VALUES (%s,%s,%s) "
       "ON CONFLICT (principal_id) DO NOTHING", (email, name, "Databricks"))
    e = email.replace("'", "''")
    n = name.replace("'", "''")
    present = uc_sql(
        f"SELECT count(*) FROM {CATALOG}.dpdp_domains.marketing_engagement WHERE principal_id='{e}'")
    if present and str(present[0][0]) != "0":
        return
    uc_sql(f"INSERT INTO {CATALOG}.dpdp_domains.marketing_engagement VALUES ('{e}','{e}','{n}','Welcome Series',1)")
    uc_sql(f"INSERT INTO {CATALOG}.dpdp_domains.product_analytics VALUES ('{e}','{e}','{n}','dashboard_view',1)")
    uc_sql(f"INSERT INTO {CATALOG}.dpdp_domains.payroll_records VALUES ('{e}','{e}','{n}','CC-GEN','L4')")


# ----------------------------------------------------------------------------
# API — consumer
# ----------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"ok": True, "is_app": IS_APP, "pguser": PGUSER, "instance": INSTANCE}


@app.get("/api/me")
def me(request: Request):
    email = current_user(request)
    return {"email": email, "display_name": display_name(email) if email else "Guest",
            "is_admin": is_admin(email)}


@app.get("/api/consent-catalog")
def consent_catalog():
    return CONSENT_CATALOG


@app.get("/api/consent")
def get_consent(request: Request):
    email = current_user(request)
    if not email:
        raise HTTPException(401, "no authenticated user")
    ensure_principal(email)
    rows = pg("SELECT purpose_code, status FROM consent_state WHERE principal_id=%s",
              (email,), fetch=True)
    state = {r["purpose_code"]: r["status"] for r in rows}
    return {"principal_id": email, "display_name": display_name(email), "state": state}


@app.post("/api/consent")
def submit_consent(body: ConsentSubmit, request: Request):
    pid = current_user(request)          # identity from SSO — users only set their OWN consent
    if not pid:
        raise HTTPException(401, "no authenticated user")
    ensure_principal(pid)
    final = {}
    for c in CONSENT_CATALOG:
        final[c["code"]] = True if c["mandatory"] else bool(body.grants.get(c["code"], False))

    for code, granted in final.items():
        status = "granted" if granted else "revoked"
        p = CODE_TO_PURPOSE[code]
        pg("INSERT INTO consent_log(principal_id, purpose_code, purpose_name, mandatory, consent_status, lang) "
           "VALUES (%s,%s,%s,%s,%s,%s)",
           (pid, code, p["name"], p["mandatory"], status, body.lang))
        pg("INSERT INTO consent_state(principal_id, purpose_code, status, updated_at) "
           "VALUES (%s,%s,%s, now()) "
           "ON CONFLICT (principal_id, purpose_code) DO UPDATE SET status=EXCLUDED.status, updated_at=now()",
           (pid, code, status))

    # Enforcement happens behind the scenes — consumer never sees this.
    mirror_consent_to_uc(pid, final)
    trigger_job(DOWNSTREAM_JOB, {"principal_id": pid})
    return {"status": "ok", "applied": final}


@app.post("/api/erasure")
def request_erasure(request: Request):
    pid = current_user(request)
    if not pid:
        raise HTTPException(401, "no authenticated user")
    rows = pg("INSERT INTO erasure_request(principal_id, status) VALUES (%s,'PENDING') RETURNING id",
              (pid,), fetch=True)
    rid = rows[0]["id"]
    pg("INSERT INTO erasure_log(request_id, principal_id, action, detail) VALUES (%s,%s,%s,%s)",
       (rid, pid, "ERASURE_INVOKED", "Data principal invoked Right to Erasure (DPDP s.12)"))
    pg("INSERT INTO alerts(alert_type, principal_id, message, severity) VALUES (%s,%s,%s,%s)",
       ("RIGHT_TO_ERASURE", pid,
        f"{pid} invoked Right to Erasure. Pending DPO approval (request #{rid}).", "HIGH"))
    return {"status": "PENDING", "request_id": rid}


def mirror_consent_to_uc(pid, final):
    pid_esc = pid.replace("'", "''")
    uc_sql(f"DELETE FROM {CATALOG}.dpdp_governance.consent_state WHERE principal_id = '{pid_esc}'")
    values = []
    for code, granted in final.items():
        if CODE_TO_PURPOSE[code]["domain"]:  # only masking-relevant purposes
            status = "granted" if granted else "revoked"
            values.append(f"('{pid_esc}','{code}','{status}', current_timestamp())")
    if values:
        uc_sql(f"INSERT INTO {CATALOG}.dpdp_governance.consent_state VALUES " + ",".join(values))


def trigger_job(name_substr, params):
    job_id = find_job_id(name_substr)
    if not job_id:
        return {"triggered": False, "reason": f"job '{name_substr}' not found"}
    run = w.jobs.run_now(job_id=job_id, job_parameters=params)
    return {"triggered": True, "job_id": job_id, "run_id": run.run_id}


def wait_for_run(run_id, timeout=180):
    start = time.time()
    while time.time() - start < timeout:
        r = w.jobs.get_run(run_id=run_id)
        life = r.state.life_cycle_state.value if r.state and r.state.life_cycle_state else ""
        if life in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
            result = r.state.result_state.value if r.state and r.state.result_state else ""
            return {"life_cycle": life, "result": result}
        time.sleep(3)
    return {"life_cycle": "TIMEOUT", "result": ""}


# ----------------------------------------------------------------------------
# API — DPO / admin only
# ----------------------------------------------------------------------------
@app.get("/api/admin/downstream")
def admin_downstream(request: Request):
    require_admin(request)
    rows = uc_sql(
        f"SELECT principal_id, domain, purpose_code, email_seen, is_masked "
        f"FROM {CATALOG}.dpdp_governance.downstream_usage_log ORDER BY principal_id, domain")
    return [{"principal_id": r[0], "domain": r[1], "purpose_code": r[2], "email_seen": r[3],
             "is_masked": str(r[4]).lower() == "true"} for r in rows]


@app.get("/api/erasure/requests")
def erasure_requests(request: Request):
    require_admin(request)
    return pg("SELECT id, principal_id, status, requested_at, approver, decided_at "
              "FROM erasure_request ORDER BY requested_at DESC", fetch=True)


@app.post("/api/erasure/{request_id}/approve")
def approve_erasure(request_id: int, request: Request):
    approver = require_admin(request)
    rows = pg("SELECT id, principal_id, status FROM erasure_request WHERE id=%s", (request_id,), fetch=True)
    if not rows:
        raise HTTPException(404, "request not found")
    req = rows[0]
    if req["status"] not in ("PENDING",):
        raise HTTPException(400, f"request is {req['status']}")
    pid = req["principal_id"]
    pg("UPDATE erasure_request SET status='APPROVED', approver=%s, decided_at=now() WHERE id=%s",
       (approver, request_id))
    pg("INSERT INTO erasure_log(request_id, principal_id, action, detail) VALUES (%s,%s,%s,%s)",
       (request_id, pid, "ERASURE_APPROVED", f"Approved by {approver}"))
    run = trigger_job(ERASURE_JOB, {"principal_id": pid, "request_id": str(request_id)})
    outcome = wait_for_run(run["run_id"]) if run.get("triggered") else {"result": "NOT_TRIGGERED"}
    # clear consent rows for the principal in Lakebase too
    pg("DELETE FROM consent_state WHERE principal_id=%s", (pid,))
    pg("UPDATE erasure_request SET status='COMPLETED' WHERE id=%s", (request_id,))
    pg("INSERT INTO erasure_log(request_id, principal_id, action, detail) VALUES (%s,%s,%s,%s)",
       (request_id, pid, "ERASURE_COMPLETED", f"Downstream pipeline result: {outcome.get('result')}"))
    pg("UPDATE alerts SET acknowledged=true WHERE principal_id=%s AND alert_type='RIGHT_TO_ERASURE'", (pid,))
    return {"status": "COMPLETED", "request_id": request_id, "principal_id": pid,
            "pipeline": outcome, "run": run}


@app.get("/api/alerts")
def alerts(request: Request):
    require_admin(request)
    return pg("SELECT alert_type, principal_id, message, severity, acknowledged, ts "
              "FROM alerts ORDER BY ts DESC LIMIT 50", fetch=True)


# ----------------------------------------------------------------------------
# Static frontend
# ----------------------------------------------------------------------------
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(
        os.path.join(STATIC_DIR, "index.html"),
        headers={"Cache-Control": "no-store, max-age=0"},
    )
