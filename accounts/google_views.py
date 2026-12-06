import time
from dataclasses import asdict
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from accounts import google_oauth
from accounts.backends import GoogleBackend
from accounts.email_security import allow_auth_email, queue_auth_email
from accounts.forms import RegistrationConsentForm
from accounts.models import AuthEmailJob, GoogleIdentity, User
from orders.views import resume_purchase

ATTEMPT_KEY = "google_oauth_attempt"
SIGNUP_KEY = "google_oauth_signup"
GOOGLE_BACKEND = "accounts.backends.GoogleBackend"


def _enabled():
    if not google_oauth.is_enabled():
        raise Http404


def _fresh(data):
    return data and 0 <= time.time() - data["started"] <= google_oauth.FLOW_TIMEOUT


def _login_page(next_url):
    url = reverse("accounts:login")
    return redirect(f"{url}?{urlencode({'next': next_url})}" if next_url else url)


def _sign_in(request, user, next_url):
    login(request, user, backend=GOOGLE_BACKEND)
    messages.success(request, f"Welcome back, {user.display_name}.")
    return resume_purchase(request) or redirect(next_url or settings.LOGIN_REDIRECT_URL)


def _settings_page():
    return redirect(reverse("accounts:settings") + "#google-sign-in")


def _hide_callback_referrer(view):
    @wraps(view)
    def wrapped(request):
        response = view(request)
        response["Referrer-Policy"] = "no-referrer"
        return response

    return wrapped


@never_cache
@require_POST
@sensitive_post_parameters("current_password")
def start(request):
    _enabled()
    link_user_id = None
    if request.POST.get("action") == "connect":
        if not request.user.is_authenticated:
            return _login_page(reverse("accounts:settings"))
        if not GoogleBackend().user_can_authenticate(request.user):
            raise PermissionDenied
        if GoogleIdentity.objects.filter(user=request.user).exists():
            return _settings_page()
        confirmed = authenticate(
            request, email=request.user.email, password=request.POST.get("current_password", ""),
        )
        if confirmed is None or confirmed.pk != request.user.pk:
            messages.error(request, "Enter your current password to connect Google.")
            return _settings_page()
        link_user_id = confirmed.pk
    elif request.user.is_authenticated:
        return redirect("accounts:dashboard")

    next_url = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()):
        next_url = ""
    try:
        attempt, url = google_oauth.authorization_request()
    except ImproperlyConfigured:
        messages.error(request, "Google sign-in is unavailable. Try again later.")
        return _settings_page() if link_user_id else _login_page(next_url)

    request.session.pop(SIGNUP_KEY, None)
    request.session[ATTEMPT_KEY] = {
        **attempt, "started": time.time(), "next": next_url, "link_user_id": link_user_id,
    }
    return redirect(url)


@never_cache
@require_GET
@_hide_callback_referrer
@sensitive_variables()
def callback(request):
    _enabled()
    attempt = request.session.pop(ATTEMPT_KEY, None)
    if not _fresh(attempt) or not constant_time_compare(attempt["state"], request.GET.get("state", "")):
        messages.error(request, "This Google sign-in request expired. Please start again.")
        return _login_page("")

    link_user_id, next_url = attempt["link_user_id"], attempt["next"]
    if link_user_id and request.user.pk != link_user_id:
        raise PermissionDenied
    if not link_user_id and request.user.is_authenticated:
        return redirect("accounts:dashboard")
    code = request.GET.get("code", "")
    if request.GET.get("error") or not 1 <= len(code) <= 2048:
        messages.info(request, "Google sign-in was cancelled or could not be completed.")
        return _settings_page() if link_user_id else _login_page(next_url)
    try:
        account = google_oauth.exchange_identity(code, attempt)
    except (google_oauth.GoogleSignInError, ImproperlyConfigured):
        messages.error(request, "Google sign-in could not be completed. Please try again.")
        return _settings_page() if link_user_id else _login_page(next_url)

    if link_user_id:
        return _connect(request, account)

    identity = GoogleIdentity.objects.select_related("user").filter(subject=account.subject).first()
    if identity:
        if GoogleBackend().user_can_authenticate(identity.user):
            return _sign_in(request, identity.user, next_url)
        messages.info(request, "Google sign-in is unavailable for this account. If you just registered, check your email.")
        return _login_page(next_url)
    if User.objects.filter(email__iexact=account.email).exists():
        return _existing_account(request, next_url)

    request.session[SIGNUP_KEY] = {"account": asdict(account), "next": next_url, "started": time.time()}
    return redirect("accounts:google_signup")


def _connect(request, account):
    try:
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=request.user.pk)
            if not GoogleBackend().user_can_authenticate(user):
                raise PermissionDenied
            if user.email != account.email:
                messages.error(request, "Choose the Google account with the same email address as your profile.")
                return _settings_page()
            GoogleIdentity.objects.create(user=user, subject=account.subject)
    except IntegrityError:
        messages.error(request, "That Google account is already connected.")
    else:
        messages.success(request, "Google is connected. You can use it the next time you sign in.")
    return _settings_page()


def _existing_account(request, next_url):
    messages.info(request, "Sign in with your password, then connect Google from Account settings.")
    return _login_page(next_url)


@never_cache
@require_http_methods(["GET", "POST"])
def signup(request):
    _enabled()
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    pending = request.session.get(SIGNUP_KEY)
    if not _fresh(pending):
        request.session.pop(SIGNUP_KEY, None)
        messages.info(request, "Please continue with Google again to finish signing up.")
        return _login_page("")

    account = google_oauth.GoogleAccount(**pending["account"])
    form = RegistrationConsentForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if not account.authoritative_email and not allow_auth_email(request, account.email, "verify"):
                    form.add_error(None, "Too many requests. Please wait 15 minutes before trying again.")
                else:
                    user = User(
                        email=account.email, first_name=account.first_name, last_name=account.last_name,
                        is_active=account.authoritative_email, email_verification_required=True,
                        email_verified_at=timezone.now() if account.authoritative_email else None,
                    )
                    user.set_unusable_password()
                    form.record_consent(user)
                    user.save()
                    GoogleIdentity.objects.create(user=user, subject=account.subject)
                    if not user.is_active:
                        queue_auth_email(user, AuthEmailJob.Purpose.VERIFY)
        except IntegrityError:
            request.session.pop(SIGNUP_KEY, None)
            return _existing_account(request, pending["next"])
        if not form.errors:
            request.session.pop(SIGNUP_KEY, None)
            if user.is_active:
                return _sign_in(request, user, pending["next"])
            if pending["next"]:
                request.session["verified_signup_next"] = pending["next"]
            return redirect("accounts:verification_sent")
    return render(request, "accounts/google_signup.html", {"form": form, "email": account.email})
