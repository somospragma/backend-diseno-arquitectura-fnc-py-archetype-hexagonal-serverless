"""Enmascarado de datos sensibles (PII) para logs y respuestas (DSC-O-003).

El email nunca se expone completo.
"""

from __future__ import annotations

from dataclasses import dataclass

from accounts.domain.accounts.account.account import Account


def mask_email(email: str) -> str:
    at = email.find("@")
    if at <= 0:
        return "****"
    return f"****{email[at:]}"


@dataclass(frozen=True, slots=True)
class MaskedAccount:
    """Vista de solo lectura de una cuenta con la PII enmascarada (no es el agregado)."""

    id: str
    holder_name: str
    email: str
    account_type: str
    balance: float
    status: str
    created_at: str


def mask_account(account: Account) -> MaskedAccount:
    """Devuelve una vista de la cuenta con el email enmascarado."""
    return MaskedAccount(
        id=account.id.value,
        holder_name=account.holder_name,
        email=mask_email(account.email.value),
        account_type=account.account_type,
        balance=account.balance.to_float(),
        status=account.status.value,
        created_at=account.created_at,
    )
