"""MonetaryAmount: importe decimal con moneda ISO 4217 y escala maxima por moneda."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from accounts.domain.shared.currency import CurrencyCode
from accounts.domain.shared.ddd import ValueObject
from accounts.domain.shared.errors import DomainValidationError


def decimal_scale(amount: Decimal) -> int:
    """Numero de decimales significativos de un Decimal finito (nunca negativo)."""
    exponent = amount.as_tuple().exponent
    assert isinstance(exponent, int)  # finito: ya validado por el llamador
    return max(0, -exponent)


@dataclass(frozen=True, slots=True)
class MonetaryAmount(ValueObject):
    amount: Decimal
    currency: CurrencyCode

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
            raise DomainValidationError("Monetary amount must be a finite decimal")
        if decimal_scale(self.amount) > self.currency.minor_units:
            raise DomainValidationError(
                f"Amount scale exceeds {self.currency.minor_units} decimals for {self.currency}"
            )

    @classmethod
    def of(cls, amount: Decimal | str | int, currency: str) -> MonetaryAmount:
        try:
            value = amount if isinstance(amount, Decimal) else Decimal(str(amount))
        except ArithmeticError as err:
            raise DomainValidationError("Monetary amount is not a valid decimal") from err
        return cls(value, CurrencyCode(currency))

    def is_negative(self) -> bool:
        return self.amount < 0
