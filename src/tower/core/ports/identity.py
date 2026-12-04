"""Sign-in providers and e-mail delivery (contracts only)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ExternalIdentity:
    provider: str
    subject: str
    """Stable ID at the provider (never a username)."""
    display_name: str | None = None


@dataclass(frozen=True, slots=True)
class AuthorizationRequest:
    state: str
    code_verifier: str
    nonce: str
    redirect_uri: str


class IdentityProvider(Protocol):
    name: str
    form_post: bool
    """The provider returns to the callback with a POST (Apple)."""

    def authorize_url(self, request: AuthorizationRequest) -> str: ...

    async def exchange(self, code: str, request: AuthorizationRequest) -> ExternalIdentity:
        """Exchange the code (PKCE where supported) and read the minimal profile."""
        ...


class ProviderError(Exception):
    """The provider refused the exchange or returned an unusable profile."""


class EmailSender(Protocol):
    async def send(self, to: str, subject: str, text: str) -> None: ...
