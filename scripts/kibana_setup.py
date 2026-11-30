"""Provision the Kibana index pattern, visualizations, and dashboard.

Kibana has no declarative config file, so everything is created through its
saved-objects API. Safe to re-run.

This uses the *classic* visualization format (`visState` plus `aggs`), which is
a public, documented schema. The Lens format was tried first and abandoned: its
internal `state` object is undocumented and version-specific, and hand-writing
it produced panels that saved cleanly but rendered with "Provided column name or
index is invalid".

    python scripts/kibana_setup.py --url http://localhost:5601
"""

from __future__ import annotations

import argparse
import contextlib
import json
import time

import httpx

INDEX_PATTERN_ID = "fl-logs"
DASHBOARD_ID = "fl-dashboard"
VERSION = "8.15.3"

# Every panel reads only scored transactions, which is what the app emits on
# each POST /score.
INDEX_REF = "kibanaSavedObjectMeta.searchSourceJSON.index"
SEARCH_SOURCE = json.dumps(
    {
        "query": {"query": "message:scored", "language": "kuery"},
        "filter": [],
        "indexRefName": INDEX_REF,
    }
)


def _index_pattern() -> dict:
    # Do not set "fields": Kibana populates it from Elasticsearch on first use.
    # Declaring an empty array makes the pattern claim it has no fields.
    return {
        "type": "index-pattern",
        "id": INDEX_PATTERN_ID,
        "attributes": {"title": "fraudloop-*", "timeFieldName": "ts"},
    }


def _visualization(vis_id: str, title: str, vis_type: str, params: dict, aggs: list[dict]) -> dict:
    return {
        "type": "visualization",
        "id": vis_id,
        "attributes": {
            "title": title,
            "visState": json.dumps({"title": title, "type": vis_type, "params": params, "aggs": aggs}),
            "uiStateJSON": "{}",
            "description": "",
            "version": 1,
            "kibanaSavedObjectMeta": {"searchSourceJSON": SEARCH_SOURCE},
        },
        "references": [{"name": INDEX_REF, "type": "index-pattern", "id": INDEX_PATTERN_ID}],
    }


def _axis_titles() -> dict:
    return {}


def traffic_visualization() -> dict:
    params = {
        "type": "histogram",
        "grid": {"categoryLines": False},
        "categoryAxes": [
            {
                "id": "CategoryAxis-1",
                "type": "category",
                "position": "bottom",
                "show": True,
                "style": {},
                "scale": {"type": "linear"},
                "labels": {"show": True, "filter": True, "rotate": 0, "truncate": 100},
                "title": {},
            }
        ],
        "valueAxes": [
            {
                "id": "ValueAxis-1",
                "name": "LeftAxis-1",
                "type": "value",
                "position": "left",
                "show": True,
                "style": {},
                "scale": {"type": "linear", "mode": "normal"},
                "labels": {"show": True, "rotate": 0, "filter": False, "truncate": 100},
                "title": {"text": "Scored"},
            }
        ],
        "seriesParams": [
            {
                "show": True,
                "type": "histogram",
                "mode": "stacked",
                "data": {"label": "Count", "id": "1"},
                "valueAxis": "ValueAxis-1",
                "drawLinesBetweenPoints": True,
                "showCircles": True,
            }
        ],
        "addTooltip": True,
        "addLegend": False,
        "legendPosition": "right",
        "times": [],
        "addTimeMarker": False,
    }
    aggs = [
        {"id": "1", "enabled": True, "type": "count", "schema": "metric", "params": {}},
        {
            "id": "2",
            "enabled": True,
            "type": "date_histogram",
            "schema": "segment",
            "params": {
                "field": "ts",
                "useNormalizedEsInterval": True,
                "scaleMetricValues": False,
                "interval": "auto",
                "drop_partials": False,
                "min_doc_count": 1,
                "extended_bounds": {},
            },
        },
    ]
    return _visualization("fl-traffic", "Scored transactions over time", "histogram", params, aggs)


def decision_visualization() -> dict:
    params = {
        "type": "pie",
        "addTooltip": True,
        "addLegend": True,
        "legendPosition": "right",
        "isDonut": True,
        "labels": {"show": False, "values": True, "last_level": True, "truncate": 100},
    }
    aggs = [
        {"id": "1", "enabled": True, "type": "count", "schema": "metric", "params": {}},
        {
            "id": "2",
            "enabled": True,
            "type": "terms",
            "schema": "segment",
            "params": {
                "field": "decision",
                "size": 5,
                "order": "desc",
                "orderBy": "1",
                "otherBucket": False,
                "otherBucketLabel": "Other",
                "missingBucket": False,
                "missingBucketLabel": "Missing",
            },
        },
    ]
    return _visualization("fl-decisions", "Decision split", "pie", params, aggs)


