"""Criterios de busqueda del contexto Accounts (no pertenecen al agregado)."""

from __future__ import annotations

from dataclasses import dataclass

from accounts.domain.accounts.account.value_objects import AccountStatus


@dataclass(frozen=True, slots=True)
class AccountSearchCriteria:
    """Criterios de busqueda (campos None no filtran)."""

    status: AccountStatus | None = None
    account_type: str | None = None
    holder_name: str | None = None
