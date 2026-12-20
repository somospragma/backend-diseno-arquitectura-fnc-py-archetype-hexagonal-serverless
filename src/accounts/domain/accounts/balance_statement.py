"""BalanceStatement: saldo de una cuenta como estado de cuenta (perfil ISO 20022).

Value object del contexto Accounts. Es parte del perfil opcional ISO 20022 (ver
docs/profiles.md); el dominio solo declara el dato y el puerto de salida, nunca
conoce el formato XML (eso vive en el adaptador `iso20022`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from accounts.domain.shared.ddd import ValueObject
from accounts.domain.shared.iban import Iban
from accounts.domain.shared.money import MonetaryAmount


@dataclass(frozen=True, slots=True)
class BalanceStatement(ValueObject):
    account: Iban
    balance: MonetaryAmount
    statement_date: date
