"""ClickHouse client + Power BI backup report collection.

Object counts and volume come straight from the per-connector ClickHouse tables
(powerbi_<type>) scoped to a restore_point_id — the authoritative source of what
was actually backed up (the control plane's restore-point endpoint queries a
generic table that does not exist in this dev schema).
"""
import requests
from django.conf import settings

OBJECT_TYPES = ["workspace", "report", "dataset", "dashboard", "dataflow"]


def query(sql):
    """Run SQL and return a list of dict rows (FORMAT JSON)."""
    r = requests.post(
        settings.CLICKHOUSE_URL.rstrip("/") + "/",
        params={"database": settings.CLICKHOUSE_DB},
        data=(sql + "\nFORMAT JSON").encode(),
        headers={"X-ClickHouse-User": settings.CLICKHOUSE_USER,
                 "X-ClickHouse-Key": settings.CLICKHOUSE_PASSWORD},
        timeout=30,
    )
    if r.status_code >= 300:
        raise RuntimeError(f"clickhouse query failed: {r.status_code} {r.text[:300]}")
    return r.json().get("data", [])


def _scalar(sql, default=0):
    rows = query(sql)
    if rows:
        return list(rows[0].values())[0]
    return default


def collect_report(restore_point_id):
    """Build the per-type + total backup report for one restore point."""
    rp = restore_point_id.replace("'", "")
    per_type = []
    totals = {"objects": 0, "raw_bytes": 0, "stored_bytes": 0, "dedup_hits": 0}
    for t in OBJECT_TYPES:
        table = f"powerbi_{t}"
        try:
            rows = query(
                f"SELECT count() AS n, sum(raw_size_bytes) AS raw, "
                f"sum(stored_size_bytes) AS stored, countIf(dedup_hit=1) AS dedup "
                f"FROM {table} WHERE restore_point_id='{rp}'"
            )
        except RuntimeError:
            rows = []
        row = rows[0] if rows else {}
        n = int(row.get("n", 0) or 0)
        raw = int(row.get("raw", 0) or 0)
        stored = int(row.get("stored", 0) or 0)
        dedup = int(row.get("dedup", 0) or 0)
        per_type.append({"type": t, "objects": n, "raw_bytes": raw,
                         "stored_bytes": stored, "dedup_hits": dedup})
        totals["objects"] += n
        totals["raw_bytes"] += raw
        totals["stored_bytes"] += stored
        totals["dedup_hits"] += dedup

    # Restore-point metering row (finalize stage).
    rp_row = {}
    try:
        rows = query(
            "SELECT object_count, stored_bytes, raw_bytes, dedup_ratio, "
            "toString(started_at) AS started_at, toString(completed_at) AS completed_at, "
            "status FROM powerbi_restore_points WHERE restore_point_id='" + rp + "'"
        )
        if rows:
            rp_row = rows[0]
    except RuntimeError:
        pass

    if totals["stored_bytes"]:
        totals["dedup_ratio"] = round(totals["raw_bytes"] / totals["stored_bytes"], 2)
    else:
        totals["dedup_ratio"] = None

    return {"per_type": per_type, "totals": totals, "restore_point": rp_row}
