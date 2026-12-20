"""Reglas de arquitectura (ARQ-O-017) como funciones que devuelven violaciones.

Cada regla devuelve una lista de mensajes (vacia = cumple). Asi los tests pueden
verificar tanto que el codigo real cumple como que la regla detecta incumplimientos.
Complementan los contratos de import-linter (`[tool.importlinter]` en pyproject.toml).
"""

from __future__ import annotations

import ast
import dataclasses
import importlib
import inspect
import pkgutil
import types
import typing
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import accounts
import accounts.domain
from accounts.domain.shared.ddd import AggregateRoot, Entity, ValueObject

SRC_ROOT = Path(next(iter(accounts.__path__)))
DOMAIN_ROOT = Path(next(iter(accounts.domain.__path__)))

FORBIDDEN_IN_DOMAIN = (
    "accounts.infrastructure",
    "accounts.application",
    "boto3",
    "botocore",
    "pydantic",
    "aws_lambda_powertools",
    "redis",
)

_PRIMITIVES: tuple[type, ...] = (str, int, float, bool, bytes, type(None), Decimal, date, datetime)
_CONTAINERS = (list, tuple, set, frozenset)


def domain_modules() -> list[types.ModuleType]:
    """Importa todos los modulos del paquete `accounts.domain`."""
    modules = [accounts.domain]
    for info in pkgutil.walk_packages(accounts.domain.__path__, prefix="accounts.domain."):
        modules.append(importlib.import_module(info.name))
    return modules


def domain_classes() -> list[type]:
    """Clases definidas en el dominio (no las importadas de otros modulos)."""
    found: list[type] = []
    for module in domain_modules():
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if obj.__module__ == module.__name__:
                found.append(obj)
    return found


def _subclasses_of(base: type) -> list[type]:
    return [c for c in domain_classes() if issubclass(c, base) and c is not base]


def unwrap(tp: object) -> list[object]:
    """Desenvuelve uniones/colecciones genericas a sus tipos concretos."""
    origin = typing.get_origin(tp)
    if origin is None:
        return [tp]
    if origin is typing.Union or origin is types.UnionType or origin in _CONTAINERS:
        return [leaf for arg in typing.get_args(tp) for leaf in unwrap(arg)]
    return [origin]


def _public_setters(cls: type) -> list[str]:
    return [
        name
        for name, member in vars(cls).items()
        if not name.startswith("_") and isinstance(member, property) and member.fset is not None
    ]


def check_value_object(cls: type) -> list[str]:
    """VO: dataclass frozen y sin setters publicos."""
    violations: list[str] = []
    params = getattr(cls, "__dataclass_params__", None)
    if not dataclasses.is_dataclass(cls) or params is None or not params.frozen:
        violations.append(f"{cls.__name__}: un ValueObject debe ser @dataclass(frozen=True)")
    violations.extend(f"{cls.__name__}.{n}: setter publico" for n in _public_setters(cls))
    return violations


def check_aggregate_root(cls: type) -> list[str]:
    """Raiz: sin setters publicos y sin referencias a otras raices (solo por ID)."""
    violations = [f"{cls.__name__}.{n}: setter publico" for n in _public_setters(cls)]
    hints: dict[str, object] = dict(typing.get_type_hints(cls))
    for name, member in vars(cls).items():
        if isinstance(member, property) and member.fget is not None:
            hints[name] = typing.get_type_hints(member.fget).get("return")
    for name, hint in hints.items():
        for leaf in unwrap(hint):
            if inspect.isclass(leaf) and issubclass(leaf, AggregateRoot):
                violations.append(f"{cls.__name__}.{name}: referencia a la raiz {leaf.__name__}")
    return violations


def check_repository_port(cls: type) -> list[str]:
    """Puerto *Repository: solo raices, primitivos, ids/VO y criterios (no entidades internas)."""
    violations: list[str] = []
    for name, func in inspect.getmembers(cls, inspect.isfunction):
        if name.startswith("_"):
            continue
        for hint_name, hint in typing.get_type_hints(func).items():
            for leaf in unwrap(hint):
                if not _is_allowed_in_repository(leaf):
                    violations.append(f"{cls.__name__}.{name}({hint_name}): tipo {leaf!r}")
    return violations


def _is_allowed_in_repository(leaf: object) -> bool:
    if not inspect.isclass(leaf):
        return False
    if issubclass(leaf, AggregateRoot):
        return True
    if issubclass(leaf, Entity):
        return False  # entidad interna (no raiz)
    return (
        leaf in _PRIMITIVES
        or issubclass(leaf, ValueObject)
        or leaf.__name__.endswith("Criteria")
    )


def _imports(path: Path) -> Iterable[tuple[str, tuple[str, ...]]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, ()
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module, tuple(a.name for a in node.names)


def _matches(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(prefix + ".")


def check_domain_isolation(domain_root: Path = DOMAIN_ROOT) -> list[str]:
    """El dominio no importa infraestructura, aplicacion ni frameworks."""
    violations: list[str] = []
    for path in sorted(domain_root.rglob("*.py")):
        for module, _ in _imports(path):
            if any(_matches(module, banned) for banned in FORBIDDEN_IN_DOMAIN):
                violations.append(f"{path.name}: importa {module}")
    return violations


def check_context_independence(domain_root: Path = DOMAIN_ROOT) -> list[str]:
    """Un contexto (`domain/<ctx>`) solo depende de si mismo y de `shared`."""
    violations: list[str] = []
    contexts = {p.name for p in domain_root.iterdir() if p.is_dir() and p.name != "shared"}
    contexts.discard("__pycache__")
    for context in sorted(contexts):
        for path in sorted((domain_root / context).rglob("*.py")):
            for module, _ in _imports(path):
                for other in contexts - {context}:
                    if _matches(module, f"accounts.domain.{other}"):
                        violations.append(f"{context}/{path.name}: importa el contexto {other}")
    return violations


def check_internal_entities_encapsulated(src_root: Path = SRC_ROOT) -> list[str]:
    """Entidades internas (Entity no raiz) no se usan fuera del paquete de su agregado."""
    internal = [c for c in _subclasses_of(Entity) if not issubclass(c, AggregateRoot)]
    violations: list[str] = []
    for cls in internal:
        aggregate_pkg = cls.__module__.rsplit(".", 1)[0]
        for path in sorted(src_root.rglob("*.py")):
            module_name = "accounts." + ".".join(path.relative_to(src_root).with_suffix("").parts)
            for imported, names in _imports(path):
                uses_cls = imported == cls.__module__ and cls.__name__ in names
                if uses_cls and not _matches(module_name, aggregate_pkg):
                    violations.append(f"{module_name}: usa la entidad interna {cls.__name__}")
    return violations


def value_objects() -> list[type]:
    return _subclasses_of(ValueObject)


def aggregate_roots() -> list[type]:
    return _subclasses_of(AggregateRoot)


def repository_ports() -> list[type]:
    return [c for c in domain_classes() if c.__name__.endswith("Repository")]
