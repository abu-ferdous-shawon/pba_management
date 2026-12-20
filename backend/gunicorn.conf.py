"""Gunicorn settings: uvicorn workers, graceful shutdown, small-VPS friendly defaults."""

import os

bind = "0.0.0.0:8000"
worker_class = "uvicorn.workers.UvicornWorker"
workers = int(os.environ.get("PBA_WORKERS", "2"))
graceful_timeout = 30  # finish in-flight requests on SIGTERM
timeout = 60
keepalive = 5
max_requests = 5000  # recycle workers to bound memory growth
max_requests_jitter = 500
accesslog = None  # the app writes its own JSON access log
