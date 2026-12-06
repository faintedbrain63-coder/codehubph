import base64
import hashlib
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import BACKEND_SESSION_KEY
from django.core import mail
from django.test import Client, SimpleTestCase, override_settings
from django.urls import reverse

from accounts import google_oauth
from accounts.email_security import deliver_auth_emails
from accounts.google_views import ATTEMPT_KEY, GOOGLE_BACKEND, SIGNUP_KEY
from accounts.models import AuthEmailJob, GoogleIdentity, User
from core.legal import CURRENT_VERSIONS
from core.testing import BaseTestCase, PASSWORD


class GoogleFlowTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.enterContext(override_settings(GOOGLE_OAUTH_CLIENT_ID="example-client", GOOGLE_OAUTH_CLIENT_SECRET="secret"))
        self.exchange = self.enterContext(patch("accounts.google_oauth.exchange_identity"))
        self.exchange.return_value = google_oauth.GoogleAccount("google-subject", "customer@gmail.com", "Ari", "Mendoza", True)

    def begin(self, **data):
        response = self.client.post(reverse("accounts:google_start"), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(urlsplit(response.url).hostname, "accounts.google.com")
        return parse_qs(urlsplit(response.url).query)["state"][0]

    def callback(self, state, **extra):
        return self.client.get(reverse("accounts:google_callback"), {"state": state, "code": "example-code", **extra})

    def consent(self, **overrides):
        return self.client.post(reverse("accounts:google_signup"), {
            "accept_privacy": "on", "accept_license": "on",
            "privacy_version": CURRENT_VERSIONS["privacy"], "license_version": CURRENT_VERSIONS["license"], **overrides,
        })

    def test_signup_requires_current_agreements_and_keeps_a_safe_next_destination(self):
        destination = reverse("capstone:request_new")
        response = self.callback(self.begin(next=destination))
        self.assertRedirects(response, reverse("accounts:google_signup"))
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertFalse(User.objects.exists())

        self.assertEqual(self.consent(accept_privacy="").status_code, 200)
        self.assertEqual(self.consent(license_version="stale").status_code, 200)
        self.assertFalse(User.objects.exists())

        self.assertRedirects(self.consent(), destination)
        user = User.objects.get()
        self.assertEqual(user.email, "customer@gmail.com")
        self.assertEqual(user.google_identity.subject, "google-subject")
        self.assertTrue(user.is_active)
        self.assertFalse(user.has_usable_password())
        self.assertIsNotNone(user.email_verified_at)
        self.assertEqual(user.privacy_policy_version, CURRENT_VERSIONS["privacy"])
        self.assertEqual(user.license_agreement_version, CURRENT_VERSIONS["license"])
        self.assertEqual(self.client.session[BACKEND_SESSION_KEY], GOOGLE_BACKEND)
        self.assertNotIn(SIGNUP_KEY, self.client.session)
        self.assertFalse(AuthEmailJob.objects.exists())

        self.client.logout()
        self.exchange.return_value = google_oauth.GoogleAccount("google-subject", "renamed@gmail.com", "Ari", "", True)
        self.assertRedirects(self.callback(self.begin(next="//external.example")), reverse("accounts:dashboard"))
        self.assertEqual(User.objects.get().email, "customer@gmail.com")

    def test_existing_account_requires_explicit_connection_with_password(self):
        user = self.make_user(email="customer@gmail.com")
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:login"))
        self.assertFalse(GoogleIdentity.objects.exists())
        self.assertNotIn("_auth_user_id", self.client.session)

        self.client.force_login(user)
        response = self.client.post(reverse("accounts:google_start"), {"action": "connect", "current_password": "wrong"})
        self.assertTrue(response.url.endswith("#google-sign-in"))
        self.assertNotIn(ATTEMPT_KEY, self.client.session)
        state = self.begin(action="connect", current_password=PASSWORD)
        self.callback(state)
        self.assertEqual(user.google_identity.subject, "google-subject")
        self.client.logout()
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:dashboard"))
        self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))

    def test_connection_requires_same_signed_in_user_and_matching_address(self):
        owner = self.make_user(email="owner@gmail.com")
        self.client.force_login(owner)
        self.callback(self.begin(action="connect", current_password=PASSWORD))
        self.assertFalse(GoogleIdentity.objects.exists())

        state = self.begin(action="connect", current_password=PASSWORD)
        self.client.logout()
        self.assertRedirects(self.callback(state), reverse("accounts:login"))
        self.assertFalse(GoogleIdentity.objects.exists())

    def test_third_party_mailbox_uses_existing_verification_queue_before_sign_in(self):
        self.exchange.return_value = google_oauth.GoogleAccount("google-subject", "customer@example.com", "Ari", "", False)
        self.callback(self.begin())
        self.assertRedirects(self.consent(), reverse("accounts:verification_sent"))
        user = User.objects.get()
        self.assertFalse(user.is_active)
        self.assertIsNone(user.email_verified_at)
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

        self.client.post(reverse("accounts:resend_verification"), {"email": user.email})
        self.assertEqual(AuthEmailJob.objects.count(), 2)
        deliver_auth_emails(limit=1)
        link = next(line for line in mail.outbox[0].body.splitlines() if "/account/verify-email/" in line)
        self.assertRedirects(self.client.post(urlsplit(link).path), reverse("accounts:login"))
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:dashboard"))

    def test_rejects_missing_wrong_expired_or_replayed_state_before_exchanging_code(self):
        self.assertRedirects(self.callback("unsolicited"), reverse("accounts:login"))
        self.begin()
        self.assertRedirects(self.callback("invalid"), reverse("accounts:login"))
        state = self.begin()
        with patch("accounts.google_views.time.time", return_value=time.time() + google_oauth.FLOW_TIMEOUT + 1):
            self.assertRedirects(self.callback(state), reverse("accounts:login"))
        self.exchange.assert_not_called()
        state = self.begin()
        self.callback(state)
        self.assertRedirects(self.callback(state), reverse("accounts:login"))
        self.exchange.assert_called_once()

    def test_staff_and_disabled_users_cannot_sign_in_with_google(self):
        user = self.make_user(email="customer@gmail.com", staff=True)
        GoogleIdentity.objects.create(user=user, subject="google-subject")
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:login"))
        user.is_staff = False
        user.is_active = False
        user.save()
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_google_session_loses_access_when_user_becomes_staff(self):
        user = self.make_user(email="customer@gmail.com")
        GoogleIdentity.objects.create(user=user, subject="google-subject")
        self.assertRedirects(self.callback(self.begin()), reverse("accounts:dashboard"))
        User.objects.filter(pk=user.pk).update(is_staff=True)
        self.assertEqual(self.client.get(reverse("accounts:dashboard")).status_code, 302)

    def test_feature_requires_configuration_and_start_requires_csrf(self):
        start = reverse("accounts:google_start")
        self.assertContains(self.client.get(reverse("accounts:register")), "Sign in with Google")
        self.assertEqual(Client(enforce_csrf_checks=True).post(start).status_code, 403)
        with override_settings(GOOGLE_OAUTH_CLIENT_SECRET=""):
            self.assertNotContains(self.client.get(reverse("accounts:login")), "Sign in with Google")
            self.assertEqual(self.client.post(start).status_code, 404)

    @patch("accounts.google_oauth.id_token", None)
    def test_missing_google_sdk_keeps_email_account_pages_available(self):
        for name in ("accounts:login", "accounts:register"):
            self.assertNotContains(self.client.get(reverse(name)), "Sign in with Google")
        self.assertEqual(self.client.post(reverse("accounts:google_start")).status_code, 404)

    @patch("accounts.views.static", side_effect=ValueError("Missing staticfiles manifest entry"))
    def test_old_manifest_keeps_login_and_registration_available(self, _static):
        for name in ("accounts:login", "accounts:register"):
            response = self.client.get(reverse(name))
            self.assertContains(response, "Sign in with Google")
            self.assertNotContains(response, "google-sign-in.png")


