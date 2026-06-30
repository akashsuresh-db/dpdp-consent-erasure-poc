#!/bin/bash
# Reliable SQL runner via Databricks Statement Execution API
PROFILE="fe-vm-omnigent-mdm"
WAREHOUSE="f80d49755336635e"
STMT="$1"
databricks api post /api/2.0/sql/statements --profile "$PROFILE" --json "{
  \"warehouse_id\": \"$WAREHOUSE\",
  \"statement\": $(python3 -c "import json,sys; print(json.dumps(sys.argv[1]))" "$STMT"),
  \"wait_timeout\": \"50s\",
  \"on_wait_timeout\": \"CANCEL\"
}" 2>&1 | python3 -c "
import json,sys
try:
    d=json.load(sys.stdin)
except Exception as e:
    print('PARSE_ERROR'); sys.exit(0)
st=d.get('status',{}).get('state')
print('STATE:',st)
if st=='FAILED':
    print(json.dumps(d.get('status',{}).get('error',{}),indent=2))
res=d.get('result',{})
if 'data_array' in res:
    cols=[c['name'] for c in d.get('manifest',{}).get('schema',{}).get('columns',[])]
    print(' | '.join(cols))
    for row in res['data_array'][:50]:
        print(' | '.join('NULL' if v is None else str(v) for v in row))
"
