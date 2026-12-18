import json
import logging
import time

from fastapi import FastAPI, Request
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from prometheus_client import Counter, Histogram, make_asgi_app

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
ERRORS = Counter("http_errors_total", "HTTP responses with status >= 400", ["path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Request duration", ["method", "path"])
logger = logging.getLogger("taskflow")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {"time": self.formatTime(record), "level": record.levelname, "message": record.getMessage()}
        data.update(getattr(record, "extra_fields", {}))
        return json.dumps(data)


def setup(app: FastAPI):
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    app.mount("/metrics", make_asgi_app())

    @app.middleware("http")
    async def observe(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        route = request.scope.get("route")
        path = route.path if route else request.url.path
        status = str(response.status_code)
        REQUESTS.labels(request.method, path, status).inc()
        LATENCY.labels(request.method, path).observe(duration)
        trace_id = format(trace.get_current_span().get_span_context().trace_id, "032x")
        fields = {"method": request.method, "path": request.url.path, "status": response.status_code,
                  "duration_ms": round(duration * 1000, 2), "trace_id": trace_id}
        if response.status_code >= 400:
            ERRORS.labels(path, status).inc()
        level = logging.ERROR if response.status_code >= 400 else logging.INFO
        logger.log(level, "request", extra={"extra_fields": fields})
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    FastAPIInstrumentor.instrument_app(app)