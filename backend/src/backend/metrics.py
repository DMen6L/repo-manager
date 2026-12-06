"""Request metrics and JSON logs, with bounded route labels."""

import json
import sys
from threading import Lock
from time import perf_counter

from prometheus_client import CollectorRegistry, Counter, Histogram
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REGISTRY = CollectorRegistry()
REQUESTS = Counter(
    "http_requests_total",
    "Requests served, by method, route and status code.",
    ["method", "route", "code"],
    registry=REGISTRY,
)
DURATION = Histogram(
    "http_request_duration_seconds",
    "Time to answer a request, in seconds.",
    ["method", "route"],
    registry=REGISTRY,
)
_LOG_LOCK = Lock()


class RequestMetricsMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = perf_counter()
        status_code = 500

        async def record_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, record_status)
        finally:
            seconds = perf_counter() - started
            # Routing has completed: /cases/{case_name}, never a user-supplied URL.
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            method = scope["method"]
            REQUESTS.labels(method, route, str(status_code)).inc()
            DURATION.labels(method, route).observe(seconds)
            line = json.dumps(
                {
                    "level": "info",
                    "msg": "request",
                    "method": method,
                    "route": route,
                    "status": status_code,
                    "duration_s": round(seconds, 6),
                }
            )
            with _LOG_LOCK:
                sys.stdout.write(line + "\n")
                sys.stdout.flush()
