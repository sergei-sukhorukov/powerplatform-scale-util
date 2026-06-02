"""Client for the backup service control plane API."""
import requests
from django.conf import settings


class ControlPlaneError(RuntimeError):
    pass


def _url(path):
    return settings.CONTROLPLANE_URL.rstrip("/") + path


def submit_backup(cfg, kms_key_id):
    b = cfg["backup"]
    payload = {
        "tenant_id": b["tenant_id"],
        "service_id": b["service_id"],
        "connector_id": b["connector_id"],
        "connector_image": b.get("connector_image", "veeam/connector:latest"),
        "kms_key_id": kms_key_id,
        "repo_bucket": b["repo_bucket"],
        "iceberg_catalog_uri": b.get("iceberg_catalog_uri", "http://localstack:4566"),
        "force_full_restore_point": bool(b.get("force_full_restore_point", True)),
    }
    r = requests.post(_url("/api/v1/jobs/backup"), json=payload, timeout=30)
    if r.status_code >= 300:
        raise ControlPlaneError(f"submit backup failed: {r.status_code} {r.text[:300]}")
    data = r.json().get("data", {})
    if not data.get("job_id"):
        raise ControlPlaneError(f"submit backup: no job_id in response: {r.text[:300]}")
    return data


def job_status(job_id):
    r = requests.get(_url(f"/api/v1/jobs/{job_id}"), timeout=15)
    if r.status_code >= 300:
        raise ControlPlaneError(f"job status failed: {r.status_code} {r.text[:200]}")
    data = r.json().get("data", {})
    stages = {s.get("stage_id"): s.get("status") for s in data.get("stages", []) if s.get("stage_id")}
    return {"status": data.get("status"), "stages": stages}
