#!/usr/bin/env bash
set -euo pipefail

API_BASE_URL="${API_BASE_URL:-http://localhost:8000}"
CSV_PATH="${1:-transactions.csv}"
USERNAME="${RAIJIN_EXAMPLE_USERNAME:?Set RAIJIN_EXAMPLE_USERNAME}"
PASSWORD="${RAIJIN_EXAMPLE_PASSWORD:?Set RAIJIN_EXAMPLE_PASSWORD}"

auth_response=$(curl -sS -X POST "$API_BASE_URL/auth/register" \
  -H 'Content-Type: application/json' \
  -d "$(python3 -c 'import json,os; print(json.dumps({"username":os.environ["RAIJIN_EXAMPLE_USERNAME"],"password":os.environ["RAIJIN_EXAMPLE_PASSWORD"]}))')")
token=$(printf '%s' "$auth_response" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])' 2>/dev/null || true)

if [[ -z "$token" ]]; then
  auth_response=$(curl -fsS -X POST "$API_BASE_URL/auth/login" \
    -H 'Content-Type: application/json' \
    -d "$(python3 -c 'import json,os; print(json.dumps({"username":os.environ["RAIJIN_EXAMPLE_USERNAME"],"password":os.environ["RAIJIN_EXAMPLE_PASSWORD"]}))')")
  token=$(printf '%s' "$auth_response" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
fi

upload_response=$(curl -fsS -X POST "$API_BASE_URL/jobs/upload" \
  -H "Authorization: Bearer $token" \
  -F "file=@$CSV_PATH;type=text/csv")
job_id=$(printf '%s' "$upload_response" | python3 -c 'import json,sys; print(json.load(sys.stdin)["job_id"])')
printf 'Created job %s\n' "$job_id"

for _ in $(seq 1 120); do
  status_response=$(curl -fsS "$API_BASE_URL/jobs/$job_id/status" \
    -H "Authorization: Bearer $token")
  job_status=$(printf '%s' "$status_response" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])')
  case "$job_status" in
    completed) break ;;
    failed) printf 'Job processing failed.\n' >&2; exit 1 ;;
  esac
  sleep 1
done

if [[ "$job_status" != completed ]]; then
  printf 'Timed out waiting for job %s.\n' "$job_id" >&2
  exit 1
fi

printf 'Completed status response: %s\n' "$status_response"
results_response=$(curl -fsS "$API_BASE_URL/jobs/$job_id/results?page=1&size=20" \
  -H "Authorization: Bearer $token")
printf '%s' "$results_response" | python3 -c 'import json,sys; result=json.load(sys.stdin); anomaly=result["anomalies"][0] if result["anomalies"] else None; print(json.dumps({"job_id":result["job_id"],"status":result["status"],"total_cleaned":result["total_cleaned"],"total_anomalies":result["total_anomalies"],"first_anomaly":None if anomaly is None else {key:anomaly[key] for key in ("txn_id","merchant","anomaly_rule","anomaly_reason")}},indent=2))'
