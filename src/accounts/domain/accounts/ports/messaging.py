"""Puertos de mensajeria e idempotencia (out)."""

from __future__ import annotations

from typing import Protocol

from accounts.domain.shared.ddd import DomainEvent


class INotificationPublisher(Protocol):
    """Publicar notificaciones fan-out (SNS)."""

    def notify(self, event: DomainEvent) -> None: ...


class IEventPublisher(Protocol):
    """Publicar eventos de dominio a un bus (EventBridge)."""

    def publish(self, event: DomainEvent) -> None: ...


class IIdempotencyStore(Protocol):
    """Idempotencia (SRV-O-002).

    Para entregas at-least-once (SQS/SNS/EventBridge): el consumidor consulta
    is_marked, procesa y solo tras el exito registra con mark_if_first. Marcar
    antes hace que un fallo se vea como duplicado. El TTL acota la ventana.
    """

    def mark_if_first(self, key: str, ttl_seconds: int) -> bool:
        """Registra la clave de forma atomica; True solo la primera vez."""
        ...

    def is_marked(self, key: str) -> bool:
        """Consulta si la clave ya esta registrada, SIN registrarla."""
        ...
