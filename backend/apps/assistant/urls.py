from django.urls import path

from .views import ChatView, StatusView

urlpatterns = [
    path("chat/", ChatView.as_view(), name="assistant-chat"),
    path("status/", StatusView.as_view(), name="assistant-status"),
]
