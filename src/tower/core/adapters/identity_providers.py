"""OAuth 2 / OpenID Connect sign-in providers over httpx.

Minimal scopes: only what is needed to read a stable ID (never posts or messages).
A provider is enabled when its client credentials are configured."""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from tower.core.domain.auth import pkce_challenge
from tower.core.ports.identity import AuthorizationRequest, ExternalIdentity, ProviderError

if TYPE_CHECKING:
    import httpx

    from tower.core.config import Settings


@dataclass
class OAuthProvider:
    name: str
    client_id: str
    client_secret: str
    authorize_endpoint: str
    token_endpoint: str
    scope: str
    profile_endpoint: str | None
    subject_path: tuple[str, ...]
    name_path: tuple[str, ...] = ()
    pkce: bool = True
    basic_auth: bool = False
    form_post: bool = False
    extra_params: dict[str, str] = field(default_factory=dict)
    http: httpx.AsyncClient | None = None

    def authorize_url(self, request: AuthorizationRequest) -> str:
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": request.redirect_uri,
            "scope": self.scope,
            "state": request.state,
            **self.extra_params,
        }
        if self.pkce:
            params["code_challenge"] = pkce_challenge(request.code_verifier)
            params["code_challenge_method"] = "S256"
        if "openid" in self.scope.split():
            params["nonce"] = request.nonce
        return f"{self.authorize_endpoint}?{urlencode(params)}"

    def _secret(self) -> str:
        return self.client_secret

    async def _client(self) -> httpx.AsyncClient:
        if self.http is None:
            import httpx

            self.http = httpx.AsyncClient(timeout=10.0, follow_redirects=False)
        return self.http

    async def exchange(self, code: str, request: AuthorizationRequest) -> ExternalIdentity:
        client = await self._client()
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": request.redirect_uri,
        }
        if self.pkce:
            data["code_verifier"] = request.code_verifier
        auth: tuple[str | bytes, str | bytes] | None = None
        if self.basic_auth:
            auth = (self.client_id, self._secret())
        else:
            data["client_id"] = self.client_id
            data["client_secret"] = self._secret()
        try:
            headers = {"Accept": "application/json"}
            resp = (
                await client.post(self.token_endpoint, data=data, auth=auth, headers=headers)
                if auth is not None
                else await client.post(self.token_endpoint, data=data, headers=headers)
            )
            if resp.status_code != 200:
                raise ProviderError(f"token endpoint answered {resp.status_code}")
            token = resp.json()
            profile = await self._profile(client, token, request)
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(type(exc).__name__) from exc
        subject = _dig(profile, self.subject_path)
        if subject in (None, ""):
            raise ProviderError("profile without a subject")
        name = _dig(profile, self.name_path) if self.name_path else None
        return ExternalIdentity(
            self.name, str(subject), str(name)[:100] if isinstance(name, str) else None
        )

    async def _profile(
        self, client: httpx.AsyncClient, token: dict[str, Any], request: AuthorizationRequest
    ) -> dict[str, Any]:
        access = token.get("access_token")
        if not access or not self.profile_endpoint:
            raise ProviderError("no access token")
        resp = await client.get(
            self.profile_endpoint,
            headers={"Authorization": f"Bearer {access}", "Accept": "application/json"},
        )
        if resp.status_code != 200:
            raise ProviderError(f"profile endpoint answered {resp.status_code}")
        body: dict[str, Any] = resp.json()
        return body


class AppleProvider(OAuthProvider):
    """Sign in with Apple: the client secret is a short ES256 JWT; the profile is the ID
    token received directly from the token endpoint over TLS (OIDC Core 3.1.3.7: TLS
    authenticates the issuer, no JWKS fetch needed)."""

    team_id: str = ""
    key_id: str = ""
    private_key: str = ""

    def _secret(self) -> str:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

        now = int(time.time())
        header = {"alg": "ES256", "kid": self.key_id}
        claims = {
            "iss": self.team_id,
            "iat": now,
            "exp": now + 300,
            "aud": "https://appleid.apple.com",
            "sub": self.client_id,
        }
        signing_input = f"{_b64(json.dumps(header))}.{_b64(json.dumps(claims))}".encode()
        key = serialization.load_pem_private_key(self.private_key.encode(), password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise ProviderError("Apple key must be an EC key")
        der = key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der)
        sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return f"{signing_input.decode()}.{_b64(sig)}"

    async def _profile(
        self, client: httpx.AsyncClient, token: dict[str, Any], request: AuthorizationRequest
    ) -> dict[str, Any]:
        id_token = token.get("id_token")
        if not isinstance(id_token, str) or id_token.count(".") != 2:
            raise ProviderError("no ID token")
        payload = json.loads(_unb64(id_token.split(".")[1]))
        if payload.get("iss") != "https://appleid.apple.com" or payload.get("aud") != (
            self.client_id
        ):
            raise ProviderError("ID token issuer or audience mismatch")
        if payload.get("nonce") not in (None, request.nonce):
            raise ProviderError("ID token nonce mismatch")
        if int(payload.get("exp", 0)) < time.time():
            raise ProviderError("ID token expired")
        result: dict[str, Any] = payload
        return result


