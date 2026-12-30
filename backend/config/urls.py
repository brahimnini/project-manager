from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LogoutView, PasswordChangeView, PasswordChangeDoneView, PasswordResetConfirmView
from apps.projects.auth_views import AccountActivationView, PlatformLoginView, PlatformPasswordChangeView, PlatformPasswordResetView
from django.views.generic import TemplateView
from django.urls import include, path
urlpatterns = [path("login/", PlatformLoginView.as_view(template_name="registration/login.html", next_page="/"), name="login"), path("logout/", LogoutView.as_view(next_page="/login/"), name="logout"), path("password-change/", PlatformPasswordChangeView.as_view(template_name="registration/password_change_form.html", success_url="/password-change/done/"), name="password-change"), path("password-change/done/", PasswordChangeDoneView.as_view(template_name="registration/password_change_done.html"), name="password-change-done"), path("password-reset/", PlatformPasswordResetView.as_view(), name="password-reset"), path("password-reset/done/", TemplateView.as_view(template_name="registration/password_reset_done.html"), name="password-reset-done"), path("password-reset/<uidb64>/<token>/", PasswordResetConfirmView.as_view(template_name="registration/password_reset_confirm.html", success_url="/password-reset/complete/"), name="password_reset_confirm"), path("password-reset/complete/", TemplateView.as_view(template_name="registration/password_reset_complete.html"), name="password-reset-complete"), path("activate/<uidb64>/<token>/", AccountActivationView.as_view(template_name="registration/password_reset_confirm.html", success_url="/activation-complete/"), name="activate-account"), path("activation-complete/", TemplateView.as_view(template_name="registration/password_reset_complete.html"), name="activation-complete"), path("admin/", admin.site.urls), path("", include("apps.projects.urls"))]


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
