#!/bin/bash
# Execute a .sql file statement-by-statement via Statement Execution API
python3 - "$1" <<'PY'
import json,subprocess,sys,re
raw=open(sys.argv[1]).read()
# strip full-line comments
lines=[l for l in raw.splitlines() if not l.strip().startswith('--')]
sql="\n".join(lines)
stmts=[x.strip() for x in re.split(r';[ \t]*(?:\r?\n|$)', sql) if x.strip()]
wh="f80d49755336635e"; prof="fe-vm-omnigent-mdm"
fail=0
for i,st in enumerate(stmts):
    body=json.dumps({"warehouse_id":wh,"statement":st,"wait_timeout":"50s","on_wait_timeout":"CANCEL"})
    r=subprocess.run(["databricks","api","post","/api/2.0/sql/statements","--profile",prof,"--json",body],capture_output=True,text=True)
    try: d=json.loads(r.stdout)
    except: print(f"[{i}] PARSE_ERR {r.stdout[:200]} {r.stderr[:200]}"); fail+=1; continue
    state=d.get("status",{}).get("state")
    label=" ".join(st.split())[:75]
    if state=="FAILED":
        print(f"[{i}] FAILED: {label}\n     {d.get('status',{}).get('error',{}).get('message','')[:300]}"); fail+=1
    else:
        print(f"[{i}] {state}: {label}")
sys.exit(1 if fail else 0)
PY
