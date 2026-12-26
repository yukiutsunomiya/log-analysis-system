from django.urls import path
from . import views

urlpatterns = [
    path("", views.log_list, name="log_list"),

    # ユーザー登録
    path("register/", views.register, name="register"),
    # アカウント削除
    path("account/delete/", views.account_delete, name="account_delete"),

    path("upload/", views.log_upload, name="log_upload"),
    path("uploads/", views.log_upload_list, name="log_upload_list"),
    path("uploads/<int:pk>/", views.log_upload_detail, name="log_upload_detail"),

    # CSV出力
    path("export/csv/", views.log_export_csv, name="log_export_csv"),

    # ERRORログ一覧
    path("errors/", views.log_error_list, name="log_error_list"),
    path("<int:pk>/", views.log_detail, name="log_detail"),
    path("<int:pk>/delete/", views.log_delete, name="log_delete"),
    path("<int:pk>/edit/", views.log_edit, name="log_edit"),
]