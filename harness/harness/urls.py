from django.urls import path
from runner import views

urlpatterns = [
    path("", views.index, name="index"),
    path("run", views.start_run, name="start_run"),
    path("runs/<int:run_id>", views.run_detail, name="run_detail"),
    path("runs/<int:run_id>/status.json", views.run_status, name="run_status"),
    path("config/reload", views.reload_config, name="reload_config"),
]
