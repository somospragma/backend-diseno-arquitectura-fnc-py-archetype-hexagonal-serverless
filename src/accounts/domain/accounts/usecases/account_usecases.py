"""Casos de uso de cuentas.

Clases planas framework-free: sin imports de AWS, infra ni handlers. Reciben los puertos
por constructor (inyeccion). La capa de composicion (application) los cablea con los
adapters concretos.

Los casos de uso NO construyen eventos a mano: el agregado los registra y, tras guardar
con exito, se entregan (`pull_events`) al puerto de publicacion. No existe outbox
transaccional en este arquetipo: la publicacion ocurre SIEMPRE despues de guardar
(brecha MSG-BP-005 documentada en README/ADR).
"""

from __future__ import annotations

from dataclasses import dataclass

from accounts.domain.accounts.account.account import Account
from accounts.domain.accounts.account.errors import AccountNotFoundError
from accounts.domain.accounts.account.value_objects import AccountStatus
from accounts.domain.accounts.criteria import AccountSearchCriteria
from accounts.domain.accounts.ports.account_repository import IAccountRepository
from accounts.domain.accounts.ports.messaging import IEventPublisher

MAX_LIMIT = 100


@dataclass(frozen=True, slots=True)
class CreateAccountInput:
    holder_name: str
    email: str
    account_type: str
    initial_balance: float


@dataclass(frozen=True, slots=True)
class ReplaceAccountInput:
    holder_name: str
    email: str
    account_type: str
    balance: float
    status: AccountStatus


@dataclass(frozen=True, slots=True)
class PatchAccountInput:
    holder_name: str | None = None
    email: str | None = None
    account_type: str | None = None
    status: AccountStatus | None = None
    balance: float | None = None


def _dispatch(account: Account, publisher: IEventPublisher) -> None:
    """Entrega al puerto los eventos registrados por el agregado (despues de guardar)."""
    for event in account.pull_events():
        publisher.publish(event)


class CreateAccountUseCase:
    def __init__(self, repo: IAccountRepository, events: IEventPublisher) -> None:
        self._repo = repo
        self._events = events

    def execute(self, data: CreateAccountInput) -> Account:
        account = Account.open(
            holder_name=data.holder_name,
            email=data.email,
            account_type=data.account_type,
            initial_balance=data.initial_balance,
        )
        saved = self._repo.save(account)
        _dispatch(account, self._events)
        return saved


class GetAccountUseCase:
    def __init__(self, repo: IAccountRepository) -> None:
        self._repo = repo

    def execute(self, account_id: str) -> Account:
        found = self._repo.find_by_id(account_id)
        if found is None:
            raise AccountNotFoundError(account_id)
        return found


class UpdateAccountUseCase:
    """Reemplazo total (PUT), idempotente. Preserva id y created_at del existente."""

    def __init__(self, repo: IAccountRepository, events: IEventPublisher) -> None:
        self._repo = repo
        self._events = events

    def execute(self, account_id: str, replacement: ReplaceAccountInput) -> Account:
        account = self._repo.find_by_id(account_id)
        if account is None:
            raise AccountNotFoundError(account_id)
        account.replace(
            holder_name=replacement.holder_name,
            email=replacement.email,
            account_type=replacement.account_type,
            balance=replacement.balance,
            status=replacement.status,
        )
        saved = self._repo.save(account)
        _dispatch(account, self._events)
        return saved


class PatchAccountUseCase:
    """Actualizacion parcial (PATCH): solo aplica los campos presentes."""

    def __init__(self, repo: IAccountRepository, events: IEventPublisher) -> None:
        self._repo = repo
        self._events = events

    def execute(self, account_id: str, patch: PatchAccountInput) -> Account:
        account = self._repo.find_by_id(account_id)
        if account is None:
            raise AccountNotFoundError(account_id)
        account.apply_patch(
            holder_name=patch.holder_name,
            email=patch.email,
            account_type=patch.account_type,
            status=patch.status,
            balance=patch.balance,
        )
        saved = self._repo.save(account)
        _dispatch(account, self._events)
        return saved


class DeleteAccountUseCase:
    def __init__(self, repo: IAccountRepository, events: IEventPublisher) -> None:
        self._repo = repo
        self._events = events

    def execute(self, account_id: str) -> None:
        account = self._repo.find_by_id(account_id)
        if account is None:
            raise AccountNotFoundError(account_id)
        account.delete()
        self._repo.delete_by_id(account_id)
        _dispatch(account, self._events)


class SearchAccountsUseCase:
    """Busqueda con tope duro: nunca colecciones ilimitadas (API-O-005)."""

    def __init__(self, repo: IAccountRepository) -> None:
        self._repo = repo

    def execute(self, criteria: AccountSearchCriteria, limit: int = 20) -> list[Account]:
        capped = min(max(limit, 1), MAX_LIMIT)
        return self._repo.search(criteria, capped)
