"""Client for the polymorph emulator management API."""
import time

import requests
from django.conf import settings

from .config import OBJECT_TYPES


class PolymorphError(RuntimeError):
    pass


def _url(path):
    return settings.POLYMORPH_URL.rstrip("/") + path


def health():
    r = requests.get(_url("/health"), timeout=10)
    r.raise_for_status()
    return r.json()


def put_spec(spec_yaml):
    """Validate then hot-swap the spec."""
    v = requests.post(_url("/api/v1/spec/validate"), data=spec_yaml,
                      headers={"Content-Type": "text/plain"}, timeout=30)
    if v.status_code == 200:
        body = v.json()
        if not body.get("valid", True):
            raise PolymorphError(f"spec invalid: {body.get('errors')}")
    r = requests.put(_url("/api/v1/spec"), data=spec_yaml,
                     headers={"Content-Type": "text/plain"}, timeout=30)
    if r.status_code >= 300:
        raise PolymorphError(f"put spec failed: {r.status_code} {r.text[:300]}")


def wipe():
    requests.delete(_url("/api/v1/data"), timeout=60)


def stats():
    r = requests.get(_url("/api/v1/stats"), timeout=15)
    r.raise_for_status()
    return r.json()


def generate_and_wait(expected_total, timeout=900, poll=2.0):
    """Trigger generation and wait until total_objects reaches expected_total."""
    requests.post(_url("/api/v1/generate"), timeout=30)
    deadline = time.time() + timeout
    last = -1
    stable = 0
    while time.time() < deadline:
        s = stats()
        total = s.get("total_objects", 0)
        if expected_total and total >= expected_total:
            return s
        # Fallback: stop if the count stops growing for a while.
        if total == last:
            stable += 1
            if stable >= 5 and total > 0:
                return s
        else:
            stable = 0
            last = total
        time.sleep(poll)
    raise PolymorphError(f"generation timed out (have {last}, want {expected_total})")


def configure_faults(cfg):
    """Translate the stub fault config into polymorph fault rules and apply.

    Returns the number of rules applied (0 when disabled — also clears rules).
    """
    faults = cfg.get("faults", {})
    if not faults.get("enabled"):
        requests.delete(_url("/api/v1/faults"), timeout=15)
        return 0
    rules = []
    for r in faults.get("rules", []):
        # path_pattern is a substring of the request path (e.g. "/Export",
        # "/groups"); wrap as a *contains* glob for the emulator's matcher.
        pat = r.get("path_pattern", "")
        endpoint = pat if pat in ("", "*") else f"*{pat.strip('*')}*"
        rule = {"endpoint_pattern": endpoint}
        if r.get("latency_ms"):
            rule["latency_ms"] = int(r["latency_ms"])
            rule["latency_probability"] = float(r.get("latency_probability", 1.0))
        if r.get("error_status"):
            rule["error_code"] = int(r["error_status"])
            rule["error_rate"] = float(r.get("error_probability", 1.0))
            if int(r["error_status"]) == 429 and r.get("retry_after_seconds"):
                rule["retry_after_seconds"] = int(r["retry_after_seconds"])
        rules.append(rule)
    resp = requests.post(_url("/api/v1/faults/configure"), json={"rules": rules}, timeout=15)
    if resp.status_code >= 300:
        raise PolymorphError(f"configure faults failed: {resp.status_code} {resp.text[:200]}")
    return len(rules)


def expected_total(cfg):
    return sum(int(cfg["volume"].get(t, 0)) for t in OBJECT_TYPES)
