"""
Request security: authentication on every API route, role checks for writes, CSRF header on unsafe methods,
request IDs, access logging without secrets, security headers and a generic error handler.
"""
import logging
import re
import time
import uuid
from typing import Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from backend.app.security import auth

log = logging.getLogger("foodiq.access")

PUBLIC = [re.compile(p) for p in (r"^/api/v1/health(/ready)?$", r"^/api/v1/auth/(login|me)$", r"^/$", r"^/static/", r"^/favicon\.ico$")]
DOCS = [re.compile(p) for p in (r"^/docs", r"^/redoc", r"^/openapi\.json$")]
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
# Minimum role for unsafe methods (first match wins); every other unsafe request needs "analyst"
WRITE_POLICY = [
    (re.compile(r"^/api/v1/claims/[^/]+/review$"), "reviewer"),
    (re.compile(r"^/api/v1/admin/"), "admin"),
    (re.compile(r"^/api/v1/disclosures/[^/]+/(approve|rollback)$"), "admin"),
    (re.compile(r"^/api/v1/extensions/(companies|metrics)$"), "admin"),
    (re.compile(r"^/api/v1/auth/(logout|password)$"), "viewer"),
]
READ_POLICY = [(re.compile(r"^/api/v1/admin/"), "admin")]


def _required_role(method: str, path: str) -> str:
    table = WRITE_POLICY if method in UNSAFE else READ_POLICY
    for rx, role in table:
        if rx.match(path):
            return role
    return "analyst" if method in UNSAFE else "viewer"


def _client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


class SecurityMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, docs_public: bool = False):
        super().__init__(app)
        self.docs_public = docs_public

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = rid
        start = time.perf_counter()
        path, method = request.url.path, request.method
        user = auth.session_user(request.cookies.get(auth.COOKIE))
        request.state.user = user
        public = any(p.match(path) for p in PUBLIC) or (self.docs_public and any(p.match(path) for p in DOCS))
        try:
            if not public:
                if not user:
                    return self._finish(JSONResponse({"detail": "Authentication required"}, status_code=401), rid, request, start, None)
                if method in UNSAFE and request.headers.get(auth.CSRF_HEADER) != "1":
                    return self._finish(JSONResponse({"detail": "Missing CSRF header"}, status_code=403), rid, request, start, user)
                need = _required_role(method, path)
                if not auth.has_role(user, need):
                    return self._finish(JSONResponse({"detail": f"Requires the {need} role"}, status_code=403), rid, request, start, user)
            elif method in UNSAFE and path.startswith("/api/") and request.headers.get(auth.CSRF_HEADER) != "1":
                return self._finish(JSONResponse({"detail": "Missing CSRF header"}, status_code=403), rid, request, start, user)
            response = await call_next(request)
        except Exception:
            log.exception("unhandled error request_id=%s path=%s", rid, path)
            response = JSONResponse({"detail": "Internal error", "request_id": rid}, status_code=500)
        return self._finish(response, rid, request, start, user)

    def _finish(self, response: Response, rid: str, request: Request, start: float, user) -> Response:
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; frame-ancestors 'self'; object-src 'self'; base-uri 'self'")
        # Access log: method, path (no query string: it can carry search terms), status, user, duration. Never cookies or bodies.
        log.info("request_id=%s method=%s path=%s status=%s user=%s ms=%.1f", rid, request.method, request.url.path,
                 response.status_code, (user or {}).get("username", "-"), (time.perf_counter() - start) * 1000)
        return response
