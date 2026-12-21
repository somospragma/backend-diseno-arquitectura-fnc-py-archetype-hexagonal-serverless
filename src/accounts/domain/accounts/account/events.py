"""Eventos de dominio del agregado Account.

`type` es el codigo estable que ya consumen los publicadores (DetailType de
EventBridge / atributo `eventType` de SNS): no se renombra para no romper el contrato
de mensajes existente.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, Self

from accounts.domain.shared.ddd import DomainEvent


@dataclass(frozen=True, kw_only=True)
class _AccountEvent(DomainEvent):
    TYPE: ClassVar[str] = ""

    @classmethod
    def of(cls, aggregate_id: str, occurred_at: datetime) -> Self:
        return cls(
            event_id=str(uuid.uuid4()),
            occurred_at=occurred_at,
            aggregate_id=aggregate_id,
            type=cls.TYPE,
        )


@dataclass(frozen=True, kw_only=True)
class AccountOpened(_AccountEvent):
    TYPE: ClassVar[str] = "AccountCreated"


@dataclass(frozen=True, kw_only=True)
class AccountUpdated(_AccountEvent):
    TYPE: ClassVar[str] = "AccountUpdated"


@dataclass(frozen=True, kw_only=True)
class AccountDeleted(_AccountEvent):
    TYPE: ClassVar[str] = "AccountDeleted"
