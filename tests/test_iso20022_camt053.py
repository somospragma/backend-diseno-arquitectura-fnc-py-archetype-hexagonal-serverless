"""Perfil ISO 20022: mapper camt.053.001.13 (defecto) y .08 (ejemplos, FIN-O-009/010)."""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from accounts.domain.accounts.balance_statement import BalanceStatement
from accounts.domain.shared.errors import DomainValidationError
from accounts.domain.shared.iban import Iban
from accounts.domain.shared.money import MonetaryAmount
from accounts.infrastructure.driven_adapters.iso20022 import camt053
from accounts.infrastructure.driven_adapters.iso20022.camt053 import (
    Camt053BalanceStatementGateway,
    Iso20022FormatError,
    from_xml,
    to_xml,
)
from accounts.infrastructure.driven_adapters.iso20022.version import (
    DEFAULT_VERSION,
    ENV_VAR,
    Camt053Version,
    Iso20022ConfigError,
    load_version,
    namespace,
)
from accounts.infrastructure.driven_adapters.iso20022.xsd_validator import (
    CONTRACTS_DIR,
    official_xsd_available,
    validate_xml,
    xsd_path_for,
)

VERSIONS = list(Camt053Version)
NAMESPACE = namespace(DEFAULT_VERSION)
NS = {"n": NAMESPACE}
NOW = datetime(2026, 5, 1, 12, 30, tzinfo=UTC)
STATEMENT = BalanceStatement(
    account=Iban("GB82WEST12345698765432"),
    balance=MonetaryAmount.of("1234.50", "EUR"),
    statement_date=date(2026, 4, 30),
)


def _doc() -> ET.Element:
    return ET.fromstring(to_xml(STATEMENT, message_id="MSG-1", created_at=NOW))


def test_la_version_por_defecto_es_13() -> None:
    assert DEFAULT_VERSION is Camt053Version.V13
    assert NAMESPACE == "urn:iso:std:iso:20022:tech:xsd:camt.053.001.13"
    assert namespace(Camt053Version.V08) == "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"


def test_campos_minimos_y_namespace() -> None:
    root = _doc()
    assert root.tag == f"{{{NAMESPACE}}}Document"
    assert root.findtext("n:BkToCstmrStmt/n:GrpHdr/n:MsgId", namespaces=NS) == "MSG-1"
    assert root.findtext("n:BkToCstmrStmt/n:GrpHdr/n:CreDtTm", namespaces=NS) == NOW.isoformat()
    stmt = "n:BkToCstmrStmt/n:Stmt"
    assert root.findtext(f"{stmt}/n:Id", namespaces=NS) == "MSG-1"
    assert root.findtext(f"{stmt}/n:Acct/n:Id/n:IBAN", namespaces=NS) == "GB82WEST12345698765432"
    assert root.findtext(f"{stmt}/n:Bal/n:Tp/n:CdOrPrtry/n:Cd", namespaces=NS) == "CLBD"
    amt = root.find(f"{stmt}/n:Bal/n:Amt", NS)
    assert amt is not None
    assert amt.get("Ccy") == "EUR"
    assert amt.text == "1234.50"
    assert root.findtext(f"{stmt}/n:Bal/n:CdtDbtInd", namespaces=NS) == "CRDT"
    assert root.findtext(f"{stmt}/n:Bal/n:Dt/n:Dt", namespaces=NS) == "2026-04-30"


@pytest.mark.parametrize("version", VERSIONS)
def test_roundtrip_en_ambas_versiones_y_namespace_emitido(version: Camt053Version) -> None:
    xml = to_xml(STATEMENT, message_id="M", created_at=NOW, version=version)
    assert f'<Document xmlns="{namespace(version)}">' in xml
    assert from_xml(xml, version) == STATEMENT


@pytest.mark.parametrize(
    ("emitted", "expected"),
    [
        (Camt053Version.V08, Camt053Version.V13),
        (Camt053Version.V13, Camt053Version.V08),
    ],
)
def test_namespace_de_otra_version_se_rechaza(
    emitted: Camt053Version, expected: Camt053Version
) -> None:
    xml = to_xml(STATEMENT, message_id="M", created_at=NOW, version=emitted)
    with pytest.raises(Iso20022FormatError):
        from_xml(xml, expected)


@pytest.mark.parametrize("message_id", ["", "x" * 36])
def test_msgid_fuera_de_max35text_se_rechaza_al_serializar(message_id: str) -> None:
    with pytest.raises(Iso20022FormatError):
        to_xml(STATEMENT, message_id=message_id, created_at=NOW)


def test_xml_empieza_con_declaracion() -> None:
    assert to_xml(STATEMENT, message_id="M", created_at=NOW).startswith("<?xml version=")


