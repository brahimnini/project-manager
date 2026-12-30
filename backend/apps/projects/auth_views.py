from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.views import LoginView, PasswordChangeView, PasswordResetConfirmView, PasswordResetView
from django.shortcuts import redirect

from .models import ApplicationSetting
from .audit import record_audit


class PlatformLoginView(LoginView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["platform_name"] = ApplicationSetting.current().platform_name
        return context


class PlatformPasswordChangeView(PasswordChangeView):
    login_url = "/login/"

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("/password-reset/")
        return super().dispatch(request, *args, **kwargs)


class AccountActivationView(PasswordResetConfirmView):
    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.user
        user.is_active = True
        user.save(update_fields=["is_active"])
        record_audit(user, "ACCOUNT_ACTIVATED", user)
        return response


class PlatformPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        # Django's default form excludes accounts with an unusable password.
        # Platform-created accounts may be active while waiting for their first
        # password, so they must still be able to request a reset link.
        User = get_user_model()
        email_field = User.get_email_field_name()
        return User._default_manager.filter(
            **{f"{email_field}__iexact": email, "is_active": True}
        )


class PlatformPasswordResetView(PasswordResetView):
    form_class = PlatformPasswordResetForm
    template_name = "registration/password_reset_form.html"
    email_template_name = "registration/password_reset_email.html"
    subject_template_name = "registration/password_reset_subject.txt"
    success_url = "/password-reset/done/"
