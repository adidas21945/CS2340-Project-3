from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("", views.ask, name="ask"),
    path("monitor/", views.monitor, name="monitor"),
]
