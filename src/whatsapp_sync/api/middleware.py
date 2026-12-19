"""
Custom FastAPI Middleware
"""

import time
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from whatsapp_sync.config import get_settings
from whatsapp_sync.observability import get_logger, get_metrics


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Add correlation ID to requests"""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        return response


class TenantResolutionMiddleware(BaseHTTPMiddleware):
    """Resolve tenant from request"""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        settings = get_settings()
        
        if not settings.enable_multi_tenancy:
            # Single tenant mode - use default tenant
            request.state.tenant_id = None
            return await call_next(request)
        
        # Try to get tenant from header
        tenant_header = request.headers.get("X-Tenant-ID")
        if tenant_header:
            try:
                request.state.tenant_id = uuid.UUID(tenant_header)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={"detail": "Invalid tenant ID format"},
                )
        else:
            # Try to get from subdomain or path
            # For now, require header
            pass
        
        return await call_next(request)


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Log HTTP requests and responses"""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        logger = get_logger(__name__)
        metrics = get_metrics()
        
        start_time = time.perf_counter()
        
        # Log request
        log_request(logger, request.method, str(request.url.path))
        
        # Process request
        response = await call_next(request)
        
        # Calculate duration
        duration = time.perf_counter() - start_time
        
        # Log response
        log_response(logger, request.method, str(request.url.path), response.status_code, duration)
        
        # Record metrics
        metrics.record_http_request(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code,
            duration=duration,
        )
        
        # Add timing header
        response.headers["X-Response-Time"] = f"{duration:.4f}"
        
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware"""
    
    def __init__(self, app, requests_per_minute: int = 60, burst: int = 10):
        super().__init__(app)
        self.requests_per_minute = requests_per_minute
        self.burst = burst
        self._buckets: dict[str, tuple[float, int]] = {}  # key -> (window_start, count)
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip for health checks
        if request.url.path in ["/health", "/ready", "/metrics"]:
            return await call_next(request)
        
        # Get client identifier
        client_id = self._get_client_id(request)
        
        # Check rate limit
        if not self._check_rate_limit(client_id):
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded"},
                headers={"Retry-After": "60"},
            )
        
        return await call_next(request)
    
    def _get_client_id(self, request: Request) -> str:
        # Use API key if present
        api_key = request.headers.get("X-API-Key")
        if api_key:
            return f"apikey:{api_key[:8]}"
        
        # Use user ID if authenticated
        if hasattr(request.state, "user") and request.state.user:
            return f"user:{request.state.user.id}"
        
        # Fall back to IP
        forwarded = request.headers.get("X-Forwarded-For")
        ip = forwarded.split(",")[0].strip() if forwarded else request.client.host
        return f"ip:{ip}"
    
    def _check_rate_limit(self, client_id: str) -> bool:
        import time
        now = time.time()
        window_start = int(now // 60) * 60
        
        if client_id not in self._buckets:
            self._buckets[client_id] = (window_start, 0)
        
        bucket_window, count = self._buckets[client_id]
        
        if bucket_window != window_start:
            # New window
            self._buckets[client_id] = (window_start, 1)
            return True
        
        if count >= self.requests_per_minute:
            return False
        
        self._buckets[client_id] = (bucket_window, count + 1)
        return True
