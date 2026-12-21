"""Agregado raiz Account (bounded context Accounts).

Modelo rico: encapsula invariantes y registra eventos de dominio:
`AccountOpened`, `AccountUpdated` y
`AccountDeleted`.
Sin setters publicos: el estado cambia solo por metodos de negocio.
Framework-free (sin pydantic, boto3 ni ORM): la validacion de entrada
vive en el borde HTTP y las invariantes aqui.

Fabricas: `Account.open(...)` crea y registra `AccountOpened`;
`Account.restore(...)` rehidrata desde persistencia SIN registrar eventos.
El constructor es de uso interno (usar las fabricas).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from accounts.domain.accounts.account.events import (
    AccountDeleted,
    AccountOpened,
    AccountUpdated,
)
from accounts.domain.accounts.account.value_objects import (
    MAX_ACCOUNT_TYPE_LENGTH,
    MAX_HOLDER_NAME_LENGTH,
    AccountId,
    AccountStatus,
    EmailAddress,
    Money,
)
from accounts.domain.shared.ddd import AggregateRoot
from accounts.domain.shared.errors import DomainValidationError

type Amount = Decimal | float | int | str


def _text(value: str, field: str, max_length: int) -> str:
    if not value or not value.strip() or len(value) > max_length:
        raise DomainValidationError(f"{field} must be 1-{max_length} non-blank characters")
    return value


def _now() -> datetime:
    return datetime.now(UTC)


class Account(AggregateRoot[AccountId]):
    def __init__(
        self,
        *,
        account_id: AccountId,
        holder_name: str,
        email: EmailAddress,
        account_type: str,
        balance: Money,
        status: AccountStatus,
        created_at: str,
    ) -> None:
        super().__init__(account_id)
        self._holder_name = _text(holder_name, "holder_name", MAX_HOLDER_NAME_LENGTH)
        self._email = email
        self._account_type = _text(account_type, "account_type", MAX_ACCOUNT_TYPE_LENGTH)
        self._balance = balance
        self._status = status
        self._created_at = created_at

    # ---- Fabricas ----

    @classmethod
    def open(
        cls,
        *,
        holder_name: str,
        email: str,
        account_type: str,
        initial_balance: Amount,
        account_id: str | None = None,
        now: datetime | None = None,
    ) -> Account:
        """Abre una cuenta ACTIVE y registra `AccountOpened`."""
        moment = now or _now()
        account = cls(
            account_id=AccountId(account_id or str(uuid.uuid4())),
            holder_name=holder_name,
            email=EmailAddress(email),
            account_type=account_type,
            balance=Money.of(initial_balance),
            status=AccountStatus.ACTIVE,
            created_at=moment.isoformat(),
        )
        account._record(AccountOpened.of(account.id.value, moment))
        return account

    @classmethod
    def restore(
        cls,
        *,
        account_id: str,
        holder_name: str,
        email: str,
        account_type: str,
        balance: Amount,
        status: AccountStatus,
        created_at: str,
    ) -> Account:
        """Rehidrata desde persistencia: no registra eventos."""
        return cls(
            account_id=AccountId(account_id),
            holder_name=holder_name,
            email=EmailAddress(email),
            account_type=account_type,
            balance=Money.of(balance),
            status=status,
            created_at=created_at,
        )

    # ---- Lectura ----

    @property
    def holder_name(self) -> str:
        return self._holder_name

    @property
    def email(self) -> EmailAddress:
        return self._email

    @property
    def account_type(self) -> str:
        return self._account_type

    @property
    def balance(self) -> Money:
        return self._balance

    @property
    def status(self) -> AccountStatus:
        return self._status

    @property
    def created_at(self) -> str:
        return self._created_at

    # ---- Comportamiento de negocio ----

    def replace(
        self,
        *,
        holder_name: str,
        email: str,
        account_type: str,
        balance: Amount,
        status: AccountStatus,
        now: datetime | None = None,
    ) -> None:
        """Reemplazo total (PUT): preserva id y created_at.

        Registra `AccountUpdated`.
        """
        new_holder = _text(holder_name, "holder_name", MAX_HOLDER_NAME_LENGTH)
        new_type = _text(account_type, "account_type", MAX_ACCOUNT_TYPE_LENGTH)
        new_email = EmailAddress(email)
        new_balance = Money.of(balance)
        self._holder_name = new_holder
        self._account_type = new_type
        self._email = new_email
        self._balance = new_balance
        self._status = status
        self._record(AccountUpdated.of(self.id.value, now or _now()))

    def apply_patch(
        self,
        *,
        holder_name: str | None = None,
        email: str | None = None,
        account_type: str | None = None,
        status: AccountStatus | None = None,
        balance: Amount | None = None,
        now: datetime | None = None,
    ) -> None:
        """Actualizacion parcial (PATCH): solo aplica los campos presentes."""
        self.replace(
            holder_name=self._holder_name if holder_name is None else holder_name,
            email=self._email.value if email is None else email,
            account_type=self._account_type if account_type is None else account_type,
            balance=self._balance.amount if balance is None else balance,
            status=self._status if status is None else status,
            now=now,
        )

    def delete(self, now: datetime | None = None) -> None:
        """Marca el agregado como eliminado: registra `AccountDeleted`."""
        self._record(AccountDeleted.of(self.id.value, now or _now()))
