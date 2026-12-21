"""Test de contrato del perfil BIAN v14 (FIN-O-002, FIN-O-003, FIN-O-005).

Compara el modulo BIAN contra el contrato oficial fijado en `contracts/bian/`:
checksum, rutas/metodos/operationId, propiedades de los DTOs y canales de eventos.
"""

from __future__ import annotations

import hashlib
import inspect
import typing
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import BaseModel

from accounts.domain.accounts.account.events import AccountDeleted, AccountOpened, AccountUpdated
from accounts.infrastructure.entry_points.bian import dto as bian_dto
from accounts.infrastructure.entry_points.bian.bian_handler import MOUNT_PREFIX, ROUTES
from accounts.infrastructure.entry_points.bian.events import (
    CHANNEL_BY_EVENT_TYPE,
    CHANNEL_CREATED,
    CHANNEL_UPDATED,
    channel_for,
)

BIAN_DIR = Path(__file__).resolve().parents[1] / "contracts" / "bian"
CR_PREFIX = "CurrentAccountFacility/"
HTTP_METHODS = {"get", "put", "post", "delete", "patch"}


@cache
def _load(relative: str) -> dict[str, Any]:
    with (BIAN_DIR / relative).open(encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    assert isinstance(loaded, dict)
    return loaded


def _openapi() -> dict[str, Any]:
    return _load("CurrentAccount.yaml")


def _asyncapi() -> dict[str, Any]:
    return _load("asyncapi/CurrentAccount.yaml")


def _schema_props(name: str) -> dict[str, Any]:
    return dict(_openapi()["components"]["schemas"][name]["properties"])


def _dto_classes() -> list[type[BaseModel]]:
    return [
        cls
        for _, cls in inspect.getmembers(bian_dto, inspect.isclass)
        if issubclass(cls, BaseModel)
        and cls.__module__ == bian_dto.__name__
        and "OFFICIAL_SCHEMA" in vars(cls)
    ]


# ---- 1. Checksum (FIN-O-002) ----


def test_source_declara_el_commit_fijado() -> None:
    source = _load("SOURCE")
    assert source["commit"] == "d8f05a0ed600c6574f3d3bcaba031997900c03d8"
    assert source["release"] == "14.0.0"


def test_checksum_de_los_contratos_coincide_con_source() -> None:
    files = _load("SOURCE")["files"]
    assert {f["local"] for f in files} == {"CurrentAccount.yaml", "asyncapi/CurrentAccount.yaml"}
    for entry in files:
        digest = hashlib.sha256((BIAN_DIR / entry["local"]).read_bytes()).hexdigest()
        assert digest == entry["sha256"], f"{entry['local']}: contrato modificado"


# ---- 2. Rutas (FIN-O-003) ----


def test_cada_ruta_expuesta_existe_en_el_yaml_oficial() -> None:
    paths = _openapi()["paths"]
    assert ROUTES
    for route in ROUTES:
        assert route.template in paths, route.template
        operation = paths[route.template][route.method.lower()]
        assert operation["operationId"] == route.operation_id


def test_no_hay_rutas_extra_ni_faltantes_del_cr() -> None:
    official = {
        (path, method.upper(), op["operationId"])
        for path, item in _openapi()["paths"].items()
        for method, op in item.items()
        if method in HTTP_METHODS and op["operationId"].startswith(CR_PREFIX)
    }
    exposed = {(r.template, r.method, r.operation_id) for r in ROUTES}
    assert exposed == official
    assert len(exposed) == 4


def test_prefijo_de_montaje_documentado() -> None:
    assert MOUNT_PREFIX == "/bian/v14"
    assert all(not r.template.startswith(MOUNT_PREFIX) for r in ROUTES)


# ---- 3. Schemas ----


def test_hay_dtos_bian_con_schema_oficial_declarado() -> None:
    assert len(_dto_classes()) >= 10


def test_cada_propiedad_de_los_dtos_existe_en_el_schema_oficial() -> None:
    for cls in _dto_classes():
        schemas = (
            list(bian_dto.RESPONSE_OFFICIAL_SCHEMAS)
            if cls is bian_dto.CurrentAccountFacilityDto
            else [cls.OFFICIAL_SCHEMA]
        )
        for schema in schemas:
            official = _schema_props(schema)
            missing = set(cls.model_fields) - set(official)
            assert not missing, f"{cls.__name__} vs {schema}: propiedades inexistentes {missing}"


def _literal_values(annotation: object) -> set[str]:
    return {str(v) for v in typing.get_args(annotation)}


def test_valores_enum_soportados_son_subconjunto_del_oficial() -> None:
    status_enum = _schema_props("Accountstatustypevalues")["Accountstatustypevalues"]["enum"]
    type_enum = _schema_props("Currentaccounttypevalues")["Currentaccounttypevalues"]["enum"]
    assert _literal_values(bian_dto.SupportedStatus) <= {str(v).strip() for v in status_enum}
    assert _literal_values(bian_dto.AccountTypeValue) <= {str(v).strip() for v in type_enum}


# ---- 4. Eventos AsyncAPI ----


def test_canales_del_mapeo_existen_en_el_asyncapi_oficial() -> None:
    channels = _asyncapi()["channels"]
    for channel in CHANNEL_BY_EVENT_TYPE.values():
        assert channel in channels
        assert channels[channel]["address"] == channel


def test_mapeo_de_eventos_de_dominio_a_canales_bian() -> None:
    opened = AccountOpened.of("acc-1", datetime.now(UTC))
    updated = AccountUpdated.of("acc-1", opened.occurred_at)
    deleted = AccountDeleted.of("acc-1", opened.occurred_at)
    assert channel_for(opened) == CHANNEL_CREATED == "CurrentAccountFacility/Created"
    assert channel_for(updated) == CHANNEL_UPDATED == "CurrentAccountFacility/Updated"
    assert channel_for(deleted) is None


@pytest.mark.parametrize("channel", [CHANNEL_CREATED, CHANNEL_UPDATED])
def test_los_canales_existen_con_ese_nombre_exacto(channel: str) -> None:
    assert channel in _asyncapi()["channels"]
