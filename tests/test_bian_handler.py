"""Perfil BIAN: comportamiento del modulo (Initiate/Update/Control/Retrieve)."""

from __future__ import annotations

import base64
import json
from typing import Any

import pytest

from accounts.application.composition.container import UseCases
from accounts.domain.accounts.criteria import AccountSearchCriteria
from accounts.domain.accounts.usecases.account_usecases import (
    CreateAccountUseCase,
    DeleteAccountUseCase,
    GetAccountUseCase,
    PatchAccountUseCase,
    SearchAccountsUseCase,
    UpdateAccountUseCase,
)
from accounts.infrastructure.entry_points.bian.bian_handler import (
    BianDeps,
    match_route,
    route_bian,
)
from tests.fakes import InMemoryAccountRepository, RecordingEventPublisher, make_account

BASE = "/bian/v14/CurrentAccount"

INITIATE_BODY: dict[str, Any] = {
    "CustomerReference": {"ItemInventoryType": "Ada Lovelace"},
    "AssociationReference": {"ContactPoint": "ada@x.com"},
    "AccountType": {"Currentaccounttypevalues": "PersonalCurrentAccount"},
    "AccountCurrency": "USD",
    "AccountBalance": {"BalanceEntry": "25.50"},
}


def _deps() -> tuple[BianDeps, InMemoryAccountRepository, RecordingEventPublisher]:
    repo = InMemoryAccountRepository()
    events = RecordingEventPublisher()
    use_cases = UseCases(
        create=CreateAccountUseCase(repo, events),
        get=GetAccountUseCase(repo),
        update=UpdateAccountUseCase(repo, events),
        patch=PatchAccountUseCase(repo, events),
        delete=DeleteAccountUseCase(repo, events),
        search=SearchAccountsUseCase(repo),
    )
    return BianDeps(use_cases=use_cases), repo, events


def _event(
    method: str, path: str, body: Any = None, headers: dict[str, str] | None = None
) -> dict[str, Any]:
    return {
        "httpMethod": method,
        "path": path,
        "body": json.dumps(body) if body is not None else None,
        "headers": headers,
        "isBase64Encoded": False,
    }


def _initiate(deps: BianDeps) -> dict[str, Any]:
    res = route_bian(_event("POST", f"{BASE}/Initiate", INITIATE_BODY), deps)
    assert res["statusCode"] == 200
    body: dict[str, Any] = json.loads(res["body"])
    return body


def test_initiate_crea_la_cuenta_con_campos_bian_y_email_enmascarado() -> None:
    deps, repo, events = _deps()
    body = _initiate(deps)
    account_id = body["CurrentAccountNumber"]["Account"]
    assert repo.find_by_id(account_id) is not None
    assert body["CustomerReference"] == {"ItemInventoryType": "Ada Lovelace"}
    assert body["AssociationReference"] == {"ContactPoint": "****@x.com"}
    assert body["AccountType"] == {"Currentaccounttypevalues": "PersonalCurrentAccount"}
    assert body["AccountBalance"] == {"BalanceEntry": "25.50", "CreditDebitIndicator": "CRDT"}
    assert body["AccountStatus"] == {"Accountstatustypevalues": "Enabled"}
    assert [e.type for e in events.events] == ["AccountCreated"]


def test_initiate_sin_saldo_ni_moneda_usa_cero() -> None:
    deps, _, _ = _deps()
    omitted = ("AccountBalance", "AccountCurrency")
    minimal = {k: v for k, v in INITIATE_BODY.items() if k not in omitted}
    res = route_bian(_event("POST", f"{BASE}/Initiate", minimal), deps)
    assert json.loads(res["body"])["AccountBalance"]["BalanceEntry"] == "0.00"


def test_retrieve_devuelve_la_cuenta() -> None:
    deps, repo, _ = _deps()
    repo.save(make_account("acc-7", holder_name="Jane", email="j@y.com", balance=10.0))
    res = route_bian(_event("GET", f"{BASE}/acc-7/Retrieve"), deps)
    assert res["statusCode"] == 200
    assert res["headers"]["Content-Type"] == "application/json"
    body = json.loads(res["body"])
    assert body["CurrentAccountNumber"] == {"Account": "acc-7"}
    assert body["AccountBalance"]["BalanceEntry"] == "10.00"
    assert body["AccountStatus"]["Accountstatustypevalues"] == "Enabled"


def test_retrieve_inexistente_devuelve_404_problem_details() -> None:
    deps, _, _ = _deps()
    res = route_bian(_event("GET", f"{BASE}/nope/Retrieve"), deps)
    assert res["statusCode"] == 404
    assert res["headers"]["Content-Type"] == "application/problem+json"
    assert json.loads(res["body"])["code"] == "ACC-404-001"


def test_update_aplica_solo_los_campos_presentes() -> None:
    deps, repo, events = _deps()
    account_id = _initiate(deps)["CurrentAccountNumber"]["Account"]
    events.events.clear()
    body = {
        "CustomerReference": {"ItemInventoryType": "Ada B"},
        "AccountBalance": {"BalanceEntry": "9"},
    }
    res = route_bian(_event("PUT", f"{BASE}/{account_id}/Update", body), deps)
    assert res["statusCode"] == 200
    saved = repo.find_by_id(account_id)
    assert saved is not None
    assert saved.holder_name == "Ada B"
    assert saved.balance.to_float() == 9.0
    assert saved.email.value == "ada@x.com"
    assert [e.type for e in events.events] == ["AccountUpdated"]


