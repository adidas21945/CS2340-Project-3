from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("", views.ask, name="ask"),
    path("scam-check/", views.scam_check, name="scam_check"),
    path("recovery/", views.recovery, name="recovery"),
    path("monitor/", views.monitor, name="monitor"),
    path("monitor/export.csv", views.export_queries, name="export_queries"),
]

