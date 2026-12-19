from time import perf_counter

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest


API_METHODS = {"GET", "HEAD", "OPTIONS", "POST", "PUT", "DELETE"}
REQUESTS = Counter(
    "servicedesk_http_requests_total",
    "Peticiones de la API por método, ruta y código HTTP.",
    ("method", "route", "status"),
)
DURATION = Histogram(
    "servicedesk_http_request_duration_seconds",
    "Tiempo de respuesta de la API en segundos.",
    ("method", "route"),
)
RUNNING = Gauge("servicedesk_api_running", "El proceso de FastAPI está respondiendo.")
RUNNING.set(1)


def setup_metrics(app: FastAPI):
    @app.middleware("http")
    async def measure_requests(request: Request, call_next):
        if not request.url.path.startswith("/api/"):
            return await call_next(request)

        start = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            method = request.method
            if method not in API_METHODS:
                method = "OTHER"

            # Agrupar por ruta evita crear una serie de métricas por cada ID.
            route = "unmatched"
            if request.scope.get("route") is not None:
                route = request.scope["route"].path
            REQUESTS.labels(method, route, str(status)).inc()
            DURATION.labels(method, route).observe(perf_counter() - start)


    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})
