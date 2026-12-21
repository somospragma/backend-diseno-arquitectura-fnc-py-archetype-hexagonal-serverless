"""Iban (ISO 13616): normaliza espacios/mayusculas, 15-34 caracteres, mod 97 == 1."""

from __future__ import annotations

import re
from dataclasses import dataclass

from accounts.domain.shared.ddd import ValueObject
from accounts.domain.shared.errors import DomainValidationError

_IBAN_PATTERN = re.compile(r"^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$")
_MOD = 97


def _mod97(text: str) -> int:
    """Resto mod 97 de la cadena con letras expandidas (A=10 ... Z=35)."""
    digits = "".join(str(int(ch, 36)) for ch in text)
    return int(digits) % _MOD


@dataclass(frozen=True, slots=True)
class Iban(ValueObject):
    value: str

    def __post_init__(self) -> None:
        normalized = "".join(self.value.split()).upper()
        if not _IBAN_PATTERN.fullmatch(normalized):
            raise DomainValidationError("Invalid IBAN format")
        if _mod97(normalized[4:] + normalized[:4]) != 1:
            raise DomainValidationError("Invalid IBAN check digits")
        object.__setattr__(self, "value", normalized)

    @property
    def country(self) -> str:
        return self.value[:2]

    @classmethod
    def build(cls, country: str, bban: str) -> Iban:
        """Calcula los digitos de control (ISO 7064 mod 97-10) y construye el IBAN."""
        remainder = _mod97(bban.upper() + country.upper() + "00")
        return cls(f"{country.upper()}{_MOD + 1 - remainder:02d}{bban.upper()}")

    def __str__(self) -> str:
        return self.value
