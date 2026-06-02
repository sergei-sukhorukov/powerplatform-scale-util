# Power BI Scale-Test Harness

A self-contained harness for **scale-testing a SaaS object-backup service**
against a **Power BI API emulator**. Configure the synthetic data shape in one
file, bring the pieces up with one command, run a backup from a web UI (or the
CLI), and get a per-run report: object counts by type, wall-clock duration per
stage, volume, dedup ratio, and throughput.

```
┌────────────────┐  apply spec + generate   ┌──────────────────────┐
│  Django harness │ ───────────────────────▶ │ Power BI REST API     │
│  UI  :8000      │  submit backup + poll    │ emulator (polymorph)  │
│                 │ ────────────┐            └──────────────────────┘
│  report ◀───────┼── metadata  │  ┌────────────────────────────────┐
└────────────────┘   store + S3 └─▶│ a SaaS backup service           │
                                    │ (control plane + workers)       │
                                    └────────────────────────────────┘
```

> **Operators:** see [RUNBOOK.md](RUNBOOK.md) for run instructions, the report
> reference, and configuration.

## What it does

1. Renders [`config/stub.yaml`](config/stub.yaml) into a Power BI emulator spec
   (object counts, PBIX payload size, optional rate-limit / fault rules) and
   applies it to the emulator, then generates the synthetic data.
2. Submits a backup job to the target backup service's control plane and polls
   the pipeline stages live.
3. Builds a report from the backup metadata store and object store.

The Power BI surface it emulates is Microsoft's public Power BI REST API
(`api.powerbi.com/v1.0/myorg/...`); the backup service it drives is configurable.

## Quick start

```bash
make up            # or:  ./harness.sh up   (make-free wrapper)
open http://localhost:8000
```

Set the stub volume / PBIX size / toggles, hit **Run backup**, watch the
pipeline live → report.

Headless:

```bash
make backup                         # or: ./harness.sh backup
make preset NAME=mid && make backup # scale presets: small | mid | large
```

## Configuration

Everything is driven by [`config/stub.yaml`](config/stub.yaml) — object counts
per type, PBIX payload size, rate-limit (429) and fault-injection rules, and the
backup job parameters. Environment-specific values (connector id, repo bucket,
image, …) go in a git-ignored `config/stub.local.yaml` that takes precedence.
The UI overrides counts / size / toggles per run. Nothing is hardcoded.

## The report

- **Objects by type** — counted from the backup metadata store for the run's
  restore point (the authoritative record of what was backed up).
- **Volume** — raw vs stored bytes, dedup ratio + hits, stored blob count.
- **Timing** — generate time, per-stage backup duration, total wall-clock.
- **Throughput** — objects/s, raw MB/s, stored MB/s.

## Layout

```
config/        stub.yaml + scale presets (small/mid/large)
harness/       Django project (app: runner)
  runner/services/   config, spec builder, emulator/control-plane/store clients, orchestrator
docker-compose.yml   runs the UI; harness.sh / Makefile orchestrate everything
```

## Notes

- Single-operator dev/test tool: the Django dev server runs backups in
  background threads (no Celery/queue). Endpoints are configurable via env
  (`CONTROLPLANE_URL`, `POLYMORPH_URL`, `CLICKHOUSE_URL`, `LOCALSTACK_URL`).
- Run history is kept in a small SQLite DB on a Docker volume.
