"""Bases DDD del shared kernel (sin dependencias externas).

- `ValueObject`: marcador de value objects (los VO son `@dataclass(frozen=True, slots=True)`).
- `Entity`: igualdad por identidad.
- `AggregateRoot`: entidad raiz que acumula eventos de dominio (`_record`/`pull_events`).
- `DomainEvent`: evento inmutable con `event_id`, `occurred_at`, `aggregate_id`, `type`,
  `schema_version`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class ValueObject:
    """Marcador de value object. Los subtipos deben ser dataclasses frozen."""

    __slots__ = ()


@dataclass(frozen=True, kw_only=True)
class DomainEvent:
    """Hecho de dominio inmutable. `type` es un string estable (contrato de mensajes)."""

    event_id: str
    occurred_at: datetime
    aggregate_id: str
    type: str
    schema_version: str = "1"


class Entity[TId]:
    """Entidad con identidad: dos entidades del mismo tipo con el mismo id son iguales."""

    def __init__(self, entity_id: TId) -> None:
        self._id = entity_id

    @property
    def id(self) -> TId:
        return self._id

    def __eq__(self, other: object) -> bool:
        if self is other:
            return True
        if not isinstance(other, Entity) or type(self) is not type(other):
            return False
        return bool(self._id == other._id)

    def __hash__(self) -> int:
        return hash((type(self), self._id))


class AggregateRoot[TId](Entity[TId]):
    """Raiz de agregado: registra eventos y los entrega una sola vez (`pull_events`)."""

    def __init__(self, entity_id: TId) -> None:
        super().__init__(entity_id)
        self._events: list[DomainEvent] = []

    def _record(self, event: DomainEvent) -> None:
        self._events.append(event)

    def pull_events(self) -> tuple[DomainEvent, ...]:
        """Devuelve los eventos pendientes (copia inmutable) y limpia la lista."""
        pending = tuple(self._events)
        self._events.clear()
        return pending