def _b64(data: str | bytes) -> str:
    raw = data.encode() if isinstance(data, str) else data
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _dig(body: dict[str, Any], path: tuple[str, ...]) -> Any:
    value: Any = body
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _secret(value: Any) -> str:
    return value.get_secret_value() if value is not None else ""


def build_providers(settings: Settings) -> dict[str, OAuthProvider]:
    """Providers whose credentials are configured."""
    found: dict[str, OAuthProvider] = {}
    if settings.auth_x_client_id and settings.auth_x_client_secret:
        found["x"] = OAuthProvider(
            name="x",
            client_id=settings.auth_x_client_id,
            client_secret=_secret(settings.auth_x_client_secret),
            authorize_endpoint="https://x.com/i/oauth2/authorize",
            token_endpoint="https://api.x.com/2/oauth2/token",  # noqa: S106 (URL, not a secret)
            scope="users.read tweet.read",
            profile_endpoint="https://api.x.com/2/users/me",
            subject_path=("data", "id"),
            name_path=("data", "username"),
            basic_auth=True,
        )
    if settings.auth_discord_client_id and settings.auth_discord_client_secret:
        found["discord"] = OAuthProvider(
            name="discord",
            client_id=settings.auth_discord_client_id,
            client_secret=_secret(settings.auth_discord_client_secret),
            authorize_endpoint="https://discord.com/oauth2/authorize",
            token_endpoint="https://discord.com/api/oauth2/token",  # noqa: S106 (URL, not a secret)
            scope="identify",
            profile_endpoint="https://discord.com/api/users/@me",
            subject_path=("id",),
            name_path=("global_name",),
        )
    if settings.auth_google_client_id and settings.auth_google_client_secret:
        found["google"] = OAuthProvider(
            name="google",
            client_id=settings.auth_google_client_id,
            client_secret=_secret(settings.auth_google_client_secret),
            authorize_endpoint="https://accounts.google.com/o/oauth2/v2/auth",
            token_endpoint="https://oauth2.googleapis.com/token",  # noqa: S106 (URL, not a secret)
            scope="openid",
            profile_endpoint="https://openidconnect.googleapis.com/v1/userinfo",
            subject_path=("sub",),
        )
    if settings.auth_github_client_id and settings.auth_github_client_secret:
        found["github"] = OAuthProvider(
            name="github",
            client_id=settings.auth_github_client_id,
            client_secret=_secret(settings.auth_github_client_secret),
            authorize_endpoint="https://github.com/login/oauth/authorize",
            token_endpoint="https://github.com/login/oauth/access_token",  # noqa: S106 (URL, not a secret)
            scope="",
            profile_endpoint="https://api.github.com/user",
            subject_path=("id",),
            name_path=("login",),
        )
    if (
        settings.auth_apple_client_id
        and settings.auth_apple_team_id
        and settings.auth_apple_key_id
        and settings.auth_apple_private_key
    ):
        apple = AppleProvider(
            name="apple",
            client_id=settings.auth_apple_client_id,
            client_secret="",
            authorize_endpoint="https://appleid.apple.com/auth/authorize",
            token_endpoint="https://appleid.apple.com/auth/token",  # noqa: S106 (URL, not a secret)
            scope="openid",
            profile_endpoint=None,
            subject_path=("sub",),
            form_post=True,
            extra_params={"response_mode": "form_post"},
        )
        apple.team_id = settings.auth_apple_team_id
        apple.key_id = settings.auth_apple_key_id
        apple.private_key = _secret(settings.auth_apple_private_key)
        found["apple"] = apple
    return found
