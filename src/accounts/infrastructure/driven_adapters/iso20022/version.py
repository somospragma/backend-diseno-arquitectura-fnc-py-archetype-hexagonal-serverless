"""Version del mensaje camt.053 soportada por el perfil ISO 20022.

La 13 es la version por defecto; la 08 se mantiene para clientes CBPR+. Solo cambia el
namespace: los campos del subconjunto (ver docs/profiles.md) son iguales en ambas.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from enum import StrEnum

from accounts.domain.shared.errors import BusinessError

ENV_VAR = "ISO20022_CAMT053_VERSION"


class Camt053Version(StrEnum):
    V13 = "13"
    V08 = "08"


DEFAULT_VERSION = Camt053Version.V13


class Iso20022ConfigError(BusinessError):
    """Configuracion invalida del perfil ISO 20022 (falla al arranque, nunca en runtime)."""

    def __init__(self, message: str) -> None:
        super().__init__("ACC-500-020", message)


def namespace(version: Camt053Version) -> str:
    """Namespace oficial del XSD `camt.053.001.<version>`."""
    return f"urn:iso:std:iso:20022:tech:xsd:camt.053.001.{version.value}"


def load_version(env: Mapping[str, str] | None = None) -> Camt053Version:
    """Lee y valida `ISO20022_CAMT053_VERSION` (ausente => 13; solo `13` o `08`).

    Llamar al componer el adaptador (fail-fast). Un valor vacio o desconocido (`8`, `v13`)
    levanta `Iso20022ConfigError`.
    """
    source = os.environ if env is None else env
    raw = source.get(ENV_VAR)
    if raw is None:
        return DEFAULT_VERSION
    try:
        return Camt053Version(raw)
    except ValueError as err:
        allowed = ", ".join(v.value for v in Camt053Version)
        raise Iso20022ConfigError(f"Invalid {ENV_VAR}: expected one of {allowed}") from err
