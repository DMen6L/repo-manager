import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from backend.metrics import RequestMetricsMiddleware
from backend.server import app

client = TestClient(app)


def _samples(text: str) -> dict:
    return {
        (sample.name, tuple(sorted(sample.labels.items()))): sample.value
        for family in text_string_to_metric_families(text)
        for sample in family.samples
    }


def _value(samples: dict, name: str, **labels: str) -> float:
    return samples.get((name, tuple(sorted(labels.items()))), 0)


def test_metrics_count_real_requests_and_observe_durations() -> None:
    before = _samples(client.get("/metrics").text)
    for _ in range(5):
        assert client.get("/healthz").status_code == 200
    assert client.get("/cases/metrics-missing-case").status_code == 404

    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain;")
    assert "# TYPE http_requests_total counter" in response.text
    assert "# TYPE http_request_duration_seconds histogram" in response.text
    after = _samples(response.text)
    labels = {"method": "GET", "route": "/healthz"}
    assert _value(after, "http_requests_total", **labels, code="200") - _value(
        before, "http_requests_total", **labels, code="200"
    ) == 5
    assert _value(after, "http_request_duration_seconds_count", **labels) - _value(
        before, "http_request_duration_seconds_count", **labels
    ) == 5
    assert _value(
        after, "http_requests_total", method="GET", route="/cases/{case_name}", code="404"
    ) - _value(
        before, "http_requests_total", method="GET", route="/cases/{case_name}", code="404"
    ) == 1


def test_route_templates_and_unmatched_paths_have_bounded_series() -> None:
    client.get("/metrics-missing/seed")
    client.get("/cases/metrics-seed")
    before = _samples(client.get("/metrics").text)

    for number in range(20):
        assert client.get(f"/metrics-missing/{number}").status_code == 404
        assert client.get(f"/cases/metrics-case-{number}").status_code == 404

    after = _samples(client.get("/metrics").text)
    assert set(after) == set(before)
    routes = {dict(labels)["route"] for name, labels in after if name == "http_requests_total"}
    assert "unmatched" in routes
    assert "/cases/{case_name}" in routes
    assert not any("metrics-missing" in route or "metrics-case" in route for route in routes)


def test_request_log_is_json_and_omits_query_values(capsys) -> None:
    client.get("/healthz?api_key=example-sensitive-query")
    output = capsys.readouterr().out
    lines = output.splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["msg"] == "request"
    assert entry["method"] == "GET"
    assert entry["route"] == "/healthz"
    assert entry["status"] == 200
    assert entry["duration_s"] >= 0
    assert "example-sensitive-query" not in output


def test_unhandled_errors_are_counted_as_500() -> None:
    error_app = FastAPI()
    error_app.add_middleware(RequestMetricsMiddleware)

    @error_app.get("/metrics-error-test")
    def fail() -> None:
        raise RuntimeError("Example request failure")

    labels = {"method": "GET", "route": "/metrics-error-test"}
    before = _samples(client.get("/metrics").text)
    with TestClient(error_app, raise_server_exceptions=False) as error_client:
        assert error_client.get("/metrics-error-test").status_code == 500
    after = _samples(client.get("/metrics").text)
    assert _value(after, "http_requests_total", **labels, code="500") - _value(
        before, "http_requests_total", **labels, code="500"
    ) == 1
    assert _value(after, "http_request_duration_seconds_count", **labels) - _value(
        before, "http_request_duration_seconds_count", **labels
    ) == 1
