"""Single-user authentication for the loopback server."""
import getpass
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import uuid

from api.auth import AuthRejected, SupabaseAuthService


class LocalSettings:
    allowed_origins = ("http://127.0.0.1:5174", "http://localhost:5174")
    access_cookie = "medtek_offline"
    refresh_cookie = "medtek_offline_refresh"
    cookie_secure = False  # loopback HTTP only
    refresh_max_age = 28800


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                          n=2**17, r=8, p=1, maxmem=256 * 1024**2).hex()


def provision(home, reset):
    account = home / "account.json"
    initial = home / "initial-password"
    if account.exists() and not reset:
        return
    if reset:
        password = getpass.getpass("New local password (15+ characters): ")
        if not 15 <= len(password) <= 256 or password != getpass.getpass("Confirm password: "):
            raise SystemExit("Invalid password length or mismatch")
    else:
        password = secrets.token_urlsafe(24)
        with initial.open("x") as out:
            out.write(password + "\n")
    salt = secrets.token_hex(16)
    record = dict(salt=salt, digest=derive(password, salt), id=str(uuid.uuid4()))
    temporary = home / ("account-" + secrets.token_hex(12))
    with temporary.open("x") as out:
        json.dump(record, out)
    os.replace(temporary, account)
    if reset:
        initial.unlink(missing_ok=True)


class LocalAuth:
    settings = LocalSettings()
    user_from_claims = staticmethod(SupabaseAuthService.user_from_claims)

    def __init__(self, home):
        self.account = json.loads((home / "account.json").read_text())
        self.claims = {"sub": self.account["id"], "email": "owner@medtek.local"}
        self.lock = threading.Lock()
        self.sessions = {}
        self.attempts = []

    def is_approved_user_id(self, user_id):
        return user_id == self.claims["sub"]

    def login(self, email, password):
        with self.lock:
            now = time.monotonic()
            self.attempts = [t for t in self.attempts if t > now - 60]
            if len(self.attempts) >= 5:
                raise AuthRejected(429, "Wait one minute before trying again.")
            self.attempts.append(now)
            if len(password) > 256 or not hmac.compare_digest(
                derive(password, self.account["salt"]), self.account["digest"]
            ) or email.casefold() != self.claims["email"]:
                raise AuthRejected()
            self.attempts.clear()
            token = secrets.token_urlsafe(32)
            self.sessions = {key: expiry for key, expiry in self.sessions.items() if expiry > now}
            self.sessions[token] = now + self.settings.refresh_max_age
            return dict(user=self.user_from_claims(self.claims), access_token=token,
                        refresh_token="", expires_in=self.settings.refresh_max_age)

    def verify_access(self, token):
        with self.lock:
            if self.sessions.get(token, 0) <= time.monotonic():
                raise AuthRejected()
            return self.claims

    def logout(self, access_token):
        with self.lock:
            self.sessions.pop(access_token, None)

    def request_password_recovery(self, email):
        raise AuthRejected(403, "Reset your local password from the WSL launcher.")

    def complete_password_recovery(self, access_token, password):
        raise AuthRejected(403, "Use the local password reset command.")
