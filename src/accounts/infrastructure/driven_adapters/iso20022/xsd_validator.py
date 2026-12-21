"""Validacion XSD (FIN-O-010) de documentos ISO 20022 camt.053 (versiones 13 y 08).

Los XSD oficiales viven versionados en `contracts/iso20022/` con su sha256 en
`contracts/iso20022/SOURCE` (ver contracts/iso20022/README.md). Se validan con `xmlschema`
(Python puro, sin binarios nativos). `xmlschema` vive en el grupo dev; si se valida en
runtime/produccion, moverlo a `dependencies`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import xmlschema

from accounts.infrastructure.driven_adapters.iso20022.version import (
    DEFAULT_VERSION,
    Camt053Version,
)

_PROJECT_ROOT = Path(__file__).resolve().parents[5]
CONTRACTS_DIR = _PROJECT_ROOT / "contracts" / "iso20022"


def xsd_path_for(version: Camt053Version) -> Path:
    """Ruta del XSD oficial `camt.053.001.<version>.xsd` versionado en el repo."""
    return CONTRACTS_DIR / f"camt.053.001.{version.value}.xsd"


DEFAULT_XSD = xsd_path_for(DEFAULT_VERSION)


def official_xsd_available(xsd_path: Path = DEFAULT_XSD) -> bool:
    return xsd_path.is_file()


@lru_cache(maxsize=4)
def _schema(xsd_path: Path) -> xmlschema.XMLSchema:
    return xmlschema.XMLSchema(str(xsd_path))


def validate_xml(xml: str, xsd_path: Path = DEFAULT_XSD) -> list[str]:
    """Devuelve la lista de errores de validacion (vacia = documento valido).

    Un XML mal formado levanta `xml.etree.ElementTree.ParseError`: el llamador que reciba
    XML no confiable debe tratarlo como invalido.
    """
    return [error.reason or str(error) for error in _schema(xsd_path).iter_errors(xml)]
