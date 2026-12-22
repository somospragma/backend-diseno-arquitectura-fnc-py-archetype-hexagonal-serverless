"""Dobles de prueba reutilizables (fakes en memoria) y fabricas de datos."""

from __future__ import annotations

from accounts.domain.accounts.account.account import Account
from accounts.domain.accounts.account.value_objects import AccountStatus
from accounts.domain.accounts.criteria import AccountSearchCriteria
from accounts.domain.accounts.ports.account_repository import IAccountRepository
from accounts.domain.accounts.ports.messaging import IEventPublisher
from accounts.domain.shared.ddd import DomainEvent


def make_account(
    account_id: str = "acc-1",
    *,
    holder_name: str = "Jane",
    email: str = "jane@x.com",
    account_type: str = "SAVINGS",
    balance: float = 10.0,
    status: AccountStatus = AccountStatus.ACTIVE,
    created_at: str = "2026-01-01T00:00:00+00:00",
) -> Account:
    """Cuenta rehidratada (sin eventos pendientes)."""
    return Account.restore(
        account_id=account_id,
        holder_name=holder_name,
        email=email,
        account_type=account_type,
        balance=balance,
        status=status,
        created_at=created_at,
    )


class InMemoryAccountRepository(IAccountRepository):
    """Repositorio en memoria para probar los use cases sin infraestructura."""

    def __init__(self) -> None:
        self._data: dict[str, Account] = {}

    def save(self, account: Account) -> Account:
        self._data[account.id.value] = account
        return account

    def find_by_id(self, account_id: str) -> Account | None:
        return self._data.get(account_id)

    def exists_by_id(self, account_id: str) -> bool:
        return account_id in self._data

    def delete_by_id(self, account_id: str) -> None:
        self._data.pop(account_id, None)

    def search(self, criteria: AccountSearchCriteria, limit: int) -> list[Account]:
        result = list(self._data.values())
        if criteria.status is not None:
            result = [a for a in result if a.status == criteria.status]
        if criteria.account_type is not None:
            result = [a for a in result if a.account_type == criteria.account_type]
        if criteria.holder_name is not None:
            result = [a for a in result if a.holder_name == criteria.holder_name]
        return result[:limit]


class RecordingEventPublisher(IEventPublisher):
    """Publicador que acumula los eventos entregados por los casos de uso."""

    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    def publish(self, event: DomainEvent) -> None:
        self.events.append(event)
