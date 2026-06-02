#!/usr/bin/env bash
# Trigger a backup run through the harness with the current stub.yaml, wait for
# it to finish, and print the report. Used by `make backup`.
set -euo pipefail
UI_URL="${UI_URL:-http://localhost:8000}"

echo "▶ submitting run with current config/stub.yaml ..."
# POST with no UI overrides → harness uses config/stub.yaml as-is. Capture the
# redirect to /runs/<id>.
loc=$(curl -s -o /dev/null -w '%{redirect_url}' -X POST "$UI_URL/run" -d 'use=stub')
run_id=$(echo "$loc" | grep -oE '[0-9]+$' || true)
if [ -z "$run_id" ]; then echo "FAILED to start run (no redirect: '$loc')"; exit 1; fi
echo "▶ run #$run_id started — $UI_URL/runs/$run_id"

while true; do
  body=$(curl -s "$UI_URL/runs/$run_id/status.json")
  status=$(echo "$body" | python3 -c 'import sys,json;print(json.load(sys.stdin)["status"])')
  phase=$(echo "$body" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("phase_detail",""))')
  printf '\r  [%s] %-52s' "$status" "$phase"
  case "$status" in COMPLETED|FAILED) echo ""; break;; esac
  sleep 3
done

echo "═══════════════════════ REPORT (run #$run_id) ═══════════════════════"
RUNBODY="$(curl -s "$UI_URL/runs/$run_id/status.json")" python3 <<'PY'
import os, json, sys
data = json.loads(os.environ["RUNBODY"])
if data["status"] == "FAILED":
    print("STATUS: FAILED\n" + (data.get("error") or "")[:1200]); sys.exit(1)
rep = data.get("report", {})
tt = rep.get("totals", {}); th = rep.get("throughput", {}); bl = rep.get("blobs", {})
print(f"status         : {data['status']}")
print(f"restore point  : {data.get('restore_point_id')}")
print(f"generate time  : {data.get('generate_seconds')} s")
print(f"backup time    : {data.get('backup_seconds')} s   (total {data.get('total_seconds')} s)")
print(f"objects        : {tt.get('objects')}")
print(f"raw bytes      : {tt.get('raw_bytes')}")
print(f"stored bytes   : {tt.get('stored_bytes')}")
print(f"dedup ratio    : {tt.get('dedup_ratio')}x   (dedup hits {tt.get('dedup_hits')})")
print(f".enc blobs     : {bl.get('blob_count')}  ({bl.get('blob_bytes')} bytes)")
print(f"throughput     : {th.get('objects_per_sec')} obj/s, {th.get('raw_mb_per_sec')} raw MB/s")
print("by type        :")
for r in rep.get("per_type", []):
    print(f"   {r['type']:<10} {r['objects']:>8} obj   raw {r['raw_bytes']:>12}   stored {r['stored_bytes']:>12}   dedup_hits {r['dedup_hits']}")
PY