def test_saldo_negativo_es_dbit_con_importe_absoluto() -> None:
    negative = BalanceStatement(
        STATEMENT.account, MonetaryAmount.of("-10.25", "USD"), STATEMENT.statement_date
    )
    xml = to_xml(negative, message_id="M", created_at=NOW)
    root = ET.fromstring(xml)
    assert root.findtext("n:BkToCstmrStmt/n:Stmt/n:Bal/n:CdtDbtInd", namespaces=NS) == "DBIT"
    assert root.findtext("n:BkToCstmrStmt/n:Stmt/n:Bal/n:Amt", namespaces=NS) == "10.25"
    assert from_xml(xml) == negative


def test_roundtrip_de_ejemplo() -> None:
    assert from_xml(to_xml(STATEMENT, message_id="M", created_at=NOW)) == STATEMENT


def test_gateway_emite_xml_con_reloj_e_id_inyectados() -> None:
    gateway = Camt053BalanceStatementGateway(clock=lambda: NOW, id_factory=lambda: "FIXED-ID")
    xml = gateway.emit(STATEMENT)
    assert "<MsgId>FIXED-ID</MsgId>" in xml
    assert from_xml(xml) == STATEMENT


def test_gateway_por_defecto_genera_id_y_fecha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_VAR, raising=False)
    xml = Camt053BalanceStatementGateway().emit(STATEMENT)
    assert f'xmlns="{namespace(Camt053Version.V13)}"' in xml
    assert from_xml(xml) == STATEMENT


def test_gateway_lee_la_version_del_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_VAR, "08")
    xml = Camt053BalanceStatementGateway(clock=lambda: NOW, id_factory=lambda: "ID").emit(STATEMENT)
    assert f'xmlns="{namespace(Camt053Version.V08)}"' in xml
    assert from_xml(xml, Camt053Version.V08) == STATEMENT


def test_gateway_con_version_invalida_falla_al_construir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_VAR, "99")
    with pytest.raises(Iso20022ConfigError):
        Camt053BalanceStatementGateway()


# ---- Configuracion de version (falla al arranque) ----
def test_load_version_ausente_devuelve_13() -> None:
    assert load_version({}) is Camt053Version.V13


@pytest.mark.parametrize(
    ("raw", "expected"), [("13", Camt053Version.V13), ("08", Camt053Version.V08)]
)
def test_load_version_acepta_13_y_08(raw: str, expected: Camt053Version) -> None:
    assert load_version({ENV_VAR: raw}) is expected


@pytest.mark.parametrize("raw", ["", "8", "v13", "14", "09", " 13"])
def test_load_version_invalida_falla(raw: str) -> None:
    with pytest.raises(Iso20022ConfigError) as info:
        load_version({ENV_VAR: raw})
    assert info.value.code == "ACC-500-020"
    assert ENV_VAR in str(info.value)


def test_load_version_usa_os_environ_por_defecto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_VAR, "08")
    assert load_version() is Camt053Version.V08


def _replace(xml: str, old: str, new: str) -> str:
    assert old in xml
    return xml.replace(old, new)


GOOD = to_xml(STATEMENT, message_id="M", created_at=NOW)


@pytest.mark.parametrize(
    "xml",
    [
        "<not-xml",
        '<!DOCTYPE foo [<!ENTITY x "y">]><Document/>',
        "<!entity x 'y'><a/>",
        "<Document xmlns='urn:otro'/>",
        _replace(GOOD, "<BkToCstmrStmt>", "<Other>").replace("</BkToCstmrStmt>", "</Other>"),
        _replace(GOOD, "<IBAN>GB82WEST12345698765432</IBAN>", "<IBAN> </IBAN>"),
        _replace(GOOD, "<Cd>CLBD</Cd>", "<Cd>OPBD</Cd>"),
        _replace(GOOD, ' Ccy="EUR"', ""),
        _replace(GOOD, "<CdtDbtInd>CRDT</CdtDbtInd>", "<CdtDbtInd>XXXX</CdtDbtInd>"),
        _replace(GOOD, ">1234.50<", ">no-es-numero<"),
        _replace(GOOD, "<Dt>2026-04-30</Dt>", "<Dt>30/04/2026</Dt>"),
    ],
)
def test_xml_invalido_se_rechaza(xml: str) -> None:
    with pytest.raises(Iso20022FormatError):
        from_xml(xml)


def test_valores_de_dominio_invalidos_se_rechazan_con_error_de_validacion() -> None:
    with pytest.raises(DomainValidationError):
        from_xml(_replace(GOOD, "GB82WEST12345698765432", "GB00WEST12345698765432"))
    with pytest.raises(DomainValidationError):
        from_xml(_replace(GOOD, 'Ccy="EUR"', 'Ccy="XXX"'))


