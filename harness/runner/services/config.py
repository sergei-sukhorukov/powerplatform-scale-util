"""Load and normalise the stub config (config/stub.yaml)."""
import copy
import os

import yaml
from django.conf import settings

DEFAULTS = {
    "volume": {"workspace": 10, "report": 40, "dataset": 30, "dashboard": 20, "dataflow": 15},
    "pbix": {"min_size_bytes": 262144, "max_size_bytes": 4194304},
    "rate_limit": {"enabled": False, "rps": 5, "burst": 100, "routes": []},
    "faults": {"enabled": False, "rules": []},
    "backup": {
        "tenant_id": "lab-tenant-123",
        "service_id": "powerbi.contoso",
        "connector_id": "veeam.unstructured.powerbi",
        "connector_image": "veeam/connector:latest",
        "kms_key_id": "auto",
        "repo_bucket": "s3://veeam-repo-tenant-123",
        "iceberg_catalog_uri": "http://localstack:4566",
        "force_full_restore_point": True,
    },
    "seed": 42,
}

OBJECT_TYPES = ["workspace", "report", "dataset", "dashboard", "dataflow"]


def _deep_merge(base, override):
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path=None):
    """Load the stub config merged over DEFAULTS.

    A sibling ``*.local.yaml`` (e.g. ``stub.local.yaml``) takes precedence when
    present — keep environment-specific values (connector id, bucket, image)
    there; it is git-ignored. Falls back to the committed file, then DEFAULTS.
    """
    path = path or settings.STUB_CONFIG_PATH
    local_path = path[:-5] + ".local.yaml" if path.endswith(".yaml") else path + ".local"
    chosen = local_path if os.path.exists(local_path) else path
    file_cfg = {}
    try:
        with open(chosen) as f:
            file_cfg = yaml.safe_load(f) or {}
    except FileNotFoundError:
        pass
    return _deep_merge(DEFAULTS, file_cfg)


def apply_form_overrides(cfg, form):
    """Override config from the run form (counts, pbix size, toggles)."""
    cfg = copy.deepcopy(cfg)
    for t in OBJECT_TYPES:
        val = form.get(f"count_{t}")
        if val not in (None, ""):
            cfg["volume"][t] = max(0, int(val))
    for key in ("min_size_bytes", "max_size_bytes"):
        val = form.get(f"pbix_{key}")
        if val not in (None, ""):
            cfg["pbix"][key] = max(1, int(val))
    if form.get("rate_limit_rps") not in (None, ""):
        cfg["rate_limit"]["rps"] = float(form.get("rate_limit_rps"))
    if form.get("rate_limit_burst") not in (None, ""):
        cfg["rate_limit"]["burst"] = int(form.get("rate_limit_burst"))
    if form.get("seed") not in (None, ""):
        cfg["seed"] = int(form.get("seed"))
    # Checkbox toggles are only meaningful when the request comes from the UI
    # form (which always sends ui_form=1). A headless POST without it keeps the
    # toggle values from stub.yaml untouched.
    if form.get("ui_form"):
        cfg["rate_limit"]["enabled"] = form.get("rate_limit_enabled") in ("on", "true", "1", True)
        cfg["faults"]["enabled"] = form.get("faults_enabled") in ("on", "true", "1", True)
    return cfg
