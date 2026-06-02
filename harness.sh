#!/usr/bin/env bash
# Make-free orchestration for the Power BI scale-test harness.
# Mirrors the Makefile so the project runs on hosts without `make`.
#
#   ./harness.sh up                 bring up backup stack + emulator + UI
#   ./harness.sh backup             run a backup with config/stub.yaml, print report
#   ./harness.sh preset small|mid|large   load a scale preset into config/stub.yaml
#   ./harness.sh report <run_id>    print a run's report
#   ./harness.sh ps | logs | down | down-all
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
RAPID="${RAPID:-$HERE/../rapid-workloads}"
STRIDE="${STRIDE:-$HERE/../stride-orchestrator}"
POLY="${POLY:-$HERE/../polymorph-emulator}"
SPEC="${SPEC:-/specs/power-bi.yaml}"
UI_URL="${UI_URL:-http://localhost:8000}"

bootstrap() {
  test -f "$STRIDE/IMAGE_TAG" || { echo "local" > "$STRIDE/IMAGE_TAG"; echo "▶ created $STRIDE/IMAGE_TAG"; }
  mkdir -p /tmp/orchestrator
  if [ ! -f "$RAPID/creds/powerbi_config.json" ]; then
    printf '{\n  "tenantId": "00000000-0000-0000-0000-000000000001",\n  "clientId": "00000000-0000-0000-0000-000000000002",\n  "clientSecret": "emulator-secret",\n  "baseUrl": "http://polymorph:8090/v1.0/myorg",\n  "tokenUrl": "http://polymorph:8090/oauth2/v2.0/token"\n}\n' > "$RAPID/creds/powerbi_config.json"
    echo "▶ created $RAPID/creds/powerbi_config.json (points at the emulator)"
  fi
}

backup_stack() {
  if curl -sf -m3 http://localhost:8080/healthz >/dev/null 2>&1; then
    echo "▶ backup stack already up"
  else
    echo "▶ building + starting backup stack (first run takes a few minutes)"
    ( cd "$RAPID" && bash ./debug_scripts/start-local-docker.sh )
  fi
}

emulator() {
  echo "▶ starting Power BI emulator (spec $SPEC)"
  ( cd "$POLY" && SPEC_FILE="$SPEC" docker compose -f docker-compose.powerbi.yml up -d --build )
  sleep 3
  curl -sf -m5 -X POST http://localhost:8091/api/v1/generate >/dev/null 2>&1 || true
}

ui() { ( cd "$HERE" && docker compose up -d --build ); }

case "${1:-help}" in
  up)        bootstrap; backup_stack; emulator; ui; echo ""; echo "✓ All up. Open $UI_URL" ;;
  bootstrap) bootstrap ;;
  backup-stack) backup_stack ;;
  emulator)  emulator ;;
  ui)        ui ;;
  backup)    bash "$HERE/scripts/run-backup.sh" ;;
  preset)    test -f "$HERE/config/presets/${2:-}.yaml" || { echo "usage: $0 preset small|mid|large"; exit 1; }
             cp "$HERE/config/presets/$2.yaml" "$HERE/config/stub.yaml"; echo "▶ config/stub.yaml ← preset '$2'" ;;
  report)    curl -s "$UI_URL/runs/${2:?run id}/status.json" | python3 -m json.tool ;;
  ps)        docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}' | grep -E 'NAMES|powerbi-harness|pbi-polymorph|saas-protect' || true ;;
  logs)      ( cd "$HERE" && docker compose logs -f harness-ui ) ;;
  down)      ( cd "$HERE" && docker compose down ) || true
             ( cd "$POLY" && docker compose -f docker-compose.powerbi.yml down ) || true ;;
  down-all)  "$0" down; ( cd "$RAPID" && bash ./debug_scripts/start-local-docker.sh --stop ) || true ;;
  *) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
