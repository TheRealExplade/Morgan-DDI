"""Process limits for Render Free and the local production smoke test."""

import os

bind = "0.0.0.0:" + os.environ.get("PORT", "10000")
workers = 1
worker_class = "sync"
timeout = 45
graceful_timeout = 15
backlog = 16
limit_request_line = 2048
limit_request_fields = 40
limit_request_field_size = 4096
accesslog = None
errorlog = "-"
control_socket_disable = True
