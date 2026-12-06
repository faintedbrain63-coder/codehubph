"""Google OpenID Connect authorization code flow for the web client."""

import base64
import hashlib
import logging
import secrets
from dataclasses import dataclass
from functools import partial
from urllib.parse import urlencode

import requests

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.debug import sensitive_variables

from accounts.email_security import email_link

try:
    from google.auth.exceptions import GoogleAuthError
    from google.auth.transport.requests import Request as GoogleRequest
    from google.oauth2 import id_token
except ImportError:
    id_token = None
    if settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET:
        logging.getLogger(__name__).error("Google sign-in is unavailable because google-auth could not load. Install requirements.txt.")

AUTHORIZATION_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
FLOW_TIMEOUT = 600


class GoogleSignInError(Exception):
    pass


@dataclass(frozen=True)
class GoogleAccount:
    subject: str
    email: str
    first_name: str
    last_name: str
    authoritative_email: bool


def is_enabled():
    return bool(id_token is not None and settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET)


def redirect_uri():
    return email_link(reverse("accounts:google_callback"))


def authorization_request():
    attempt = {
        "state": secrets.token_urlsafe(32),
        "nonce": secrets.token_urlsafe(32),
        "verifier": secrets.token_urlsafe(64),
    }
    challenge = hashlib.sha256(attempt["verifier"].encode("ascii")).digest()
    parameters = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": attempt["state"],
        "nonce": attempt["nonce"],
        "code_challenge": base64.urlsafe_b64encode(challenge).decode("ascii").rstrip("="),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return attempt, f"{AUTHORIZATION_URL}?{urlencode(parameters)}"


@sensitive_variables()
def exchange_identity(code, attempt):
    if id_token is None:
        raise GoogleSignInError
    try:
        with requests.Session() as client:
            response = client.post(TOKEN_URL, data={
                "code": code,
                "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
                "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
                "redirect_uri": redirect_uri(),
                "grant_type": "authorization_code",
                "code_verifier": attempt["verifier"],
            }, timeout=(3, 7), allow_redirects=False)
            response.raise_for_status()
            transport = partial(GoogleRequest(session=client), timeout=7)
            claims = id_token.verify_oauth2_token(
                response.json()["id_token"], transport, audience=settings.GOOGLE_OAUTH_CLIENT_ID,
            )
    except (requests.RequestException, GoogleAuthError, KeyError, TypeError, ValueError):
        raise GoogleSignInError from None

    if not isinstance(claims, dict):
        raise GoogleSignInError
    client_id = settings.GOOGLE_OAUTH_CLIENT_ID
    nonce, subject, email = claims.get("nonce"), claims.get("sub"), claims.get("email")
    if (
        claims.get("email_verified") is not True
        or claims.get("azp", client_id) != client_id
        or not isinstance(nonce, str) or not constant_time_compare(nonce, attempt["nonce"])
        or not isinstance(subject, str) or not 1 <= len(subject) <= 255
        or not isinstance(email, str) or len(email) > 254
    ):
        raise GoogleSignInError
    try:
        validate_email(email)
    except ValidationError:
        raise GoogleSignInError from None

    email = email.lower()
    hosted_domain = claims.get("hd")
    return GoogleAccount(
        subject=subject, email=email,
        first_name=_claim_name(claims.get("given_name")), last_name=_claim_name(claims.get("family_name")),
        authoritative_email=email.endswith("@gmail.com") or bool(isinstance(hosted_domain, str) and hosted_domain),
    )


def _claim_name(value):
    return value.strip()[:150] if isinstance(value, str) else ""
