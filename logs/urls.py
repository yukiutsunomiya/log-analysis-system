from django.urls import path
from . import views

urlpatterns = [
    path("", views.log_list, name="log_list"),
    path("upload/", views.log_upload, name="log_upload"),
    path("uploads/", views.log_upload_list, name="log_upload_list"),
    path("<int:pk>/", views.log_detail, name="log_detail"),
    path("<int:pk>/delete/", views.log_delete, name="log_delete"),
    path("<int:pk>/edit/", views.log_edit, name="log_edit"),
]