def test_error_de_formato_expone_codigo_estable() -> None:
    with pytest.raises(Iso20022FormatError) as info:
        from_xml("<broken")
    assert info.value.code == "ACC-422-020"


def test_constantes_del_mensaje() -> None:
    assert camt053.CLOSING_BOOKED == "CLBD"
    assert camt053.CREDIT == "CRDT"
    assert camt053.DEBIT == "DBIT"


# ---- Validacion XSD (FIN-O-010) ----

_MIN_XSD = """<?xml version="1.0"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
           targetNamespace="urn:test" xmlns="urn:test" elementFormDefault="qualified">
  <xs:element name="Doc" type="xs:string"/>
</xs:schema>
"""


def test_validador_xsd_acepta_y_rechaza_con_un_xsd_minimo(tmp_path: Path) -> None:
    xsd = tmp_path / "min.xsd"
    xsd.write_text(_MIN_XSD, encoding="utf-8")
    assert validate_xml('<Doc xmlns="urn:test">ok</Doc>', xsd) == []
    errors = validate_xml('<Other xmlns="urn:test"/>', xsd)
    assert errors


def _requires_xsd(version: Camt053Version) -> None:
    if not official_xsd_available(xsd_path_for(version)):
        pytest.skip("XSD oficial no presente: ver docs/profiles.md")


@pytest.mark.parametrize("version", VERSIONS)
def test_xsd_oficial_valida_el_mensaje_generado(version: Camt053Version) -> None:
    _requires_xsd(version)
    xml = to_xml(STATEMENT, message_id="MSG-1", created_at=NOW, version=version)
    assert validate_xml(xml, xsd_path_for(version)) == []


@pytest.mark.parametrize("version", VERSIONS)
def test_xsd_oficial_valida_saldo_negativo(version: Camt053Version) -> None:
    _requires_xsd(version)
    negative = BalanceStatement(
        STATEMENT.account, MonetaryAmount.of("-10.25", "USD"), STATEMENT.statement_date
    )
    xml = to_xml(negative, message_id="M", created_at=NOW, version=version)
    assert validate_xml(xml, xsd_path_for(version)) == []


def _good(version: Camt053Version) -> str:
    return to_xml(STATEMENT, message_id="MSG-1", created_at=NOW, version=version)


@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("<MsgId>MSG-1</MsgId>", ""),  # falta GrpHdr/MsgId (obligatorio)
        (' Ccy="EUR"', ' Ccy="eur"'),  # moneda invalida (patron [A-Z]{3})
        (' Ccy="EUR"', ' Ccy="EURO"'),
        ("<CdtDbtInd>CRDT</CdtDbtInd>", "<CdtDbtInd>XXXX</CdtDbtInd>"),
        ("<Dt>2026-04-30</Dt>", "<Dt>30/04/2026</Dt>"),
    ],
)
def test_xsd_oficial_rechaza_xml_invalido(version: Camt053Version, old: str, new: str) -> None:
    _requires_xsd(version)
    xml = _replace(_good(version), old, new)
    assert validate_xml(xml, xsd_path_for(version))


def test_xsd_oficial_rechaza_namespace_de_otra_version() -> None:
    _requires_xsd(Camt053Version.V13)
    _requires_xsd(Camt053Version.V08)
    v08 = _good(Camt053Version.V08)
    v13 = _good(Camt053Version.V13)
    assert validate_xml(v08, xsd_path_for(Camt053Version.V13))
    assert validate_xml(v13, xsd_path_for(Camt053Version.V08))


def _declared_checksums() -> dict[str, str]:
    """Parsea `contracts/iso20022/SOURCE` (local -> sha256)."""
    text = (CONTRACTS_DIR / "SOURCE").read_text(encoding="utf-8")
    pairs = re.findall(r"local:\s*(\S+)\s+sha256:\s*([0-9a-f]{64})", text)
    return dict(pairs)


@pytest.mark.parametrize("version", VERSIONS)
def test_sha256_de_los_xsd_coincide_con_source(version: Camt053Version) -> None:
    xsd = xsd_path_for(version)
    declared = _declared_checksums()
    assert xsd.name in declared
    assert hashlib.sha256(xsd.read_bytes()).hexdigest() == declared[xsd.name]
    assert f'targetNamespace="{namespace(version)}"' in xsd.read_text(encoding="utf-8")


def test_official_xsd_available_para_ruta_inexistente(tmp_path: Path) -> None:
    assert official_xsd_available(tmp_path / "no-existe.xsd") is False
