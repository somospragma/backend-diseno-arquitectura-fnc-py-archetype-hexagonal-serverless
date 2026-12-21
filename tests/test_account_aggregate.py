from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from accounts.domain.accounts.account.account import Account
from accounts.domain.accounts.account.events import (
    AccountDeleted,
    AccountOpened,
    AccountUpdated,
)
from accounts.domain.accounts.account.value_objects import (
    AccountId,
    AccountStatus,
    EmailAddress,
    Money,
)
from accounts.domain.shared.errors import DomainValidationError

NOW = datetime(2026, 3, 1, 10, 0, tzinfo=UTC)


def _open(**overrides: object) -> Account:
    params: dict[str, object] = {
        "holder_name": "Ada",
        "email": "ada@x.com",
        "account_type": "CHECKING",
        "initial_balance": 5,
        "account_id": "acc-1",
        "now": NOW,
    }
    params.update(overrides)
    return Account.open(**params)  # type: ignore[arg-type]


def test_open_crea_activa_y_registra_account_opened() -> None:
    account = _open()
    assert account.id == AccountId("acc-1")
    assert account.status is AccountStatus.ACTIVE
    assert account.created_at == NOW.isoformat()
    events = account.pull_events()
    assert len(events) == 1
    assert isinstance(events[0], AccountOpened)
    assert events[0].type == "AccountCreated"
    assert events[0].aggregate_id == "acc-1"
    assert events[0].occurred_at == NOW


def test_open_genera_id_uuid_y_fecha_si_no_se_dan() -> None:
    account = Account.open(
        holder_name="Ada", email="ada@x.com", account_type="T", initial_balance="1.50"
    )
    assert len(account.id.value) == 36
    assert account.balance == Money(Decimal("1.50"))
    assert account.created_at


def test_restore_no_registra_eventos() -> None:
    account = Account.restore(
        account_id="acc-9",
        holder_name="Jane",
        email="j@x.com",
        account_type="SAVINGS",
        balance=Decimal("10"),
        status=AccountStatus.FROZEN,
        created_at="2026-01-01T00:00:00+00:00",
    )
    assert account.pull_events() == ()
    assert account.status is AccountStatus.FROZEN
    assert account.email == EmailAddress("j@x.com")
    assert account.holder_name == "Jane"
    assert account.account_type == "SAVINGS"


def test_replace_actualiza_todo_preserva_id_y_created_at_y_registra_updated() -> None:
    account = _open()
    account.pull_events()
    account.replace(
        holder_name="New",
        email="new@x.com",
        account_type="SAVINGS",
        balance=7.5,
        status=AccountStatus.CLOSED,
        now=NOW,
    )
    assert account.id.value == "acc-1"
    assert account.created_at == NOW.isoformat()
    assert (account.holder_name, account.email.value, account.account_type) == (
        "New",
        "new@x.com",
        "SAVINGS",
    )
    assert account.balance.to_float() == 7.5
    assert account.status is AccountStatus.CLOSED
    events = account.pull_events()
    assert [type(e) for e in events] == [AccountUpdated]


def test_replace_invalido_no_modifica_ni_registra_eventos() -> None:
    account = _open()
    account.pull_events()
    with pytest.raises(DomainValidationError):
        account.replace(
            holder_name="New",
            email="bad",
            account_type="SAVINGS",
            balance=1,
            status=AccountStatus.ACTIVE,
        )
    assert account.holder_name == "Ada"
    assert account.pull_events() == ()


def test_apply_patch_solo_cambia_campos_presentes() -> None:
    account = _open()
    account.pull_events()
    account.apply_patch(balance=42, now=NOW)
    assert account.balance.amount == Decimal("42")
    assert account.holder_name == "Ada"
    assert account.email.value == "ada@x.com"
    assert account.account_type == "CHECKING"
    assert account.status is AccountStatus.ACTIVE
    assert [type(e) for e in account.pull_events()] == [AccountUpdated]


def test_apply_patch_todos_los_campos() -> None:
    account = _open()
    account.apply_patch(
        holder_name="H",
        email="h@x.com",
        account_type="T",
        status=AccountStatus.FROZEN,
        balance=Decimal("3.25"),
    )
    assert (account.holder_name, account.email.value, account.account_type) == ("H", "h@x.com", "T")
    assert account.status is AccountStatus.FROZEN
    assert account.balance.amount == Decimal("3.25")


def test_delete_registra_account_deleted() -> None:
    account = _open()
    account.pull_events()
    account.delete(now=NOW)
    events = account.pull_events()
    assert [type(e) for e in events] == [AccountDeleted]
    assert events[0].type == "AccountDeleted"
    account.delete()  # sin `now`: usa el reloj
    assert len(account.pull_events()) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"holder_name": ""},
        {"holder_name": "   "},
        {"holder_name": "x" * 121},
        {"account_type": ""},
        {"account_type": "x" * 41},
        {"email": "sin-arroba"},
        {"initial_balance": -1},
        {"initial_balance": "1.234"},
        {"initial_balance": "abc"},
        {"initial_balance": "NaN"},
        {"account_id": " "},
        {"account_id": "x" * 65},
    ],
)
def test_open_rechaza_invariantes_violadas(overrides: dict[str, object]) -> None:
    with pytest.raises(DomainValidationError):
        _open(**overrides)


def test_igualdad_del_agregado_por_identidad() -> None:
    assert _open() == _open(holder_name="Otro")
    assert _open() != _open(account_id="acc-2")


def test_value_objects_son_inmutables() -> None:
    with pytest.raises(FrozenInstanceError):
        AccountId("a").value = "b"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        Money(Decimal("1")).amount = Decimal("2")  # type: ignore[misc]


def test_value_objects_str() -> None:
    assert str(AccountId("a-1")) == "a-1"
    assert str(EmailAddress("a@b.co")) == "a@b.co"


def test_email_demasiado_largo_se_rechaza() -> None:
    with pytest.raises(DomainValidationError):
        EmailAddress("a" * 250 + "@x.com")


def test_money_no_acepta_negativos_ni_no_finitos_ni_mas_de_2_decimales() -> None:
    with pytest.raises(DomainValidationError):
        Money(Decimal("-0.01"))
    with pytest.raises(DomainValidationError):
        Money(Decimal("Infinity"))
    with pytest.raises(DomainValidationError):
        Money(Decimal("0.001"))
    with pytest.raises(DomainValidationError):
        Money(1.5)  # type: ignore[arg-type]
    assert Money.of(Decimal("0.10")).to_float() == 0.1
    assert Money.of(0).amount == 0
