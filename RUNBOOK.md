# Runbook — Power BI Scale-Test Harness

Operational guide: how to run, what the report means, and how to configure it.
(Project overview is in [README.md](README.md).)

---

## 1. Access

Web endpoints (published on the host; bind addresses set in the compose files):

| What | URL | Notes |
|------|-----|-------|
| **Scale harness UI** (start here) | http://HOST-IP:8000 | configure → run backup → live status → report |
| Power BI emulator | http://HOST-IP:8091 | `/health`, `/api/v1/stats`, mimic routes |
| Backup service control plane | http://HOST-IP:8080 | submit/poll jobs |

Replace `HOST-IP` with the host (`hostname -I`); locally use `localhost`.

> ⚠️ These are dev servers with no auth (Django `DEBUG=1`, `ALLOWED_HOSTS=*`).
> Fine for a lab network — do not expose to the public internet. To restrict to
> localhost, set the `ports:` bindings to `127.0.0.1:<p>:<p>` and recreate.

---

## 2. Bring everything up

Prereqs: the backup service, the pipeline engine, and the Power BI emulator are
available locally (their paths are configurable via the `RAPID` / `STRIDE` /
`POLY` variables in the Makefile / `harness.sh`). Docker + Docker Compose
required.

```bash
make up            # or:  ./harness.sh up   (no `make`? use the wrapper)
```

`up` is idempotent: it skips the backup stack if the control plane is already
healthy. First run builds images (a few minutes). It bootstraps prerequisites,
starts the backup stack and the emulator on a shared Docker network, then this
Django UI.

---

## 3. Run a backup

**From the UI** (`:8000`): set object counts, PBIX size, and the rate-limit /
fault toggles, hit **Run backup**, watch the pipeline stages live, then read the
report.

**Headless / CLI:**

```bash
make backup                          # or: ./harness.sh backup
make preset NAME=mid && make backup  # scale presets: small | mid | large
make report RUN=<id>                 # print a past run's report JSON
```

---

## 4. The report

Per run you get:

- **Objects by type** — workspace / report / dataset / dashboard / dataflow,
  counted from the backup metadata store scoped to the run's restore point — the
  authoritative record of what was backed up.
- **Volume** — raw vs stored bytes, dedup ratio + hits, stored blob count.
- **Timing** — generate time, per-stage backup duration, total wall-clock.
- **Throughput** — objects/s, raw MB/s, stored MB/s.

Object counts are taken from the metadata store directly (the most reliable
source of what landed).

---

## 5. Configure the stub

Single file: [`config/stub.yaml`](config/stub.yaml) — object counts per type,
PBIX payload size (bytes, log-uniform), per-route rate limit (→ 429 +
Retry-After), and fault injection (latency / 5xx / 429 by URL-substring with a
probability), plus the backup job parameters. Presets in
[`config/presets/`](config/presets). Environment-specific values live in a
git-ignored `config/stub.local.yaml` (precedence over `stub.yaml`). The UI
overrides counts / size / toggles per run.

Fault `path_pattern` is a path **substring** (e.g. `/Export`, `/groups`). Don't
set a 100 % error on `/Export` — every report export would fail and the backup
won't finish; use a probability < 1 or latency-only.

---

## 6. How it fits together

```
Django harness (:8000)
  ├─ renders config/stub.yaml → emulator spec, applies it + generates   → emulator
  ├─ submits a backup job + polls stage status                          → backup service
  └─ builds the report                                                  ← metadata store + object store
```

The Power BI connector reaches the emulator via the connector's configurable
base/token URLs (set to the emulator); no TLS proxy needed. The harness talks to
the services by their in-network DNS names on a shared Docker network.

---

## 7. Stop

```bash
make down        # stop UI + emulator, keep the backup stack   (or ./harness.sh down)
make down-all    # stop everything                             (or ./harness.sh down-all)
```
