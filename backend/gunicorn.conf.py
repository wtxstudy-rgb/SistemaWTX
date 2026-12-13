"""Configuração do Gunicorn (lida automaticamente quando o comando roda dentro de `backend/`).

Parâmetros de linha de comando (como --bind) têm prioridade sobre este arquivo. Tudo é ajustável por variável de ambiente.
"""
import os

worker_class = "gthread"  # várias threads por worker: uma requisição lenta não trava as demais
workers = int(os.environ.get("WEB_CONCURRENCY", "1"))  # Render grátis tem ~512 MB: 1 worker com várias threads
threads = int(os.environ.get("GUNICORN_THREADS", "4"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "120"))
graceful_timeout = 30
keepalive = 5
max_requests = int(os.environ.get("GUNICORN_MAX_REQUESTS", "1000"))
max_requests_jitter = 100
