import os

from prometheus_client import multiprocess

bind = "0.0.0.0:8000"
workers = int(os.environ.get("API_WORKERS", "4"))
worker_class = "uvicorn_worker.UvicornWorker"
timeout = 300


def child_exit(_server, worker):
    multiprocess.mark_process_dead(worker.pid)
