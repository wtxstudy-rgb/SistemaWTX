"""Container readiness probe: Django configuration plus live PostgreSQL connectivity."""
import os
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.production")

try:
    import django

    django.setup()
    from django.db import connections

    connection = connections["default"]
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        if cursor.fetchone()[0] != 1:
            raise RuntimeError("unexpected database response")
except Exception as exc:  # readiness must fail closed
    print(f"not ready: {exc}", file=sys.stderr)
    raise SystemExit(1)
