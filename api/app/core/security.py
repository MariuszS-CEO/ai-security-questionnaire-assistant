"""Bearer-token authentication and role-based access control.

Tokens are supplied via ASQA_API_TOKENS as comma separated ``role:token`` pairs. Only a
SHA-256 fingerprint of each token is kept in memory after start-up and comparisons are
constant time. This is intentionally simple; swap ``resolve_principal`` for an OIDC/SAML
integration in production (see docs/security.md).
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache

from fastapi import Depends, HTTPException, Request, status

from app.core.config import get_settings


class Role(IntEnum):
    viewer = 10
    editor = 20
    reviewer = 30
    admin = 40


@dataclass(frozen=True)
class Principal:
    subject: str
    role: Role

    def has(self, role: Role) -> bool:
        return self.role >= role


def _fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@lru_cache
def _token_table(raw: str) -> tuple[tuple[str, Role, str], ...]:
    entries: list[tuple[str, Role, str]] = []
    for i, pair in enumerate(p.strip() for p in raw.split(",") if p.strip()):
        role_name, sep, token = pair.partition(":")
        if not sep or role_name not in Role.__members__ or len(token) < 12:
            raise ValueError(
                "ASQA_API_TOKENS entries must look like 'role:token' with a known role and a token "
                "of at least 12 characters"
            )
        role = Role[role_name]
        entries.append((_fingerprint(token), role, f"{role_name}-{i + 1}"))
    return tuple(entries)


def resolve_principal(token: str) -> Principal | None:
    raw = get_settings().api_tokens.get_secret_value()
    candidate = _fingerprint(token)
    match: Principal | None = None
    for fp, role, subject in _token_table(raw):
        if hmac.compare_digest(fp, candidate):
            match = Principal(subject=subject, role=role)
    return match


def get_principal(request: Request) -> Principal:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    principal = resolve_principal(token.strip())
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return principal


def require(role: Role):
    def _dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.has(role):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Requires role '{role.name}'")
        return principal

    return _dep