def latency_visualization() -> dict:
    params = {
        "type": "metric",
        "addTooltip": True,
        "addLegend": False,
        "metric": {
            "percentageMode": False,
            "useRanges": False,
            "colorSchema": "Green to Red",
            "metricColorMode": "None",
            "colorsRange": [{"from": 0, "to": 100000}],
            "labels": {"show": True},
            "invertColors": False,
            "style": {"fontSize": 60},
        },
    }
    aggs = [
        {"id": "1", "enabled": True, "type": "avg", "schema": "metric", "params": {"field": "latency_ms"}}
    ]
    return _visualization("fl-latency", "Average scoring latency (ms)", "metric", params, aggs)


def dashboard(visualizations: list[dict]) -> dict:
    layout = [
        {"x": 0, "y": 0, "w": 32, "h": 15},
        {"x": 32, "y": 0, "w": 16, "h": 15},
        {"x": 0, "y": 15, "w": 16, "h": 10},
    ]
    panels = []
    references = []
    for index, vis in enumerate(visualizations):
        panel_index = str(index + 1)
        panels.append(
            {
                "version": VERSION,
                "type": "visualization",
                "gridData": {**layout[index], "i": panel_index},
                "panelIndex": panel_index,
                "embeddableConfig": {},
                "panelRefName": f"panel_{panel_index}",
            }
        )
        references.append(
            {"name": f"panel_{panel_index}", "type": "visualization", "id": vis["id"]}
        )

    return {
        "type": "dashboard",
        "id": DASHBOARD_ID,
        "attributes": {
            "title": "FraudLoop",
            "description": "Live fraud scoring activity: traffic, decisions, and latency.",
            "panelsJSON": json.dumps(panels),
            "optionsJSON": json.dumps(
                {"useMargins": True, "syncColors": False, "hidePanelTitles": False}
            ),
            "version": 1,
            "timeRestore": True,
            "timeFrom": "now-30m",
            "timeTo": "now",
            "kibanaSavedObjectMeta": {
                "searchSourceJSON": json.dumps(
                    {"query": {"query": "", "language": "kuery"}, "filter": []}
                )
            },
        },
        "references": references,
    }


def build_objects() -> list[dict]:
    visualizations = [
        traffic_visualization(),
        decision_visualization(),
        latency_visualization(),
    ]
    return [_index_pattern(), *visualizations, dashboard(visualizations)]


def wait_for_kibana(base_url: str, timeout: int = 180) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            response = httpx.get(f"{base_url}/api/status", timeout=5.0)
            if response.status_code == 200:
                level = response.json().get("status", {}).get("overall", {}).get("level")
                if level == "available":
                    return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(3)
    raise SystemExit(f"Kibana did not become available at {base_url} within {timeout}s")


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision Kibana objects.")
    parser.add_argument("--url", default="http://localhost:5601")
    parser.add_argument("--no-wait", action="store_true")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    if not args.no_wait:
        wait_for_kibana(base)

    headers = {"kbn-xsrf": "true"}

    # Drop the index pattern first: an existing one keeps a stale field cache,
    # so overwriting it in place does not pick up a mapping change. The panels
    # go too, so nothing still references the old pattern.
    stale = [("index-pattern", INDEX_PATTERN_ID)] + [
        ("visualization", vis_id) for vis_id in ("fl-traffic", "fl-decisions", "fl-latency")
    ]
    for obj_type, obj_id in stale:
        with contextlib.suppress(Exception):
            httpx.delete(
                f"{base}/api/saved_objects/{obj_type}/{obj_id}",
                headers=headers,
                timeout=30.0,
            )

    failures = 0
    for obj in build_objects():
        url = f"{base}/api/saved_objects/{obj['type']}/{obj['id']}?overwrite=true"
        payload = {"attributes": obj["attributes"], "references": obj.get("references", [])}
        try:
            response = httpx.post(url, json=payload, headers=headers, timeout=30.0)
        except Exception as exc:  # noqa: BLE001
            print(f"  FAIL  {obj['type']}/{obj['id']}: {exc}")
            failures += 1
            continue

        if response.status_code in (200, 201):
            print(f"  ok    {obj['type']}/{obj['id']}")
        else:
            print(f"  FAIL  {obj['type']}/{obj['id']}: {response.status_code} {response.text[:200]}")
            failures += 1

    if failures:
        print(f"\n{failures} object(s) failed")
        return 1

    print(f"\ndashboard ready: {base}/app/dashboards#/view/{DASHBOARD_ID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
