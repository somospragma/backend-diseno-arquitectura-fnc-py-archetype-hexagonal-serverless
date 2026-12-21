"""Errores propios del agregado Account."""

from __future__ import annotations

from accounts.domain.shared.errors import BusinessError


class AccountNotFoundError(BusinessError):
    def __init__(self, account_id: str) -> None:
        super().__init__("ACC-404-001", f"Account not found: {account_id}")
