"""Toolify security: headers, same-site check for forms, simple rate limit, safe error pages."""
import os
import time
import threading
from collections import defaultdict, deque
from urllib.parse import urlparse

from flask import request, render_template, abort

RATE_LIMIT = 40      # max POST requests (tool uses) per visitor...
RATE_WINDOW = 600    # ...in this many seconds (10 minutes)

CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "font-src 'self' data: https://cdn.jsdelivr.net; "
    "img-src 'self' data: https:; "
    "connect-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)


def register(app):
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),  # https only on Render
    )
    hits = defaultdict(deque)
    lock = threading.Lock()

    @app.before_request
    def guard_posts():
        if request.method != "POST":
            return None

        # 1) Block forms posted from other websites
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403)
        source = request.headers.get("Origin") or request.headers.get("Referer")
        if source and urlparse(source).netloc != request.host:
            abort(403)

        # 2) Limit how often one visitor can use the heavy tools
        ip = request.remote_addr or "unknown"
        now = time.time()
        with lock:
            queue = hits[ip]
            while queue and now - queue[0] > RATE_WINDOW:
                queue.popleft()
            if len(queue) >= RATE_LIMIT:
                abort(429)
            queue.append(now)
            if len(hits) > 5000:  # keep memory small
                for key in [k for k, v in hits.items() if not v]:
                    del hits[key]
        return None

    @app.after_request
    def add_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = CSP
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    messages = {
        403: ("Request blocked", "This request could not be verified. Please use the form on our website."),
        404: ("Page not found", "The page you are looking for does not exist."),
        429: ("Too many requests", "You have used the tools many times in a short period. Please wait a few minutes and try again."),
    }

    def make_handler(code):
        def handler(error):
            title, text = messages[code]
            response = app.make_response(render_template("error.html", code=code, title=title, text=text))
            response.status_code = code
            if code == 429:
                response.headers["Retry-After"] = str(RATE_WINDOW)
            return response
        handler.__name__ = f"error_{code}"
        return handler

    for status in messages:
        app.register_error_handler(status, make_handler(status))
