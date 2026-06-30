# Databricks notebook source
# DPDP POC — Sample data generation pipeline
# Generates synthetic employees and populates the three domain tables so the
# consent/masking/erasure flow has data to act on.
# Run as a DAB job: `databricks bundle run dpdp_generate_sample_data`
#   optional param: num_employees (default 8)

import random

dbutils.widgets.text("catalog", "omnigent_mdm_catalog")
dbutils.widgets.text("num_employees", "8")
CAT = dbutils.widgets.get("catalog").strip()
N = int(dbutils.widgets.get("num_employees"))

FIRST = ["asha", "rahul", "priya", "vikram", "sara", "arjun", "neha", "kiran",
         "ananya", "rohit", "meera", "dev", "isha", "karan", "tara", "nikhil"]
LAST = ["menon", "iyer", "nair", "rao", "khan", "reddy", "bose", "gupta",
        "patel", "shah", "kaur", "das", "joshi", "verma", "pillai", "sethi"]
DEPTS = ["Engineering", "Sales", "Marketing", "Finance", "People", "Legal", "Operations"]
CAMPAIGNS = ["Summer Promo", "Webinar Series", "Product Launch", "Year-End"]
EVENTS = ["dashboard_view", "query_run", "export_csv", "model_train"]
BANDS = ["L3", "L4", "L5", "L6"]
DOMAIN = "databricks.com"

random.seed(42)
combos = [(f, l) for f in FIRST for l in LAST]
random.shuffle(combos)
emps = []
for f, l in combos[:N]:
    email = f"{f}.{l}@{DOMAIN}"
    emps.append((email, f"{f.capitalize()} {l.capitalize()}", random.choice(DEPTS)))

def sql_vals(rows):
    return ",".join("(" + ",".join(f"'{str(c).replace(chr(39), chr(39)*2)}'" if isinstance(c, str) else str(c)
                                   for c in r) + ")" for r in rows)

# fresh load
for t in ["marketing_engagement", "product_analytics", "payroll_records"]:
    spark.sql(f"DELETE FROM {CAT}.dpdp_domains.{t} WHERE 1=1")

mkt = [(e, e, n, random.choice(CAMPAIGNS), random.randint(0, 25)) for e, n, d in emps]
ana = [(e, e, n, random.choice(EVENTS), random.randint(5, 300)) for e, n, d in emps]
pay = [(e, e, n, f"CC-{d[:3].upper()}", random.choice(BANDS)) for e, n, d in emps]

spark.sql(f"INSERT INTO {CAT}.dpdp_domains.marketing_engagement VALUES {sql_vals(mkt)}")
spark.sql(f"INSERT INTO {CAT}.dpdp_domains.product_analytics VALUES {sql_vals(ana)}")
spark.sql(f"INSERT INTO {CAT}.dpdp_domains.payroll_records VALUES {sql_vals(pay)}")

# start everyone with no optional consent (so PII is masked until they choose)
spark.sql(f"DELETE FROM {CAT}.dpdp_governance.consent_state WHERE 1=1")
spark.sql(f"DELETE FROM {CAT}.dpdp_governance.downstream_usage_log WHERE 1=1")

print(f"Generated {len(emps)} employees across 3 domain tables (catalog {CAT}).")
for e, n, d in emps:
    print(f"  {e}  ({d})")
