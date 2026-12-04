"""WebAuthn ceremonies (security keys and passkeys) over the ``webauthn`` library,
imported lazily: gate loads it on the first ceremony, hangar only in the ops service."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from tower.core.domain import error_codes as ec
from tower.core.domain.errors import DomainError, Unauthenticated


@dataclass(frozen=True, slots=True)
class RelyingParty:
    rp_id: str
    name: str
    origins: tuple[str, ...]

    def check(self) -> None:
        if not self.rp_id or not self.origins:
            raise DomainError(
                "TOWER_WEBAUTHN_RP_ID and the web origins must be set",
                code=ec.AUTH_NOT_CONFIGURED,
            )


@dataclass(frozen=True, slots=True)
class NewCredential:
    credential_id: bytes
    public_key: bytes
    sign_count: int
    discoverable: bool


def registration_options(
    rp: RelyingParty,
    *,
    challenge: bytes,
    user_id: bytes,
    user_name: str,
    exclude: list[bytes],
    passkey: bool,
) -> dict[str, Any]:
    rp.check()
    import webauthn
    from webauthn.helpers.structs import (
        AuthenticatorSelectionCriteria,
        PublicKeyCredentialDescriptor,
        ResidentKeyRequirement,
        UserVerificationRequirement,
    )

    options = webauthn.generate_registration_options(
        rp_id=rp.rp_id,
        rp_name=rp.name,
        user_id=user_id,
        user_name=user_name,
        challenge=challenge,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=(
                ResidentKeyRequirement.REQUIRED if passkey else ResidentKeyRequirement.DISCOURAGED
            ),
            user_verification=UserVerificationRequirement.PREFERRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=c) for c in exclude],
    )
    result: dict[str, Any] = json.loads(webauthn.options_to_json(options))
    return result


def verify_registration(
    rp: RelyingParty, credential: dict[str, Any], *, challenge: bytes, passkey: bool
) -> NewCredential:
    rp.check()
    import webauthn

    try:
        verified = webauthn.verify_registration_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=rp.rp_id,
            expected_origin=list(rp.origins),
            require_user_verification=passkey,
        )
    except Exception as exc:  # the library raises several exception types
        raise Unauthenticated(
            "Security key registration rejected", code=ec.AUTH_FACTOR_REJECTED
        ) from exc
    return NewCredential(
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        discoverable=passkey,
    )


def authentication_options(
    rp: RelyingParty, *, challenge: bytes, allow: list[bytes], user_verification: bool
) -> dict[str, Any]:
    rp.check()
    import webauthn
    from webauthn.helpers.structs import (
        PublicKeyCredentialDescriptor,
        UserVerificationRequirement,
    )

    options = webauthn.generate_authentication_options(
        rp_id=rp.rp_id,
        challenge=challenge,
        allow_credentials=[PublicKeyCredentialDescriptor(id=c) for c in allow],
        user_verification=(
            UserVerificationRequirement.REQUIRED
            if user_verification
            else UserVerificationRequirement.PREFERRED
        ),
    )
    result: dict[str, Any] = json.loads(webauthn.options_to_json(options))
    return result


def credential_id_of(credential: dict[str, Any]) -> bytes:
    from webauthn.helpers import base64url_to_bytes

    raw = credential.get("rawId") or credential.get("id")
    if not isinstance(raw, str):
        raise Unauthenticated("Malformed credential", code=ec.AUTH_FACTOR_REJECTED)
    try:
        return base64url_to_bytes(raw)
    except Exception as exc:
        raise Unauthenticated("Malformed credential", code=ec.AUTH_FACTOR_REJECTED) from exc


def verify_assertion(
    rp: RelyingParty,
    credential: dict[str, Any],
    *,
    challenge: bytes,
    public_key: bytes,
    sign_count: int,
    user_verification: bool,
) -> int:
    """Verify a signature; returns the new sign count. A counter that does not increase
    (when the authenticator keeps one) means a cloned key: refused by the library."""
    rp.check()
    import webauthn

    try:
        verified = webauthn.verify_authentication_response(
            credential=credential,
            expected_challenge=challenge,
            expected_rp_id=rp.rp_id,
            expected_origin=list(rp.origins),
            credential_public_key=public_key,
            credential_current_sign_count=sign_count,
            require_user_verification=user_verification,
        )
    except Exception as exc:
        raise Unauthenticated("Signature rejected", code=ec.AUTH_FACTOR_REJECTED) from exc
    return int(verified.new_sign_count)
