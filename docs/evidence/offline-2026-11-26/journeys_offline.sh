#!/usr/bin/env bash
# Every journey with the browser offline (DEC-159): a fresh QA copy, the live checks (they make each role's account), then the journeys
# with OVULITE_E2E_OFFLINE=1. First a proof that those flags reach no other site. The laptop is kept awake while it runs.
cd "$(dirname "$0")/../.." || exit 1
powershell.exe -NoProfile -Command "Add-Type -Name P -Namespace W -MemberDefinition '[DllImport(\"kernel32.dll\")] public static extern uint SetThreadExecutionState(uint f);'; [W.P]::SetThreadExecutionState([uint32]'0x80000003') | Out-Null; Start-Sleep -Seconds 3600" &
AWAKE=$!
mkdir -p .work/fb
backend/venv/Scripts/python.exe backend/tests/e2e/make_qa_db.py > .work/fb/qa_copy_off.log 2>&1
echo "COPY: $(tail -1 .work/fb/qa_copy_off.log | cut -c1-160)"
sh .work/p4_backend_8010.sh plain off_live &
OVULITE_DIST_PORT=5175 node frontend/e2e/serve-dist.mjs .work/dist-qa > .work/fb/dist_off.log 2>&1 &
for i in $(seq 1 60); do curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8010/health | grep -q 200 && break; sleep 2; done
(cd backend && OVULITE_E2E_URL=http://127.0.0.1:8010 ./venv/Scripts/python.exe -m pytest -p no:langsmith_plugin -q tests/e2e -m e2e --basetemp=../.work/pt_e2e -p no:cacheprovider > ../.work/fb/live_off.log 2>&1)
echo "LIVE: $(tail -1 .work/fb/live_off.log)"
powershell.exe -NoProfile -Command "Get-NetTCPConnection -LocalPort 8010 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Confirm:\$false -ErrorAction SilentlyContinue }"
sleep 3
sh .work/p4_backend_8010.sh idle off_idle &
for i in $(seq 1 60); do curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8010/health | grep -q 200 && break; sleep 2; done
echo "PROOF:"; node .work/offline/prove_offline.mjs
(cd frontend && OVULITE_E2E_OFFLINE=1 OVULITE_E2E_APP=http://localhost:5175 OVULITE_E2E_API_PORT=8010 npm run e2e:journeys > ../.work/fb/journeys_off.log 2>&1)
echo "JOURNEYS: $(grep -E '^Offline' .work/fb/journeys_off.log) $(grep -E '^[0-9]+ of [0-9]+ steps passed' .work/fb/journeys_off.log)"
grep '^FAIL' .work/fb/journeys_off.log | cut -c1-240
powershell.exe -NoProfile -Command "foreach (\$p in 8010,5175) { Get-NetTCPConnection -LocalPort \$p -State Listen -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id \$_.OwningProcess -Confirm:\$false -ErrorAction SilentlyContinue } }"
kill $AWAKE 2>/dev/null
echo "OFFLINE RUN DONE"
