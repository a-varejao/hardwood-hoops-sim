import hmac
from functools import wraps

from flask import abort, current_app, redirect, request, session, url_for
from google.auth.transport.requests import Request
from google.oauth2 import id_token


class Access:
    def __init__(self, google_client_id: str | None, admin_emails: str | None, cookie_secret: str, is_hosted: bool):
        self.google_client_id = google_client_id
        self.admin_emails = {email.strip().lower() for email in (admin_emails or "").split(",") if email.strip()}
        self.secret_key = cookie_secret.encode()
        self.is_open = not google_client_id and not is_hosted

    @property
    def is_commissioner(self) -> bool:
        return self.is_open or bool(self.google_client_id and session.get("email") in self.admin_emails)

    def sign_in(self, credential: str) -> bool:
        if not self.google_client_id:
            return False
        try:
            person = id_token.verify_oauth2_token(credential, Request(), self.google_client_id)
        except ValueError:
            return False
        email = person.get("email", "").lower()
        if not person.get("email_verified") or email not in self.admin_emails:
            return False
        session["email"], session.permanent = email, True
        return True

    def sign_out(self) -> None:
        session.pop("email", None)


def commissioner_only(view):
    @wraps(view)
    def check(*args, **values):
        if current_app.extensions["access"].is_commissioner:
            return view(*args, **values)
        return redirect(url_for("commissioner")) if request.method == "GET" else abort(403)
    return check


def refuse_other_sites() -> None:
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and origin.partition("://")[2] != request.host:
        abort(403)
