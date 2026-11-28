#!/usr/bin/env bash
# End-to-end smoke test over real HTTP (no TestClient).
#   bash scripts/smoke_http.sh
# Expects to start uvicorn on 127.0.0.1:8123, seed a throwaway database, then
# exercise the four acceptance criteria and stop the server.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
export DATABASE_URL="sqlite:///./smoke.db"
export LEAD_LOOKUP_USE_STUBS=true
export PORT=8123
rm -f "$HERE/smoke.db"

ORG=11111111-1111-4111-8111-111111111111
SITE_A=22222222-2222-4222-8222-222222222222
SITE_B=33333333-3333-4333-8333-333333333333
SALES=aaaaaaaa-0000-4000-8000-000000000001
MANAGER=bbbbbbbb-0000-4000-8000-000000000009
NOVA=c0000000-0000-4000-8000-000000000001
ORBIT=c0000000-0000-4000-8000-000000000002

python -m app.seed >/dev/null
python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --log-level warning &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT
sleep 4

BASE="http://127.0.0.1:$PORT/api/v1/tools/lead_lookup"
SALES_H=(-H "x-iam-user-id: $SALES" -H "x-iam-role: sales" -H "x-iam-org-id: $ORG" \
         -H "x-iam-site-id: $SITE_A" -H "x-iam-managed-sites: $SITE_A")
MGR_H=(-H "x-iam-user-id: $MANAGER" -H "x-iam-role: manager" -H "x-iam-org-id: $ORG" \
       -H "x-iam-site-id: $SITE_A" -H "x-iam-managed-sites: $SITE_A,$SITE_B")

echo "== healthz"
curl -s "http://127.0.0.1:$PORT/healthz"; echo

echo "== AC1 sales owner=team (expect 403)"
curl -s -o /tmp/ac1_sales.json -w "http_status=%{http_code}\n" \
  "${SALES_H[@]}" -H "Content-Type: application/json" \
  -d '{"mode":"list","owner":"team","limit":20}' "$BASE"
cat /tmp/ac1_sales.json; echo

echo "== AC1 manager owner=team (expect 200)"
curl -s -o /tmp/ac1_mgr.json -w "http_status=%{http_code}\n" \
  "${MGR_H[@]}" -H "Content-Type: application/json" \
  -d '{"mode":"list","owner":"team","limit":20}' "$BASE"
head -c 400 /tmp/ac1_mgr.json; echo

echo "== AC2 detail, draft must be absent"
curl -s "${SALES_H[@]}" -H "Content-Type: application/json" \
  -d "{\"mode\":\"detail\",\"lead_id\":\"$NOVA\"}" "$BASE" > /tmp/ac2_nova.json
grep -q "AI 草稿" /tmp/ac2_nova.json && echo "FAIL: draft leaked" || echo "OK: no draft text"
head -c 400 /tmp/ac2_nova.json; echo

echo "== AC2 detail, draft-only lead"
curl -s "${SALES_H[@]}" -H "Content-Type: application/json" \
  -d "{\"mode\":\"detail\",\"lead_id\":\"$ORBIT\"}" "$BASE" > /tmp/ac2_orbit.json
head -c 400 /tmp/ac2_orbit.json; echo

echo "== AC3 limit=50 (expect 422)"
curl -s -o /tmp/ac3.json -w "http_status=%{http_code}\n" \
  "${SALES_H[@]}" -H "Content-Type: application/json" \
  -d '{"mode":"list","limit":50}' "$BASE"
cat /tmp/ac3.json; echo

echo "== AC4 q1: my A-grade leads not followed up this week"
curl -s "${SALES_H[@]}" -H "Content-Type: application/json" \
  -d '{"mode":"list","owner":"me","grade":"A","no_follow_up_days":7}' "$BASE"; echo

kill $SERVER_PID 2>/dev/null || true
wait $SERVER_PID 2>/dev/null || true
echo "== smoke finished"
