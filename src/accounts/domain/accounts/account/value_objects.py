"""Value objects del agregado Account: inmutables y autovalidados al construir."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from accounts.domain.shared.ddd import ValueObject
from accounts.domain.shared.errors import DomainValidationError

MAX_ID_LENGTH = 64
MAX_HOLDER_NAME_LENGTH = 120
MAX_ACCOUNT_TYPE_LENGTH = 40
BALANCE_SCALE = 2  # decimales maximos del saldo (cuenta base: moneda de 2 decimales)

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_EMAIL_LENGTH = 254


class AccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    FROZEN = "FROZEN"
    CLOSED = "CLOSED"


@dataclass(frozen=True, slots=True)
class AccountId(ValueObject):
    value: str

    def __post_init__(self) -> None:
        if not self.value or not self.value.strip() or len(self.value) > MAX_ID_LENGTH:
            raise DomainValidationError("Account id must be 1-64 non-blank characters")

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class EmailAddress(ValueObject):
    """Dato sensible (PII): se enmascara en logs y respuestas (infraestructura)."""

    value: str

    def __post_init__(self) -> None:
        if len(self.value) > _MAX_EMAIL_LENGTH or not _EMAIL_PATTERN.fullmatch(self.value):
            raise DomainValidationError("Invalid email address")

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class Money(ValueObject):
    """Saldo: no negativo y con escala maxima `BALANCE_SCALE`."""

    amount: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
            raise DomainValidationError("Balance must be a finite decimal")
        if self.amount < 0:
            raise DomainValidationError("Balance cannot be negative")
        exponent = self.amount.as_tuple().exponent
        assert isinstance(exponent, int)  # finito: validado arriba
        if -exponent > BALANCE_SCALE:
            raise DomainValidationError(f"Balance supports at most {BALANCE_SCALE} decimals")

    @classmethod
    def of(cls, value: Decimal | float | int | str) -> Money:
        try:
            amount = value if isinstance(value, Decimal) else Decimal(str(value))
        except ArithmeticError as err:
            raise DomainValidationError("Balance is not a valid number") from err
        return cls(amount)

    def to_float(self) -> float:
        return float(self.amount)
