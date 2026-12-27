"""tests/acceptance/member_journeys/backstage_dex.py against a fake Backstage and Dex on localhost (#3418).

The fake follows the real flow (plugin-auth-node 0.8.0's OAuth handlers): /api/auth/oidc/start sets the oidc-nonce
cookie and redirects to Dex, Dex lists its connectors, the local connector shows a login form, a right password
redirects to /api/auth/oidc/handler/frame. That page carries the result as URI-encoded JSON in
decodeURIComponent('...') and, for someone with a User entity, sets oidc-refresh-token. Someone without one gets an
error result, as the preferredUsernameMatchingUserEntityName resolver gives. /api/auth/oidc/refresh needs the
X-Requested-With header and the cookie.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

import pytest

JOURNEYS = Path(__file__).resolve().parents[1] / "acceptance" / "member_journeys"
sys.path.insert(0, str(JOURNEYS))
_spec = importlib.util.spec_from_file_location("backstage_dex", JOURNEYS / "backstage_dex.py")
assert _spec is not None and _spec.loader is not None
backstage_dex = importlib.util.module_from_spec(_spec)
sys.modules["backstage_dex"] = backstage_dex
_spec.loader.exec_module(backstage_dex)

DEVELOPER = "fawkes-test-developer@fawkes.test"
OUTSIDER = "fawkes-test-outsider@fawkes.test"
PASSWORDS = {DEVELOPER: "right", OUTSIDER: "right"}
USERS = {DEVELOPER: "user:default/fawkes-test-developer"}  # User entities in the catalog
# Dex's authorization codes and Backstage's refresh cookie, fixed per user, so no header echoes a request value.
CODES = {DEVELOPER: "code-developer", OUTSIDER: "code-outsider"}
WHO = {code: login for login, code in CODES.items()}
ISSUER = "https://argocd.example/api/dex"
NOT_IN_CATALOG = (
    "Failed to sign-in, unable to resolve user identity. Please verify that your catalog contains the expected "
    "User entities that would match your configured sign-in resolver."
)


def _id_token(email: str) -> str:
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    return f"{part({'alg': 'RS256'})}.{part({'iss': ISSUER, 'email': email})}.c2ln"


def _frame(data: dict) -> str:
    encoded = quote(json.dumps(data), safe="").replace("'", "%27")
    return f"<html><body><script>var authResponse = decodeURIComponent('{encoded}');</script></body></html>"


def _info(email: str) -> dict:
    return {
        "profile": {"email": email},
        "providerInfo": {"idToken": _id_token(email)},
        "backstageIdentity": {"identity": {"type": "user", "userEntityRef": USERS[email]}},
    }


class FakeBackstageAndDex(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def _send(self, code: int, body: str = "", headers: dict | None = None) -> None:
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body.encode())

    def _cookie(self, name: str) -> str:
        cookies = self.headers.get("Cookie", "").split("; ")
        return next((c.split("=", 1)[1] for c in cookies if c.startswith(f"{name}=")), "")

    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/api/auth/oidc/start":
            assert query["env"] == ["production"]
            nonce = "Path=/api/auth/oidc/handler"
            self._send(302, headers={"Location": "/api/dex/auth?state=n1", "Set-Cookie": f"oidc-nonce=n1; {nonce}"})
        elif url.path == "/api/dex/auth":
            self._send(
                200,
                '<a href="/api/dex/auth/github?state=n1">GitHub</a><a href="/api/dex/auth/local?state=n1">Email</a>',
            )
        elif url.path == "/api/dex/auth/local":
            form = '<form method="post" action="/api/dex/auth/local/login?state=n1">'
            self._send(200, form + '<input name="login"><input name="password" type="password"></form>')
        elif url.path == "/api/auth/oidc/handler/frame":
            who = WHO.get(query["code"][0], "")
            if self._cookie("oidc-nonce") != query["state"][0]:
                error = {"name": "NotAllowedError", "message": "Auth response is missing cookie nonce"}
                self._send(200, _frame({"type": "authorization_response", "error": error}))
            elif who not in USERS:
                error = {"name": "NotFoundError", "message": NOT_IN_CATALOG}
                self._send(200, _frame({"type": "authorization_response", "error": error}))
            else:
                cookie = f"oidc-refresh-token={CODES[who]}; Path=/api/auth/oidc"
                body = _frame({"type": "authorization_response", "response": _info(who)})
                self._send(200, body, {"Set-Cookie": cookie})
        elif url.path == "/api/auth/oidc/refresh":
            who = WHO.get(self._cookie("oidc-refresh-token"), "")
            if self.headers.get("X-Requested-With") != "XMLHttpRequest" or who not in USERS:
                self._send(401, json.dumps({"error": {"name": "AuthenticationError", "message": "Refresh failed"}}))
            else:
                self._send(200, json.dumps(_info(who)))
        else:
            self._send(404)

    def do_POST(self) -> None:
        form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        login = form.get("login", [""])[0]
        if login in CODES and PASSWORDS[login] == form.get("password", [""])[0]:
            self._send(303, headers={"Location": f"/api/auth/oidc/handler/frame?code={CODES[login]}&state=n1"})
        else:
            self._send(200, "<p>Invalid Email Address and password.</p>")


@pytest.fixture
def backstage():
    server = HTTPServer(("127.0.0.1", 0), FakeBackstageAndDex)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_a_developer_signs_in_through_dex_and_backstage_says_who(backstage: str) -> None:
    session = backstage_dex.sign_in(backstage, DEVELOPER, "right")
    info = backstage_dex.user(session, backstage)
    assert info["profile"]["email"] == DEVELOPER
    assert info["backstageIdentity"]["identity"]["userEntityRef"] == "user:default/fawkes-test-developer"
    assert backstage_dex.issuer(info) == ISSUER


def test_someone_without_a_user_entity_is_reported_as_refused(backstage: str) -> None:
    with pytest.raises(backstage_dex.SignInError, match="Backstage refused .*unable to resolve user identity"):
        backstage_dex.sign_in(backstage, OUTSIDER, "right")


def test_a_wrong_password_is_reported_as_dex_refusing_it(backstage: str) -> None:
    with pytest.raises(backstage_dex.SignInError, match="Dex refused the password"):
        backstage_dex.sign_in(backstage, DEVELOPER, "wrong")


def test_no_session_means_backstage_does_not_say_who(backstage: str) -> None:
    import requests

    with pytest.raises(requests.HTTPError):
        backstage_dex.user(requests.Session(), backstage)


def test_an_unsigned_or_missing_token_has_no_issuer() -> None:
    assert backstage_dex.issuer({}) == ""
    assert backstage_dex.issuer({"providerInfo": {"idToken": "not-a-jwt"}}) == ""
