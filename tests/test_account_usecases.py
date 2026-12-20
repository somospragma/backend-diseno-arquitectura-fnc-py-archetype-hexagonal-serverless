from __future__ import annotations

from decimal import Decimal

import pytest

from accounts.domain.accounts.account.errors import AccountNotFoundError
from accounts.domain.accounts.account.value_objects import AccountStatus
from accounts.domain.accounts.criteria import AccountSearchCriteria
from accounts.domain.accounts.usecases.account_usecases import (
    MAX_LIMIT,
    CreateAccountInput,
    CreateAccountUseCase,
    DeleteAccountUseCase,
    GetAccountUseCase,
    PatchAccountInput,
    PatchAccountUseCase,
    ReplaceAccountInput,
    SearchAccountsUseCase,
    UpdateAccountUseCase,
)
from accounts.domain.shared.errors import DomainValidationError
from tests.fakes import InMemoryAccountRepository, RecordingEventPublisher, make_account


def _seed(repo: InMemoryAccountRepository, account_id: str = "acc-1") -> None:
    repo.save(make_account(account_id))


def test_create_persiste_genera_id_y_publica_evento() -> None:
    repo = InMemoryAccountRepository()
    events = RecordingEventPublisher()
    out = CreateAccountUseCase(repo, events).execute(
        CreateAccountInput(
            holder_name="Ada", email="ada@x.com", account_type="CHECKING", initial_balance=5.0
        )
    )
    assert out.id.value
    assert out.status == AccountStatus.ACTIVE
    assert repo.find_by_id(out.id.value) is not None
    assert [e.type for e in events.events] == ["AccountCreated"]
    assert events.events[0].aggregate_id == out.id.value
    assert out.pull_events() == ()  # ya entregados al puerto


def test_create_con_datos_invalidos_no_guarda_ni_publica() -> None:
    repo = InMemoryAccountRepository()
    events = RecordingEventPublisher()
    with pytest.raises(DomainValidationError):
        CreateAccountUseCase(repo, events).execute(
            CreateAccountInput(
                holder_name="Ada", email="no-email", account_type="CHECKING", initial_balance=5.0
            )
        )
    assert repo.search(AccountSearchCriteria(), 10) == []
    assert events.events == []


def test_get_devuelve_o_falla() -> None:
    repo = InMemoryAccountRepository()
    _seed(repo)
    assert GetAccountUseCase(repo).execute("acc-1").id.value == "acc-1"
    with pytest.raises(AccountNotFoundError):
        GetAccountUseCase(repo).execute("nope")


def test_update_reemplaza_preservando_id_y_created_at() -> None:
    repo = InMemoryAccountRepository()
    _seed(repo)
    events = RecordingEventPublisher()
    out = UpdateAccountUseCase(repo, events).execute(
        "acc-1",
        ReplaceAccountInput(
            holder_name="New",
            email="new@x.com",
            account_type="CHECKING",
            balance=99.0,
            status=AccountStatus.FROZEN,
        ),
    )
    assert out.id.value == "acc-1"
    assert out.created_at == "2026-01-01T00:00:00+00:00"
    assert out.holder_name == "New"
    assert out.status == AccountStatus.FROZEN
    assert [e.type for e in events.events] == ["AccountUpdated"]


def test_update_inexistente_falla() -> None:
    repo = InMemoryAccountRepository()
    with pytest.raises(AccountNotFoundError):
        UpdateAccountUseCase(repo, RecordingEventPublisher()).execute(
            "x",
            ReplaceAccountInput(
                holder_name="a",
                email="a@x.com",
                account_type="A",
                balance=0.0,
                status=AccountStatus.ACTIVE,
            ),
        )


def test_patch_aplica_solo_campos_presentes() -> None:
    repo = InMemoryAccountRepository()
    _seed(repo)
    events = RecordingEventPublisher()
    out = PatchAccountUseCase(repo, events).execute("acc-1", PatchAccountInput(balance=42.0))
    assert out.balance.amount == Decimal("42")
    assert out.holder_name == "Jane"  # sin cambios
    assert [e.type for e in events.events] == ["AccountUpdated"]


def test_patch_inexistente_falla() -> None:
    repo = InMemoryAccountRepository()
    with pytest.raises(AccountNotFoundError):
        PatchAccountUseCase(repo, RecordingEventPublisher()).execute(
            "x", PatchAccountInput(email="z@x.com")
        )


def test_patch_actualiza_todos_los_campos() -> None:
    repo = InMemoryAccountRepository()
    _seed(repo)
    out = PatchAccountUseCase(repo, RecordingEventPublisher()).execute(
        "acc-1",
        PatchAccountInput(
            holder_name="H",
            email="h@x.com",
            account_type="T",
            status=AccountStatus.CLOSED,
            balance=1.0,
        ),
    )
    assert (
        out.holder_name,
        out.email.value,
        out.account_type,
        out.status,
        out.balance.to_float(),
    ) == ("H", "h@x.com", "T", AccountStatus.CLOSED, 1.0)


def test_delete_borra_publica_o_falla() -> None:
    repo = InMemoryAccountRepository()
    _seed(repo)
    events = RecordingEventPublisher()
    DeleteAccountUseCase(repo, events).execute("acc-1")
    assert repo.find_by_id("acc-1") is None
    assert [e.type for e in events.events] == ["AccountDeleted"]
    with pytest.raises(AccountNotFoundError):
        DeleteAccountUseCase(repo, events).execute("acc-1")


def test_search_aplica_tope_duro() -> None:
    repo = InMemoryAccountRepository()
    for i in range(5):
        _seed(repo, f"acc-{i}")
    uc = SearchAccountsUseCase(repo)
    assert len(uc.execute(AccountSearchCriteria(status=AccountStatus.ACTIVE), 2)) == 2
    # limit fuera de rango se acota a [1, MAX_LIMIT]
    assert len(uc.execute(AccountSearchCriteria(), 0)) == 1
    assert len(uc.execute(AccountSearchCriteria(), MAX_LIMIT + 500)) == 5
