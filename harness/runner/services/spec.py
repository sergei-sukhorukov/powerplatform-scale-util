"""Render a polymorph spec (YAML) for Power BI from a stub config.

Mirrors the Power BI emulator spec but injects the configured
object counts, PBIX payload size, and optional per-route rate limits.
"""
import yaml


def _ref(prefix, count):
    return {"type": "reference", "ref_prefix": prefix, "min": 1, "max": max(1, count), "queryable": True}


def build_spec(cfg):
    vol = cfg["volume"]
    pbix = cfg["pbix"]
    ws_max = max(1, int(vol["workspace"]))
    ds_max = max(1, int(vol["dataset"]))

    object_types = [
        {
            "name": "workspace", "class": "structured", "sdk_type": "space", "table_id": "workspaces",
            "fields": [
                {"name": "name", "type": "string", "pattern": "{adjective}-{noun} Workspace {seq:4}", "queryable": True},
                {"name": "type", "type": "enum", "values": ["Workspace"]},
                {"name": "state", "type": "enum", "values": ["Active"]},
                {"name": "isReadOnly", "type": "bool", "probability": 0.05},
                {"name": "isOnDedicatedCapacity", "type": "bool", "probability": 0.3},
                {"name": "description", "type": "string", "generator": "sentence"},
            ],
            "count": int(vol["workspace"]),
        },
        {
            "name": "report", "class": "structured", "sdk_type": "content_item", "table_id": "reports",
            "fields": [
                dict(name="workspace_ref", **_ref("workspace-", ws_max)),
                {"name": "name", "type": "string", "pattern": "{adjective} {noun} Report {seq:5}", "queryable": True},
                dict(name="datasetId", **{k: v for k, v in _ref("dataset-", ds_max).items() if k != "queryable"}),
                {"name": "webUrl", "type": "string", "pattern": "https://app.powerbi.com/groups/me/reports/{noun}{seq:6}"},
                {"name": "embedUrl", "type": "string", "pattern": "https://app.powerbi.com/reportEmbed?reportId={noun}{seq:6}"},
                {"name": "reportType", "type": "enum", "values": ["PowerBIReport"]},
                {"name": "createdDateTime", "type": "timestamp", "generator": "past_date", "range": [365, 90]},
                {"name": "modifiedDateTime", "type": "timestamp", "generator": "past_date", "range": [89, 1], "role": "updated_at"},
                {"name": "pbix", "type": "text", "min_size": int(pbix["min_size_bytes"]), "max_size": int(pbix["max_size_bytes"])},
            ],
            "count": int(vol["report"]),
        },
        {
            "name": "dataset", "class": "structured", "sdk_type": "record", "table_id": "datasets",
            "fields": [
                dict(name="workspace_ref", **_ref("workspace-", ws_max)),
                {"name": "name", "type": "string", "pattern": "{adjective} {noun} Dataset {seq:5}", "queryable": True},
                {"name": "configuredBy", "type": "string", "pattern": "{noun}.{adjective}@contoso.com"},
                {"name": "isRefreshable", "type": "bool", "probability": 0.8},
                {"name": "createdDate", "type": "timestamp", "generator": "past_date", "range": [365, 1]},
                {"name": "webUrl", "type": "string", "pattern": "https://app.powerbi.com/groups/me/datasets/{noun}{seq:6}"},
                {"name": "isOnPremGatewayRequired", "type": "bool", "probability": 0.15},
                {"name": "targetStorageMode", "type": "enum", "values": ["Abf", "DirectQuery", "PushStreaming"], "distribution": [0.6, 0.3, 0.1]},
            ],
            "count": int(vol["dataset"]),
        },
        {
            "name": "dashboard", "class": "structured", "sdk_type": "content_item", "table_id": "dashboards",
            "fields": [
                dict(name="workspace_ref", **_ref("workspace-", ws_max)),
                {"name": "displayName", "type": "string", "pattern": "{adjective} {noun} Dashboard {seq:5}", "queryable": True},
                {"name": "isReadOnly", "type": "bool", "probability": 0.1},
                {"name": "embedUrl", "type": "string", "pattern": "https://app.powerbi.com/dashboardEmbed?dashboardId={noun}{seq:6}"},
                {"name": "webUrl", "type": "string", "pattern": "https://app.powerbi.com/groups/me/dashboards/{noun}{seq:6}"},
            ],
            "count": int(vol["dashboard"]),
        },
        {
            "name": "dataflow", "class": "structured", "sdk_type": "record", "table_id": "dataflows",
            "fields": [
                dict(name="workspace_ref", **_ref("workspace-", ws_max)),
                {"name": "name", "type": "string", "pattern": "{adjective} {noun} Dataflow {seq:5}", "queryable": True},
                {"name": "description", "type": "string", "generator": "sentence"},
                {"name": "updatedDate", "type": "timestamp", "generator": "past_date", "range": [200, 1], "role": "updated_at"},
            ],
            "count": int(vol["dataflow"]),
        },
    ]

    relationships = [
        {"from": "report", "to": "workspace", "type": "IN_WORKSPACE", "cardinality": "many-to-one", "avg_per_source": 1},
        {"from": "dataset", "to": "workspace", "type": "IN_WORKSPACE", "cardinality": "many-to-one", "avg_per_source": 1},
        {"from": "dashboard", "to": "workspace", "type": "IN_WORKSPACE", "cardinality": "many-to-one", "avg_per_source": 1},
        {"from": "dataflow", "to": "workspace", "type": "IN_WORKSPACE", "cardinality": "many-to-one", "avg_per_source": 1},
        {"from": "report", "to": "dataset", "type": "USES_DATASET", "cardinality": "many-to-one", "avg_per_source": 1},
    ]

    rl = cfg.get("rate_limit", {})
    rl_routes = set(rl.get("routes") or []) if rl.get("enabled") else set()
    rl_block = {"rps": float(rl.get("rps", 5)), "burst": int(rl.get("burst", 100))}

    def route(path, **kw):
        r = {"path": path}
        r.update(kw)
        if path in rl_routes:
            r["rate_limit"] = dict(rl_block)
        return r

    routes = [
        {"path": "POST /oauth2/v2.0/token", "operation": "function",
         "response": {"static_fields": {"token_type": "Bearer", "expires_in": 3599, "ext_expires_in": 3599, "access_token": "emulator.access.token"}}},
        route("GET /v1.0/myorg/groups", source_type="workspace", operation="list",
              response={"wrapper_key": "value", "item_mapping": {
                  "source_id": "id", "name": "name", "type": "type", "state": "state",
                  "isReadOnly": "isReadOnly", "isOnDedicatedCapacity": "isOnDedicatedCapacity", "description": "description"}}),
        route("GET /v1.0/myorg/groups/{groupId}/reports", source_type="report", operation="list",
              path_filter={"groupId": "workspace_ref"},
              response={"wrapper_key": "value", "item_mapping": {
                  "source_id": "id", "name": "name", "datasetId": "datasetId", "webUrl": "webUrl",
                  "embedUrl": "embedUrl", "reportType": "reportType",
                  "createdDateTime": "createdDateTime", "modifiedDateTime": "modifiedDateTime"}}),
        route("GET /v1.0/myorg/groups/{groupId}/datasets", source_type="dataset", operation="list",
              path_filter={"groupId": "workspace_ref"},
              response={"wrapper_key": "value", "item_mapping": {
                  "source_id": "id", "name": "name", "configuredBy": "configuredBy", "isRefreshable": "isRefreshable",
                  "createdDate": "createdDate", "webUrl": "webUrl",
                  "isOnPremGatewayRequired": "isOnPremGatewayRequired", "targetStorageMode": "targetStorageMode"}}),
        route("GET /v1.0/myorg/groups/{groupId}/dashboards", source_type="dashboard", operation="list",
              path_filter={"groupId": "workspace_ref"},
              response={"wrapper_key": "value", "item_mapping": {
                  "source_id": "id", "displayName": "displayName", "isReadOnly": "isReadOnly",
                  "embedUrl": "embedUrl", "webUrl": "webUrl"}}),
        route("GET /v1.0/myorg/groups/{groupId}/dataflows", source_type="dataflow", operation="list",
              path_filter={"groupId": "workspace_ref"},
              response={"wrapper_key": "value", "item_mapping": {
                  "source_id": "objectId", "name": "name", "description": "description", "updatedDate": "updatedDate"}}),
        route("GET /v1.0/myorg/groups/{groupId}/reports/{reportId}/Export", source_type="report",
              operation="blob_field", blob_field="pbix", content_type="application/octet-stream"),
    ]

    spec = {
        "version": "2",
        "name": "Power BI REST API Emulator (harness)",
        "domains": ["contoso.com"],
        "generation": {"seed": int(cfg.get("seed", 42))},
        "object_types": object_types,
        "relationships": relationships,
        "api_surface": {
            "auth": {"mode": "none"},
            "pagination": {"style": "odata_next_link", "page_size_param": "$top",
                           "page_token_param": "$skiptoken", "default_page_size": 100000, "max_page_size": 100000},
            "error_format": "odata",
            "routes": routes,
        },
    }
    return spec


def build_spec_yaml(cfg):
    return yaml.safe_dump(build_spec(cfg), sort_keys=False, width=4096)
