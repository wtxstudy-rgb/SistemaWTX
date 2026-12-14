import os

from celery import Celery

from config.entrypoint import default_settings_module

os.environ.setdefault("DJANGO_SETTINGS_MODULE", default_settings_module())

app = Celery("wtx")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
