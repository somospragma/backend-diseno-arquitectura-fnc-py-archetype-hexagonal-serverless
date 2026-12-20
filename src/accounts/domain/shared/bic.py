"""Bic (ISO 9362): 8 u 11 caracteres."""

from __future__ import annotations

import re
from dataclasses import dataclass

from accounts.domain.shared.ddd import ValueObject
from accounts.domain.shared.errors import DomainValidationError

_BIC_PATTERN = re.compile(r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}([A-Z0-9]{3})?$")


@dataclass(frozen=True, slots=True)
class Bic(ValueObject):
    value: str

    def __post_init__(self) -> None:
        if not _BIC_PATTERN.fullmatch(self.value):
            raise DomainValidationError("Invalid BIC")

    def __str__(self) -> str:
        return self.value
