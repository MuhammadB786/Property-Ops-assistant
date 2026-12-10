"""How the MCP server logs in to Supabase: as a real staff login.

The server never uses the secret key. It signs in with the publishable key
and one staff login's email and password from .env, exactly like a person
would in the web app. Every query then runs as that person, so row-level
security (phase 1) decides what Claude can see: a staff login at Riverside
gets Riverside's documents and the company-wide ones, never manager-only or
another property's files.

    MCP_LOGIN_EMAIL=admin@example.com
    MCP_LOGIN_PASSWORD=...        (optional for the @example.com demo logins:
                                   DEMO_USER_PASSWORD is used when this is empty)

Supabase logins expire after an hour. Before each tool call the server
checks the session, refreshes it, and signs in again if refreshing fails,
so Claude Desktop can stay open all day.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from supabase import Client, create_client

log = logging.getLogger("property-ops")

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")


class SetupError(RuntimeError):
    """A missing or wrong setting. The message says how to fix it."""


def setting(name: str) -> str:
    return os.environ.get(name, "").strip()


class StaffLogin:
    def __init__(self) -> None:
        self.url = setting("SUPABASE_URL")
        self.key = setting("SUPABASE_PUBLISHABLE_KEY")
        self.email = setting("MCP_LOGIN_EMAIL")
        self.password = setting("MCP_LOGIN_PASSWORD")
        if not self.password and self.email.endswith("@example.com"):
            self.password = setting("DEMO_USER_PASSWORD")
        missing = [n for n, v in [
            ("SUPABASE_URL", self.url),
            ("SUPABASE_PUBLISHABLE_KEY", self.key),
            ("MCP_LOGIN_EMAIL", self.email),
            ("MCP_LOGIN_PASSWORD", self.password),
        ] if not v]
        if missing:
            raise SetupError(
                f"Missing in .env: {', '.join(missing)}. See docs/mcp.md, step 1. "
                f"(.env is read from {REPO_ROOT / '.env'})"
            )
        self._client: Client | None = None
        self._lock = threading.Lock()
        self.role: str | None = None

    def client(self) -> Client:
        """A Supabase client logged in as the staff login, refreshed if needed."""
        with self._lock:
            if self._client is None:
                self._sign_in()
                return self._client
            session = self._client.auth.get_session()  # refreshes when expired
            if session is None or (session.expires_at or 0) < time.time() + 60:
                try:
                    self._client.auth.refresh_session()
                except Exception:  # refresh token gone: start over
                    log.info("Session refresh failed; signing in again")
                    self._sign_in()
            return self._client

    def access_token(self) -> str:
        """The login's current access token (refreshed if needed). The embed
        edge function accepts it, so the server needs no secret key."""
        session = self.client().auth.get_session()
        if session is None:
            raise SetupError(f"Lost the Supabase login for {self.email}. Restart Claude Desktop.")
        return session.access_token

    def _sign_in(self) -> None:
        client = create_client(self.url, self.key)
        try:
            client.auth.sign_in_with_password({"email": self.email, "password": self.password})
        except Exception as exc:
            raise SetupError(
                f"Supabase login failed for {self.email}: {exc}. Check MCP_LOGIN_EMAIL and the "
                "password in .env."
            ) from exc
        profile = (
            client.table("profiles").select("role, is_active").eq("email", self.email).limit(1).execute().data
        )
        if not profile or not profile[0]["is_active"]:
            raise SetupError(
                f"{self.email} logged in but is not an active staff login, so it can read nothing. "
                "An admin must set is_active (scripts/seed_users.py does this for the demo logins)."
            )
        self.role = profile[0]["role"]
        self._client = client
        log.info("Logged in to Supabase as %s (%s)", self.email, self.role)