@override_settings(
    SITE_URL="https://codehubph.tech", GOOGLE_OAUTH_CLIENT_ID="example-client", GOOGLE_OAUTH_CLIENT_SECRET="secret",
)
class GoogleProtocolTests(SimpleTestCase):
    def test_authorization_request_uses_canonical_callback_state_nonce_and_pkce(self):
        attempt, url = google_oauth.authorization_request()
        query = parse_qs(urlsplit(url).query)
        challenge = hashlib.sha256(attempt["verifier"].encode()).digest()
        self.assertEqual(query["code_challenge"], [base64.urlsafe_b64encode(challenge).decode().rstrip("=")])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["state"], [attempt["state"]])
        self.assertEqual(query["nonce"], [attempt["nonce"]])
        self.assertEqual(query["redirect_uri"], ["https://codehubph.tech/account/google/callback/"])
        self.assertNotIn("client_secret", query)

    @patch("accounts.google_oauth.id_token.verify_oauth2_token")
    @patch("accounts.google_oauth.requests.Session")
    def test_exchange_requires_verified_email_and_matching_nonce_and_client(self, session, verify):
        client = session.return_value.__enter__.return_value
        client.post.return_value.json.return_value = {"id_token": "token", "access_token": "discard"}
        attempt = {"nonce": "expected", "verifier": "private-verifier"}
        claims = {"sub": "google-subject", "nonce": "expected", "email": "customer@example.com", "email_verified": True}
        verify.return_value = claims
        account = google_oauth.exchange_identity("code", attempt)
        self.assertFalse(account.authoritative_email)
        self.assertEqual(verify.call_args.kwargs["audience"], "example-client")
        self.assertEqual(client.post.call_args.kwargs["data"]["code_verifier"], "private-verifier")
        self.assertEqual(client.post.call_args.args[0], google_oauth.TOKEN_URL)
        self.assertFalse(client.post.call_args.kwargs["allow_redirects"])
        for invalid in ({"nonce": "another"}, {"email_verified": False}, {"azp": "other-client"}):
            with self.subTest(invalid=invalid), self.assertRaises(google_oauth.GoogleSignInError):
                verify.return_value = {**claims, **invalid}
                google_oauth.exchange_identity("code", attempt)
