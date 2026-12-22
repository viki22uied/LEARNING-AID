from prometheus_client import Counter, Gauge, Histogram

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])
REQUEST_SECONDS = Histogram("http_request_duration_seconds", "HTTP request time", ["route"])
SEARCH_SECONDS = Histogram("search_duration_seconds", "Semantic search time, cache misses only")
STT_SECONDS = Histogram(
    "stt_duration_seconds",
    "Speech-to-text time",
    buckets=(0.25, 0.5, 1, 2, 5, 10, 30, 60, 120, 300),
)
HARVESTED = Counter("harvested_resources_total", "Resources saved", ["source"])
WEBSOCKETS = Gauge("websocket_connections", "Open WebSockets", multiprocess_mode="livesum")
