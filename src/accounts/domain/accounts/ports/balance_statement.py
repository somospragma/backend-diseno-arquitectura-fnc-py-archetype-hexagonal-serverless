"""Puerto de salida: emitir el estado de cuenta (perfil ISO 20022)."""

from __future__ import annotations

from typing import Protocol

from accounts.domain.accounts.balance_statement import BalanceStatement


class IBalanceStatementGateway(Protocol):
    def emit(self, statement: BalanceStatement) -> str:
        """Emite el estado de cuenta y devuelve el documento serializado."""
        ...