def test_update_con_todos_los_campos() -> None:
    deps, repo, _ = _deps()
    account_id = _initiate(deps)["CurrentAccountNumber"]["Account"]
    body = {
        "CustomerReference": {"ItemInventoryType": "New"},
        "AssociationReference": {"ContactPoint": "new@x.com"},
        "AccountType": {"Currentaccounttypevalues": "BusinessCurrentAccount"},
        "AccountCurrency": "EUR",
    }
    res = route_bian(_event("PUT", f"{BASE}/{account_id}/Update", body), deps)
    assert res["statusCode"] == 200
    saved = repo.find_by_id(account_id)
    assert saved is not None
    assert (saved.holder_name, saved.email.value, saved.account_type) == (
        "New",
        "new@x.com",
        "BusinessCurrentAccount",
    )


@pytest.mark.parametrize(
    ("bian_status", "domain_status"),
    [("Enabled", "ACTIVE"), ("Disabled", "FROZEN"), ("Deleted", "CLOSED")],
)
def test_control_cambia_el_estado(bian_status: str, domain_status: str) -> None:
    deps, repo, _ = _deps()
    account_id = _initiate(deps)["CurrentAccountNumber"]["Account"]
    body = {"AccountStatus": {"Accountstatustypevalues": bian_status}}
    res = route_bian(_event("PUT", f"{BASE}/{account_id}/Control", body), deps)
    assert res["statusCode"] == 200
    assert json.loads(res["body"])["AccountStatus"]["Accountstatustypevalues"] == bian_status
    saved = repo.find_by_id(account_id)
    assert saved is not None
    assert saved.status.value == domain_status


@pytest.mark.parametrize(
    "body",
    [
        {},  # faltan campos requeridos
        {**INITIATE_BODY, "AccountType": {"Currentaccounttypevalues": "Otro"}},
        {**INITIATE_BODY, "AccountCurrency": "XXX"},
        {**INITIATE_BODY, "AccountBalance": {"BalanceEntry": "-1"}},
        {**INITIATE_BODY, "AccountBalance": {"BalanceEntry": "1.234"}},
        {**INITIATE_BODY, "AssociationReference": {"ContactPoint": "no-email"}},
        {**INITIATE_BODY, "CampoDesconocido": 1},
    ],
)
def test_initiate_invalido_devuelve_400(body: dict[str, Any]) -> None:
    deps, repo, _ = _deps()
    res = route_bian(_event("POST", f"{BASE}/Initiate", body), deps)
    assert res["statusCode"] == 400
    assert json.loads(res["body"])["code"] == "ACC-400-001"
    assert repo.search(AccountSearchCriteria(), 10) == []


def test_control_con_estado_no_soportado_devuelve_400() -> None:
    deps, repo, _ = _deps()
    repo.save(make_account("acc-1"))
    body = {"AccountStatus": {"Accountstatustypevalues": "Pending"}}
    res = route_bian(_event("PUT", f"{BASE}/acc-1/Control", body), deps)
    assert res["statusCode"] == 400


def test_json_invalido_devuelve_400() -> None:
    deps, _, _ = _deps()
    event = _event("POST", f"{BASE}/Initiate")
    event["body"] = "{no-json"
    assert route_bian(event, deps)["statusCode"] == 400


def test_body_base64_se_decodifica() -> None:
    deps, _, _ = _deps()
    event = _event("POST", f"{BASE}/Initiate")
    event["body"] = base64.b64encode(json.dumps(INITIATE_BODY).encode()).decode()
    event["isBase64Encoded"] = True
    assert route_bian(event, deps)["statusCode"] == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/accounts"),  # ruta REST: no pertenece al modulo BIAN
        ("GET", "/bian/v14/CurrentAccount/Initiate"),  # metodo incorrecto
        ("POST", "/bian/v14/CurrentAccount/Retrieve"),
        ("GET", "/bian/v14/CurrentAccount//Retrieve"),  # id vacio
        ("GET", "/bian/v14/CurrentAccount/x/Interest/1/Retrieve"),  # BQ no implementado
        ("GET", "/CurrentAccount/x/Retrieve"),  # sin prefijo de montaje
    ],
)
def test_rutas_no_expuestas_devuelven_404(method: str, path: str) -> None:
    deps, _, _ = _deps()
    res = route_bian(_event(method, path), deps)
    assert res["statusCode"] == 404
    assert json.loads(res["body"])["code"] == "ACC-404-000"


def test_match_route_resuelve_parametros() -> None:
    matched = match_route("PUT", "/bian/v14/CurrentAccount/abc-1/Control")
    assert matched is not None
    route, params = matched
    assert route.operation_id == "CurrentAccountFacility/Control"
    assert params == {"currentaccountid": "abc-1"}


def test_correlation_id_se_propaga_desde_header_o_request_context() -> None:
    deps, _, _ = _deps()
    path = f"{BASE}/nope/Retrieve"
    with_header = _event("GET", path, headers={"x-correlation-id": "corr-1"})
    assert route_bian(with_header, deps)["headers"]["X-Correlation-Id"] == "corr-1"
    from_ctx = _event("GET", path)
    from_ctx["requestContext"] = {"requestId": "req-9"}
    assert route_bian(from_ctx, deps)["headers"]["X-Correlation-Id"] == "req-9"
    bare = route_bian(_event("GET", path), deps)
    assert bare["headers"]["X-Correlation-Id"] == "unknown"
