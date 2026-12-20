"""Mapeo de eventos de dominio a canales AsyncAPI BIAN (CurrentAccountFacility/*).

El ejemplo no publica eventos BIAN: solo declara el mapeo (y se valida contra el AsyncAPI
oficial en el test de contrato). `AccountDeleted` no tiene canal BIAN equivalente.
"""

from __future__ import annotations

from accounts.domain.accounts.account.events import AccountOpened, AccountUpdated
from accounts.domain.shared.ddd import DomainEvent

CHANNEL_CREATED = "CurrentAccountFacility/Created"
CHANNEL_UPDATED = "CurrentAccountFacility/Updated"

CHANNEL_BY_EVENT_TYPE: dict[str, str] = {
    AccountOpened.TYPE: CHANNEL_CREATED,
    AccountUpdated.TYPE: CHANNEL_UPDATED,
}


def channel_for(event: DomainEvent) -> str | None:
    """Canal BIAN del evento, o None si BIAN no define uno."""
    return CHANNEL_BY_EVENT_TYPE.get(event.type)
