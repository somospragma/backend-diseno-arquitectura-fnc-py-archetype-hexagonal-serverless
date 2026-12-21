"""Mapeo evento de dominio -> mensaje serializable (SNS/EventBridge).

Vive en infraestructura: el dominio no conoce el formato del mensaje. Conserva los
campos del contrato existente (`docs/asyncapi.yaml`): schemaVersion, account_id,
event_id, type, occurred_at.
"""

from __future__ import annotations

from typing import Any

from accounts.domain.shared.ddd import DomainEvent


def to_message(event: DomainEvent) -> dict[str, Any]:
    return {
        "schemaVersion": event.schema_version,
        "account_id": event.aggregate_id,
        "event_id": event.event_id,
        "type": event.type,
        "occurred_at": event.occurred_at.isoformat(),
    }
