#!/usr/bin/env python3
"""Check the running local monitoring stack using its real HTTP APIs."""

import json
import math
from http.client import HTTPException
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

APP_URL = "http://127.0.0.1:8080"
PROMETHEUS_URL = "http://127.0.0.1:9090"
GRAFANA_URL = "http://127.0.0.1:3000"
DASHBOARD_UID = "repo-manager-red"


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response)


def check() -> None:
    deadline = time.monotonic() + 90
    last_error = "The services have not answered yet"
    while time.monotonic() < deadline:
        try:
            assert get_json(APP_URL + "/healthz")["status"] == "ok", "The app is not ready"
            targets = get_json(PROMETHEUS_URL + "/api/v1/targets")["data"]["activeTargets"]
            assert any(
                target["labels"].get("job") == "app" and target["health"] == "up"
                for target in targets
            ), "Prometheus's app target is not UP"
            dashboard = get_json(GRAFANA_URL + "/api/dashboards/uid/" + DASHBOARD_UID)
            assert len(dashboard["dashboard"]["panels"]) == 4, "Grafana did not load four panels"
            datasource = get_json(GRAFANA_URL + "/api/datasources/uid/prometheus")
            assert datasource["url"] == "http://prometheus:9090"
            break
        except (OSError, HTTPException, ValueError, KeyError, AssertionError) as error:
            last_error = f"{type(error).__name__}: {error}"
            time.sleep(2)
    else:
        raise RuntimeError(last_error)

    for route, count, expected_status in (("/healthz", 60, 200), ("/nope", 30, 404)):
        for _ in range(count):
            try:
                with urllib.request.urlopen(APP_URL + route, timeout=5) as response:
                    status = response.status
            except urllib.error.HTTPError as error:
                status = error.code
            assert status == expected_status, (route, status)

    root = Path(__file__).resolve().parents[1]
    dashboard = json.loads((root / "dashboards/repo-manager.json").read_text())
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            for panel in dashboard["panels"]:
                expression = panel["targets"][0]["expr"].replace("$__rate_interval", "1m")
                query = urllib.parse.urlencode({"query": expression})
                result = get_json(PROMETHEUS_URL + "/api/v1/query?" + query)
                assert result["status"] == "success", panel["title"]
                series = result["data"]["result"]
                assert series, f"No data for {panel['title']}"
                assert all(math.isfinite(float(item["value"][1])) for item in series), panel["title"]
            print("Prometheus target UP; Grafana provisioned; all four dashboard queries return data.")
            return
        except (OSError, HTTPException, ValueError, KeyError, AssertionError) as error:
            last_error = f"{type(error).__name__}: {error}"
            time.sleep(2)
    raise RuntimeError(last_error)


if __name__ == "__main__":
    try:
        check()
    except Exception as error:
        message = f"{type(error).__name__}: {error}"
        message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::error title=M6 monitoring stack::{message}", flush=True)
        raise
