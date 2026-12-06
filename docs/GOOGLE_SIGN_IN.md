# Google sign-in

Create or select a **Web application** OAuth client in Google Cloud and add the authorized redirect URI
`https://codehubph.tech/account/google/callback/`. The callback uses the exact `SITE_URL` in the
deployment, including its scheme and host. For development, use a separate OAuth client and register
the localhost callback matching the local `SITE_URL`. Add test users to the consent screen if the
app is in testing mode. [Google OpenID Connect setup](https://developers.google.com/identity/openid-connect/openid-connect)

Set `GOOGLE_OAUTH_CLIENT_ID` and `GOOGLE_OAUTH_CLIENT_SECRET` in the private `.env`. Install the
updated requirements, apply the account migration, collect static assets, and restart the web process.
The sign-in and registration pages show the Google button once both settings are present.

```sh
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

If `migrate` reports `ModuleNotFoundError: No module named 'google'`, install the requirements
with the same virtual environment Python that Gunicorn uses, then rerun the migration.

Existing customers sign in with their password once and connect Google in **Account settings**.
New customers accept the current site agreements before an account is created. CodehubPh sends its
own verification link when Google does not host the email address. Continue running the
[account email worker](ACCOUNT_EMAIL.md) for those messages. Staff sign in through the existing
password flow.

The app stores Google's stable account identifier with the local account and requests only
`openid email profile`. It uses the authorization code flow with PKCE, state and nonce. Google
access tokens are discarded after sign-in.
