"""Handler API Gateway del perfil BIAN v14 (SD CurrentAccount, CR CurrentAccountFacility).

Expone SOLO las 4 operaciones oficiales del CR bajo el prefijo de montaje `/bian/v14`:

- POST /CurrentAccount/Initiate                          (CurrentAccountFacility/Initiate)
- PUT  /CurrentAccount/{currentaccountid}/Update         (CurrentAccountFacility/Update)
- PUT  /CurrentAccount/{currentaccountid}/Control        (CurrentAccountFacility/Control)
- GET  /CurrentAccount/{currentaccountid}/Retrieve       (CurrentAccountFacility/Retrieve)

Reutiliza los mismos mecanismos que el entry point REST: casos de uso, Problem Details
(RFC 7807), headers de seguridad, enmascarado de PII, logger Powertools y correlation id.
Es un modulo opcional y borrable (ver docs/profiles.md); nada del nucleo lo importa.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from accounts.application.composition.container import UseCases, get_container
from accounts.domain.shared.errors import DomainError
from accounts.infrastructure.entry_points.bian.dto import (
    ControlCurrentAccountFacilityDto,
    InitiateCurrentAccountFacilityDto,
    UpdateCurrentAccountFacilityDto,
)
from accounts.infrastructure.entry_points.bian.mapper import (
    to_control_input,
    to_initiate_input,
    to_update_input,
    to_view,
)
from accounts.infrastructure.entry_points.http.response import (
    ApiResponse,
    ok,
    problem,
    to_problem,
)
from accounts.infrastructure.helpers.observability import logger

MOUNT_PREFIX = "/bian/v14"
PATH_PARAM = "currentaccountid"
CORRELATION_HEADER = "X-Correlation-Id"

Event = dict[str, Any]


@dataclass(frozen=True, slots=True)
class BianRoute:
    method: str
    template: str  # ruta OFICIAL (sin el prefijo de montaje)
    operation_id: str


ROUTES: tuple[BianRoute, ...] = (
    BianRoute("POST", "/CurrentAccount/Initiate", "CurrentAccountFacility/Initiate"),
    BianRoute("PUT", "/CurrentAccount/{currentaccountid}/Update", "CurrentAccountFacility/Update"),
    BianRoute(
        "PUT", "/CurrentAccount/{currentaccountid}/Control", "CurrentAccountFacility/Control"
    ),
    BianRoute(
        "GET", "/CurrentAccount/{currentaccountid}/Retrieve", "CurrentAccountFacility/Retrieve"
    ),
)


@dataclass(frozen=True, slots=True)
class BianDeps:
    use_cases: UseCases


def _match_template(template: str, path: str) -> dict[str, str] | None:
    expected = template.split("/")
    actual = path.split("/")
    if len(expected) != len(actual):
        return None
    params: dict[str, str] = {}
    for want, got in zip(expected, actual, strict=True):
        if want.startswith("{") and want.endswith("}"):
            if not got:
                return None
            params[want[1:-1]] = got
        elif want != got:
            return None
    return params


def match_route(method: str, path: str) -> tuple[BianRoute, dict[str, str]] | None:
    """Resuelve (ruta, parametros) para un metodo y path completo (con prefijo de montaje)."""
    if not path.startswith(MOUNT_PREFIX + "/"):
        return None
    relative = path[len(MOUNT_PREFIX) :]
    for route in ROUTES:
        params = _match_template(route.template, relative)
        if route.method == method and params is not None:
            return route, params
    return None


def _parse_body(event: Event) -> Any:
    body = event.get("body")
    if not body:
        return {}
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8")
    return json.loads(body)


def _correlation_id(event: Event) -> str:
    headers = {str(k).lower(): str(v) for k, v in (event.get("headers") or {}).items()}
    request_id = (event.get("requestContext") or {}).get("requestId")
    return headers.get(CORRELATION_HEADER.lower()) or str(request_id or "unknown")


def _initiate(uc: UseCases, _params: dict[str, str], event: Event) -> ApiResponse:
    dto = InitiateCurrentAccountFacilityDto.model_validate(_parse_body(event))
    return ok(to_view(uc.create.execute(to_initiate_input(dto))).model_dump())


def _update(uc: UseCases, params: dict[str, str], event: Event) -> ApiResponse:
    dto = UpdateCurrentAccountFacilityDto.model_validate(_parse_body(event))
    updated = uc.patch.execute(params[PATH_PARAM], to_update_input(dto))
    return ok(to_view(updated).model_dump())


def _control(uc: UseCases, params: dict[str, str], event: Event) -> ApiResponse:
    dto = ControlCurrentAccountFacilityDto.model_validate(_parse_body(event))
    controlled = uc.patch.execute(params[PATH_PARAM], to_control_input(dto))
    return ok(to_view(controlled).model_dump())


def _retrieve(uc: UseCases, params: dict[str, str], _event: Event) -> ApiResponse:
    return ok(to_view(uc.get.execute(params[PATH_PARAM])).model_dump())


_OPERATIONS: dict[str, Callable[[UseCases, dict[str, str], Event], ApiResponse]] = {
    "CurrentAccountFacility/Initiate": _initiate,
    "CurrentAccountFacility/Update": _update,
    "CurrentAccountFacility/Control": _control,
    "CurrentAccountFacility/Retrieve": _retrieve,
}


def route_bian(event: Event, deps: BianDeps) -> ApiResponse:
    method = str(event.get("httpMethod", "")).upper()
    path = str(event.get("path", ""))
    matched = match_route(method, path)
    if matched is None:
        return problem(404, "ACC-404-000", f"No route for {method} {path}")
    route, params = matched
    correlation_id = _correlation_id(event)
    logger.info(
        "bian request",
        extra={"operationId": route.operation_id, "correlationId": correlation_id},
    )
    try:
        response = _OPERATIONS[route.operation_id](deps.use_cases, params, event)
    except ValueError:  # ValidationError (pydantic) y JSONDecodeError son ValueError
        response = problem(400, "ACC-400-001", "Validation failed")
    except DomainError as err:
        response = to_problem(err)
    response["headers"][CORRELATION_HEADER] = correlation_id
    return response


def handler(event: Event, _context: object = None) -> ApiResponse:
    return route_bian(event, BianDeps(use_cases=get_container().use_cases))
