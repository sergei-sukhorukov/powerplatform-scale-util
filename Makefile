# Power BI Scale-Test Harness — one-command orchestration.
#
# Brings up the backup stack (rapid-workloads), the Power BI emulator
# (polymorph), and this Django harness UI, then lets you run backups and read
# reports. Assumes rapid-workloads, stride-orchestrator and polymorph-emulator
# are checked out as siblings of this repo (override the paths below if not).

RAPID   ?= ../rapid-workloads
STRIDE  ?= ../stride-orchestrator
POLY    ?= ../polymorph-emulator
SPEC    ?= /specs/power-bi.yaml
UI_URL  ?= http://localhost:8000

.DEFAULT_GOAL := help

.PHONY: help up down down-all bootstrap backup-stack emulator ui backup report ps logs

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n",$$1,$$2}'

up: bootstrap backup-stack emulator ui ## Bring up EVERYTHING (backup stack + emulator + UI)
	@echo ""
	@echo "✓ All up. Open the harness UI at $(UI_URL)"

bootstrap: ## One-time prep: IMAGE_TAG + Power BI creds pointing at the emulator
	@test -f $(STRIDE)/IMAGE_TAG || (echo "local" > $(STRIDE)/IMAGE_TAG && echo "▶ created $(STRIDE)/IMAGE_TAG")
	@mkdir -p /tmp/orchestrator
	@if [ ! -f $(RAPID)/creds/powerbi_config.json ]; then \
	  printf '{\n  "tenantId": "00000000-0000-0000-0000-000000000001",\n  "clientId": "00000000-0000-0000-0000-000000000002",\n  "clientSecret": "emulator-secret",\n  "baseUrl": "http://polymorph:8090/v1.0/myorg",\n  "tokenUrl": "http://polymorph:8090/oauth2/v2.0/token"\n}\n' > $(RAPID)/creds/powerbi_config.json; \
	  echo "▶ created $(RAPID)/creds/powerbi_config.json (points at the emulator)"; \
	fi

backup-stack: ## Build + start the rapid-workloads backup stack (if not already healthy)
	@if curl -sf -m3 http://localhost:8080/healthz >/dev/null 2>&1; then \
	  echo "▶ backup stack already up"; \
	else \
	  echo "▶ building + starting backup stack (first run takes a few minutes)"; \
	  cd $(RAPID) && bash ./debug_scripts/start-local-docker.sh; \
	fi

emulator: ## Build + start the Power BI polymorph emulator on the saas-protect network
	@echo "▶ starting Power BI emulator (spec $(SPEC))"
	cd $(POLY) && SPEC_FILE=$(SPEC) docker compose -f docker-compose.powerbi.yml up -d --build
	@echo "▶ seeding emulator data"
	@sleep 3 && curl -sf -m5 -X POST http://localhost:8091/api/v1/generate >/dev/null 2>&1 || true

ui: ## Build + start the Django harness UI
	docker compose up -d --build

backup: ## Run a backup headlessly with the current stub.yaml and print the report
	@bash ./scripts/run-backup.sh

report: ## Print the report for a run: make report RUN=<id>
	@curl -s $(UI_URL)/runs/$(RUN)/status.json | python3 -m json.tool

preset: ## Load a scale preset into config/stub.yaml: make preset NAME=small|mid|large
	@test -f config/presets/$(NAME).yaml || (echo "no preset '$(NAME)' (small|mid|large)"; exit 1)
	@cp config/presets/$(NAME).yaml config/stub.yaml && echo "▶ config/stub.yaml ← preset '$(NAME)'"

ps: ## Show harness + emulator + backup-stack containers
	@docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}' | grep -E 'NAMES|powerbi-harness|pbi-polymorph|saas-protect' || true

logs: ## Tail the harness UI logs
	docker compose logs -f harness-ui

down: ## Stop the harness UI + emulator (leave the backup stack running)
	-docker compose down
	-cd $(POLY) && docker compose -f docker-compose.powerbi.yml down

down-all: down ## Stop EVERYTHING including the backup stack
	-cd $(RAPID) && bash ./debug_scripts/start-local-docker.sh --stop
