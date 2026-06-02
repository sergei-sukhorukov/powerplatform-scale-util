"""Run lifecycle: apply spec → generate → (faults) → backup → poll → report.

Runs in a background daemon thread so the request returns immediately and the
UI polls Run status. Suitable for a single-operator scale-test harness.
"""
import threading
import time
import traceback

from django.db import close_old_connections
from django.utils import timezone

from ..models import Run
from . import aws, clickhouse, controlplane, polymorph
from .spec import build_spec_yaml

STAGE_ORDER = ["enumerate", "classify", "extract-metadata", "store", "finalize"]


def start_run(run_id):
    t = threading.Thread(target=_execute, args=(run_id,), daemon=True)
    t.start()


def _save(run, **fields):
    for k, v in fields.items():
        setattr(run, k, v)
    run.save()


def _execute(run_id):
    close_old_connections()
    run = Run.objects.get(pk=run_id)
    cfg = run.config
    try:
        _save(run, status="APPLYING_SPEC", started_at=timezone.now(),
              phase_detail="rendering + applying emulator spec")
        polymorph.put_spec(build_spec_yaml(cfg))
        polymorph.wipe()

        _save(run, status="GENERATING", phase_detail="generating emulator data")
        t0 = time.time()
        polymorph.generate_and_wait(polymorph.expected_total(cfg))
        _save(run, generate_seconds=round(time.time() - t0, 2))

        nrules = polymorph.configure_faults(cfg)
        if nrules:
            _save(run, phase_detail=f"{nrules} fault rule(s) active")

        _save(run, status="BACKING_UP", phase_detail="submitting backup job")
        kms = aws.resolve_kms_key_id(cfg["backup"].get("kms_key_id", "auto"))
        data = controlplane.submit_backup(cfg, kms)
        _save(run, job_id=data["job_id"], restore_point_id=data.get("restore_point_id", ""),
              phase_detail=f"job {data['job_id']} running")

        backup_start = time.time()
        stage_done_at = {}
        final = _poll_backup(run, data["job_id"], backup_start, stage_done_at)
        _save(run, backup_seconds=round(time.time() - backup_start, 2))
        if final != "COMPLETED":
            raise RuntimeError(f"backup pipeline ended with status {final}")

        _save(run, status="REPORTING", phase_detail="collecting report from ClickHouse")
        report = clickhouse.collect_report(run.restore_point_id)
        report["blobs"] = aws.repo_blob_stats(cfg["backup"]["repo_bucket"], run.restore_point_id)
        report["throughput"] = _throughput(report["totals"], run.backup_seconds)
        report["timing"] = {
            "generate_seconds": run.generate_seconds,
            "backup_seconds": run.backup_seconds,
            "stage_seconds": run.stage_seconds,
        }
        run.finished_at = timezone.now()
        report["total_seconds"] = run.total_seconds
        _save(run, report=report, status="COMPLETED",
              phase_detail="done", finished_at=run.finished_at)
    except Exception as exc:  # noqa: BLE001 — surface any failure to the UI
        close_old_connections()
        try:
            run.refresh_from_db()
        except Exception:
            run = Run.objects.get(pk=run_id)
        run.status = "FAILED"
        run.error = f"{exc}\n\n{traceback.format_exc()}"
        run.finished_at = timezone.now()
        run.save()
    finally:
        close_old_connections()


def _poll_backup(run, job_id, backup_start, stage_done_at, timeout=1800, poll=4.0):
    deadline = time.time() + timeout
    last_status = None
    while time.time() < deadline:
        try:
            st = controlplane.job_status(job_id)
        except Exception:
            time.sleep(poll)
            continue
        stages = st.get("stages") or {}
        # Record completion timestamps for stage-duration estimates.
        for stage, status in stages.items():
            if status in ("COMPLETED", "SUCCESS") and stage not in stage_done_at:
                stage_done_at[stage] = round(time.time() - backup_start, 2)
        if stages != run.stages or st["status"] != last_status:
            run.stages = stages
            run.stage_seconds = _stage_durations(stage_done_at)
            run.phase_detail = f"pipeline {st['status']}"
            run.save()
            last_status = st["status"]
        if st["status"] in ("COMPLETED", "FAILED", "SUCCESS", "ERROR"):
            return "COMPLETED" if st["status"] in ("COMPLETED", "SUCCESS") else "FAILED"
        time.sleep(poll)
    return "FAILED"


def _stage_durations(stage_done_at):
    """Convert cumulative completion times into per-stage durations."""
    out = {}
    prev = 0.0
    for stage in STAGE_ORDER:
        if stage in stage_done_at:
            out[stage] = round(stage_done_at[stage] - prev, 2)
            prev = stage_done_at[stage]
    return out


def _throughput(totals, backup_seconds):
    if not backup_seconds or backup_seconds <= 0:
        return {"objects_per_sec": None, "raw_mb_per_sec": None, "stored_mb_per_sec": None}
    return {
        "objects_per_sec": round(totals["objects"] / backup_seconds, 2),
        "raw_mb_per_sec": round(totals["raw_bytes"] / 1e6 / backup_seconds, 2),
        "stored_mb_per_sec": round(totals["stored_bytes"] / 1e6 / backup_seconds, 2),
    }
