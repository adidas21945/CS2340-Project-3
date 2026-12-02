from django.urls import path

from . import views

app_name = "ingestion"

urlpatterns = [
    path("upload/", views.upload_pdf, name="upload_pdf"),
    path("manage/", views.manage, name="manage"),
    path("manage/reload/", views.reload_all, name="reload_all"),
    path("manage/clear/", views.clear_all, name="clear_all"),
    path("manage/source/<int:pk>/<str:action>/", views.source_action, name="source_action"),
]
