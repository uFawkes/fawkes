"""Sign in to Backstage through Dex's local test login, the way a person does, without a browser (#3418).

Backstage signs people in with its oidc provider against Argo CD's Dex (#3790, platform/apps/backstage/
backstage-application.yaml). /api/auth/oidc/start sets a nonce cookie and sends the browser to Dex, which shows its
connectors, then the local login form; posting it sends the browser to /api/auth/oidc/handler/frame. That page
carries the sign-in result for the app window (plugin-auth-node's sendWebMessageResponse: the JSON, URI-encoded, in
`decodeURIComponent('...')`) and sets the refresh cookie. The sign-in resolver (preferredUsernameMatchingUserEntityName)
needs a User entity for the person: without one the result is an error and Backstage has refused them.
/api/auth/oidc/refresh then says who the cookie belongs to. requests follows the same redirects and keeps the cookies.
"""

from __future__ import annotations

import base64
import json
import re
from urllib.parse import unquote, urljoin

import requests
from argocd_dex import TIMEOUT, SignInError, _parse

__all__ = ["ENV", "SignInError", "issuer", "sign_in", "user"]

# auth.environment in platform/apps/backstage/backstage-application.yaml; Backstage needs it on every auth call.
ENV = "production"
_RESULT = re.compile(r"decodeURIComponent\('([^']*)'\)")


def _result(html: str) -> dict | None:
    """The sign-in result a /handler/frame page carries, or None for any other page."""
    match = _RESULT.search(html)
    if match is None:
        return None
    data = json.loads(unquote(match.group(1)))
    return data if data.get("type") == "authorization_response" else None


def sign_in(base_url: str, login: str, password: str, session: requests.Session | None = None) -> requests.Session:
    """A session signed in to Backstage at base_url as the Dex local user login (an email address)."""
    s = session or requests.Session()
    base = base_url.rstrip("/")
    r = s.get(f"{base}/api/auth/oidc/start", params={"env": ENV}, timeout=TIMEOUT)
    r.raise_for_status()
    page = _parse(r.text)
    form = page.password_form()
    if form is None:
        local = next((href for href in page.links if "/auth/local" in href), None)
        if local is None:
            raise SignInError(f"Dex at {r.url} offers no local login, so the test users are not configured")
        r = s.get(urljoin(r.url, local), timeout=TIMEOUT)
        r.raise_for_status()
        form = _parse(r.text).password_form()
    if form is None:
        raise SignInError(f"no login form at {r.url}")
    r = s.post(urljoin(r.url, form.action or r.url), data={"login": login, "password": password}, timeout=TIMEOUT)
    r.raise_for_status()
    result = _result(r.text)
    if result is None:
        raise SignInError(f"Dex refused the password for {login}")
    if "error" in result:
        raise SignInError(f"Backstage refused {login}: {result['error'].get('message', result['error'])}")
    return s


def user(session: requests.Session, base_url: str) -> dict:
    """Who Backstage says the session's cookie belongs to: profile, providerInfo and backstageIdentity."""
    r = session.get(
        f"{base_url.rstrip('/')}/api/auth/oidc/refresh",
        params={"env": ENV},
        headers={"X-Requested-With": "XMLHttpRequest"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def issuer(info: dict) -> str:
    """The iss claim of the ID token Backstage got for the session: Dex's, for a sign-in through Dex.

    Read without checking the signature; Backstage checked it. Nothing else of the token is kept or printed.
    """
    token = (info.get("providerInfo") or {}).get("idToken") or ""
    parts = token.split(".")
    if len(parts) != 3:
        return ""
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    return json.loads(base64.urlsafe_b64decode(payload)).get("iss", "")
