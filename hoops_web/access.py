from functools import wraps

from flask import abort, current_app, g, redirect, request, session, url_for
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from hoops_season.enums import Role
from hoops_season.season_store import SeasonStore
from hoops_season.user import User


class Access:
    def __init__(self, google_client_id: str | None, admin_emails: str | None, store: SeasonStore):
        self.google_client_id = google_client_id
        self.admin_emails = {email.strip().lower() for email in (admin_emails or "").split(",") if email.strip()}
        self.store = store
        self.is_open = not google_client_id and not store.is_postgres

    @property
    def user(self) -> User | None:
        if "user" not in g:
            signed_in = self.google_client_id and "email" in session
            g.user = next((user for user in self.get_users() if user.email == session["email"]), None) if signed_in else None
        return g.user

    def get_users(self) -> list[User]:
        users = self.store.get_users()
        for user in users:
            if user.email in self.admin_emails:
                user.roles.add(Role.DEVELOPER)
        return users

    @property
    def is_admin(self) -> bool:
        return self.is_open or bool(self.user and self.user.is_admin)

    def sign_in(self, credential: str) -> bool:
        if not self.google_client_id:
            return False
        try:
            person = id_token.verify_oauth2_token(credential, Request(), self.google_client_id)
        except ValueError:
            return False
        email = person.get("email", "").lower()
        if not email or not person.get("email_verified"):
            return False
        self.store.add_user(email, person.get("name") or email)
        session["email"], session.permanent = email, True
        return True

    def sign_out(self) -> None:
        session.pop("email", None)


def admin_only(view):
    @wraps(view)
    def check(*args, **values):
        access = current_app.extensions["access"]
        if access.is_admin:
            return view(*args, **values)
        if request.method == "GET" and not access.user:
            return redirect(url_for("sign_in", next=request.path))
        abort(403)
    return check


def refuse_other_sites() -> None:
    origin = request.headers.get("Origin")
    if request.method == "POST" and origin and origin.partition("://")[2] != request.host:
        abort(403)
