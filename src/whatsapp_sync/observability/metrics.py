"""
Prometheus metrics collection
"""

from functools import wraps
from typing import Callable, Optional
from contextvars import ContextVar

from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    Summary,
    CollectorRegistry,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from prometheus_client.core import GaugeMetricFamily

from whatsapp_sync.config import get_settings


# Custom registry for isolation
_registry: Optional[CollectorRegistry] = None
_metrics_initialized = False


def get_registry() -> CollectorRegistry:
    global _registry
    if _registry is None:
        _registry = CollectorRegistry()
    return _registry


# =========================================================================
# Metric Definitions
# =========================================================================

# HTTP Metrics
http_requests_total = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
    registry=get_registry(),
)

http_request_duration_seconds = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
    buckets=[0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
    registry=get_registry(),
)

http_request_size_bytes = Histogram(
    "http_request_size_bytes",
    "HTTP request size in bytes",
    ["method", "endpoint"],
    registry=get_registry(),
)

http_response_size_bytes = Histogram(
    "http_response_size_bytes",
    "HTTP response size in bytes",
    ["method", "endpoint"],
    registry=get_registry(),
)

# Database Metrics
db_query_duration_seconds = Histogram(
    "db_query_duration_seconds",
    "Database query duration in seconds",
    ["operation", "table"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
    registry=get_registry(),
)

db_connections_active = Gauge(
    "db_connections_active",
    "Active database connections",
    registry=get_registry(),
)

db_connections_idle = Gauge(
    "db_connections_idle",
    "Idle database connections",
    registry=get_registry(),
)

# Ingestion Metrics
ingestion_jobs_total = Counter(
    "ingestion_jobs_total",
    "Total ingestion jobs",
    ["connector_type", "status"],
    registry=get_registry(),
)

ingestion_job_duration_seconds = Histogram(
    "ingestion_job_duration_seconds",
    "Ingestion job duration in seconds",
    ["connector_type"],
    buckets=[1, 5, 10, 30, 60, 300, 600, 1800, 3600],
    registry=get_registry(),
)

ingestion_items_processed = Counter(
    "ingestion_items_processed_total",
    "Total items processed by ingestion",
    ["connector_type", "item_type", "status"],  # status: created, updated, failed
    registry=get_registry(),
)

ingestion_lag_seconds = Gauge(
    "ingestion_lag_seconds",
    "Ingestion lag in seconds (time since last message)",
    ["tenant_id", "connector_id"],
    registry=get_registry(),
)

# Business Metrics
tenant_count = Gauge(
    "tenant_count",
    "Total number of tenants",
    registry=get_registry(),
)

user_count = Gauge(
    "user_count",
    "Total number of users",
    ["tenant_id"],
    registry=get_registry(),
)

message_count = Gauge(
    "message_count",
    "Total messages in system",
    ["tenant_id"],
    registry=get_registry(),
)

chat_count = Gauge(
    "chat_count",
    "Total chats in system",
    ["tenant_id"],
    registry=get_registry(),
)

contact_count = Gauge(
    "contact_count",
    "Total contacts in system",
    ["tenant_id"],
    registry=get_registry(),
)

# Storage Metrics
storage_objects_total = Gauge(
    "storage_objects_total",
    "Total objects in storage",
    ["tenant_id", "bucket"],
    registry=get_registry(),
)

storage_bytes_total = Gauge(
    "storage_bytes_total",
    "Total bytes in storage",
    ["tenant_id", "bucket"],
    registry=get_registry(),
)

# Search Metrics
search_indexed_documents = Gauge(
    "search_indexed_documents",
    "Documents in search index",
    ["tenant_id", "index"],
    registry=get_registry(),
)

search_query_duration_seconds = Histogram(
    "search_query_duration_seconds",
    "Search query duration in seconds",
    ["index"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
    registry=get_registry(),
)

# Cache Metrics
cache_hits = Counter(
    "cache_hits_total",
    "Cache hits",
    ["cache_name"],
    registry=get_registry(),
)

cache_misses = Counter(
    "cache_misses_total",
    "Cache misses",
    ["cache_name"],
    registry=get_registry(),
)

# Celery/Task Metrics
task_duration_seconds = Histogram(
    "task_duration_seconds",
    "Celery task duration in seconds",
    ["task_name"],
    buckets=[0.1, 0.5, 1, 5, 10, 30, 60, 300, 600],
    registry=get_registry(),
)

task_total = Counter(
    "task_total",
    "Total tasks executed",
    ["task_name", "status"],  # status: success, failure, retry
    registry=get_registry(),
)

# Error Metrics
errors_total = Counter(
    "errors_total",
    "Total errors",
    ["error_type", "component"],
    registry=get_registry(),
)


class MetricsCollector:
    """High-level metrics collector"""
    
    def __init__(self):
        pass
    
    # HTTP
    def record_http_request(self, method: str, endpoint: str, status: int, duration: float, req_size: int = 0, resp_size: int = 0):
        http_requests_total.labels(method=method, endpoint=endpoint, status=str(status)).inc()
        http_request_duration_seconds.labels(method=method, endpoint=endpoint).observe(duration)
        if req_size:
            http_request_size_bytes.labels(method=method, endpoint=endpoint).observe(req_size)
        if resp_size:
            http_response_size_bytes.labels(method=method, endpoint=endpoint).observe(resp_size)
    
    # Database
    def record_db_query(self, operation: str, table: str, duration: float):
        db_query_duration_seconds.labels(operation=operation, table=table).observe(duration)
    
    def set_db_connections(self, active: int, idle: int):
        db_connections_active.set(active)
        db_connections_idle.set(idle)
    
    # Ingestion
    def record_ingestion_job(self, connector_type: str, status: str, duration: float):
        ingestion_jobs_total.labels(connector_type=connector_type, status=status).inc()
        ingestion_job_duration_seconds.labels(connector_type=connector_type).observe(duration)
    
    def record_ingestion_items(self, connector_type: str, item_type: str, status: str, count: int):
        ingestion_items_processed.labels(connector_type=connector_type, item_type=item_type, status=status).inc(count)
    
    def set_ingestion_lag(self, tenant_id: str, connector_id: str, lag_seconds: float):
        ingestion_lag_seconds.labels(tenant_id=tenant_id, connector_id=connector_id).set(lag_seconds)
    
    # Business
    def set_tenant_count(self, count: int):
        tenant_count.set(count)
    
    def set_user_count(self, tenant_id: str, count: int):
        user_count.labels(tenant_id=tenant_id).set(count)
    
    def set_message_count(self, tenant_id: str, count: int):
        message_count.labels(tenant_id=tenant_id).set(count)
    
    def set_chat_count(self, tenant_id: str, count: int):
        chat_count.labels(tenant_id=tenant_id).set(count)
    
    def set_contact_count(self, tenant_id: str, count: int):
        contact_count.labels(tenant_id=tenant_id).set(count)
    
    # Storage
    def set_storage_objects(self, tenant_id: str, bucket: str, count: int):
        storage_objects_total.labels(tenant_id=tenant_id, bucket=bucket).set(count)
    
    def set_storage_bytes(self, tenant_id: str, bucket: str, bytes_: int):
        storage_bytes_total.labels(tenant_id=tenant_id, bucket=bucket).set(bytes_)
    
    # Search
    def set_search_documents(self, tenant_id: str, index: str, count: int):
        search_indexed_documents.labels(tenant_id=tenant_id, index=index).set(count)
    
    def record_search_query(self, index: str, duration: float):
        search_query_duration_seconds.labels(index=index).observe(duration)
    
    # Cache
    def record_cache_hit(self, cache_name: str):
        cache_hits.labels(cache_name=cache_name).inc()
    
    def record_cache_miss(self, cache_name: str):
        cache_misses.labels(cache_name=cache_name).inc()
    
    # Tasks
    def record_task(self, task_name: str, status: str, duration: float):
        task_total.labels(task_name=task_name, status=status).inc()
        task_duration_seconds.labels(task_name=task_name).observe(duration)
    
    # Errors
    def record_error(self, error_type: str, component: str):
        errors_total.labels(error_type=error_type, component=component).inc()


# Global instances
_metrics_collector: Optional[MetricsCollector] = None


def get_metrics() -> MetricsCollector:
    global _metrics_collector
    if _metrics_collector is None:
        _metrics_collector = MetricsCollector()
    return _metrics_collector


def setup_metrics(app=None):
    """Initialize metrics (called on app startup)"""
    global _metrics_initialized
    if _metrics_initialized:
        return
    
    _metrics_initialized = True
    
    if app:
        # Add metrics endpoint
        @app.get("/metrics", include_in_schema=False)
        async def metrics_endpoint():
            from fastapi import Response
            return Response(content=generate_latest(get_registry()), media_type=CONTENT_TYPE_LATEST)
    
    return get_registry()


# Decorator for timing functions
def time_it(metric_name: str, labels: dict = None):
    """Decorator to time a function"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            import time
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                duration = time.perf_counter() - start
                # Could record to histogram here
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            import time
            start = time.perf_counter()
            try:
                return await func(*args, **kwargs)
            finally:
                duration = time.perf_counter() - start
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    return decorator
