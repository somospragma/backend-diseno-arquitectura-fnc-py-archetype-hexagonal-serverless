"""Tests de arquitectura (ARQ-O-017): inspeccionan el modelo y los imports del dominio."""

# Sin `from __future__ import annotations`: las clases locales de los tests negativos deben
# resolverse en `typing.get_type_hints`.
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Protocol

from accounts.domain.accounts.account.account import Account
from accounts.domain.shared.ddd import AggregateRoot, Entity, ValueObject
from tests import architecture_rules as rules

# ---- Reglas sobre el codigo real ----


def test_dominio_sin_dependencias_de_framework_ni_infraestructura() -> None:
    assert rules.check_domain_isolation() == []


def test_hay_value_objects_y_todos_son_inmutables() -> None:
    value_objects = rules.value_objects()
    assert Account not in value_objects
    assert len(value_objects) >= 8  # VO de cuenta + financieros + BalanceStatement
    violations = [v for vo in value_objects for v in rules.check_value_object(vo)]
    assert violations == []


def test_raices_de_agregado_sin_setters_publicos_ni_referencias_a_otras_raices() -> None:
    roots = rules.aggregate_roots()
    assert Account in roots
    assert [v for root in roots for v in rules.check_aggregate_root(root)] == []


def test_repositorios_solo_usan_raices_primitivos_vo_y_criterios() -> None:
    ports = rules.repository_ports()
    assert ports  # existe al menos AccountRepository
    assert [v for port in ports for v in rules.check_repository_port(port)] == []


def test_contextos_independientes() -> None:
    assert rules.check_context_independence() == []


def test_entidades_internas_no_se_usan_fuera_de_su_agregado() -> None:
    assert rules.check_internal_entities_encapsulated() == []


# ---- Las reglas detectan incumplimientos (el checker no es trivial) ----


def test_regla_vo_detecta_dataclass_mutable_y_setter() -> None:
    @dataclass
    class MutableVo(ValueObject):
        value: str

    class SetterVo(ValueObject):
        @property
        def value(self) -> str:
            return "x"

        @value.setter
        def value(self, new: str) -> None: ...

    assert rules.check_value_object(MutableVo)
    assert any("setter" in v for v in rules.check_value_object(SetterVo))


def test_regla_raiz_detecta_setter_y_referencia_a_otra_raiz() -> None:
    class Other(AggregateRoot[str]):
        pass

    class BadRoot(AggregateRoot[str]):
        other: Other

        @property
        def name(self) -> str:
            return "n"

        @name.setter
        def name(self, value: str) -> None: ...

    violations = rules.check_aggregate_root(BadRoot)
    assert any("setter" in v for v in violations)
    assert any("referencia a la raiz" in v for v in violations)


def test_regla_repositorio_detecta_entidad_interna_y_tipos_no_permitidos() -> None:
    class Inner(Entity[str]):
        pass

    class BadRepository(Protocol):
        def get(self, key: str) -> Inner: ...

        def other(self, key: str) -> dict[str, str]: ...

    violations = rules.check_repository_port(BadRepository)
    assert any("Inner" in v for v in violations)
    assert any("dict" in v for v in violations)


def test_regla_repositorio_acepta_colecciones_y_opcionales_de_raices() -> None:
    class GoodRepository(Protocol):
        def find(self, key: str) -> Account | None: ...

        def all(self, limit: int) -> list[Account]: ...

        def amount(self, key: str) -> Decimal: ...

    assert rules.check_repository_port(GoodRepository) == []


def test_unwrap_desenvuelve_uniones_y_colecciones() -> None:
    assert rules.unwrap(list[Account]) == [Account]
    assert rules.unwrap(Account | None) == [Account, type(None)]
    assert rules.unwrap(tuple[str, int]) == [str, int]
    assert rules.unwrap(dict[str, int]) == [dict]


def test_regla_aislamiento_detecta_imports_prohibidos(tmp_path: Path) -> None:
    (tmp_path / "bad.py").write_text("import boto3\nfrom accounts.infrastructure import x\n")
    (tmp_path / "ok.py").write_text("import json\nfrom dataclasses import dataclass\n")
    violations = rules.check_domain_isolation(tmp_path)
    assert len(violations) == 2
    assert all("bad.py" in v for v in violations)


def test_regla_contextos_detecta_dependencia_cruzada(tmp_path: Path) -> None:
    (tmp_path / "shared").mkdir()
    (tmp_path / "shared" / "kernel.py").write_text("X = 1\n")
    (tmp_path / "billing").mkdir()
    (tmp_path / "billing" / "uc.py").write_text("from accounts.domain.shared import kernel\n")
    (tmp_path / "accounts").mkdir()
    (tmp_path / "accounts" / "uc.py").write_text("import accounts.domain.billing.model\n")
    violations = rules.check_context_independence(tmp_path)
    assert violations == ["accounts/uc.py: importa el contexto billing"]

