from django.contrib import admin
from django.urls import path, include, reverse_lazy
from django.contrib.auth import views as auth_views
from logs import views

urlpatterns = [
    # 独自の管理者専用ユーザー管理
    path("admin/users/", views.admin_user_list, name="admin_user_list"),
    path("admin/users/<int:pk>/delete/", views.admin_user_delete, name="admin_user_delete"),
    path("admin/users/<int:pk>/set-password/", views.admin_user_set_password, name="admin_user_set_password"),

    # Django標準管理画面
    path('admin/', admin.site.urls),

    # ログイン・ログアウト
    path(
        'accounts/login/',
        auth_views.LoginView.as_view(
            template_name='registration/login.html'
        ),
        name='login'
    ),
    path(
        'accounts/logout/',
        auth_views.LogoutView.as_view(),
        name='logout'
    ),

    # パスワード変更
    path(
        'accounts/password_change/',
        auth_views.PasswordChangeView.as_view(
            template_name='registration/password_change.html',
            success_url=reverse_lazy('password_change_done')
        ),
        name='password_change'
    ),
    path(
        'accounts/password_change/done/',
        auth_views.PasswordChangeDoneView.as_view(
            template_name='registration/password_change_done.html'
        ),
        name='password_change_done'
    ),

    path('logs/', include('logs.urls')),
]