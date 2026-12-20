"""Perfil ISO 20022: round-trip y validez XSD por propiedades (FIN-O-009/010), v13 y v08."""

from __future__ import annotations

from datetime import UTC, datetime
from xml.etree import ElementTree as ET

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from accounts.domain.accounts.balance_statement import BalanceStatement
from accounts.infrastructure.driven_adapters.iso20022.camt053 import (
    Iso20022FormatError,
    from_xml,
    to_xml,
)
from accounts.infrastructure.driven_adapters.iso20022.version import Camt053Version, namespace
from accounts.infrastructure.driven_adapters.iso20022.xsd_validator import (
    official_xsd_available,
    validate_xml,
    xsd_path_for,
)
from tests.strategies import balance_statements

NOW = datetime(2026, 5, 1, tzinfo=UTC)
versions = st.sampled_from(list(Camt053Version))
message_ids = st.text(alphabet="ABCDEF0123456789-", min_size=1, max_size=35)


@given(balance_statements, versions)
def test_roundtrip_dominio_xml_dominio(
    statement: BalanceStatement, version: Camt053Version
) -> None:
    xml = to_xml(statement, message_id="M", created_at=NOW, version=version)
    assert from_xml(xml, version) == statement


@given(balance_statements, message_ids, versions)
def test_el_xml_siempre_contiene_los_campos_minimos(
    statement: BalanceStatement, message_id: str, version: Camt053Version
) -> None:
    ns = {"n": namespace(version)}
    root = ET.fromstring(to_xml(statement, message_id=message_id, created_at=NOW, version=version))
    stmt = "n:BkToCstmrStmt/n:Stmt"
    assert root.tag == f"{{{ns['n']}}}Document"
    assert root.findtext("n:BkToCstmrStmt/n:GrpHdr/n:MsgId", namespaces=ns) == message_id
    assert root.findtext(f"{stmt}/n:Acct/n:Id/n:IBAN", namespaces=ns) == statement.account.value
    amt = root.find(f"{stmt}/n:Bal/n:Amt", ns)
    assert amt is not None
    assert amt.get("Ccy") == statement.balance.currency.value
    expected = "DBIT" if statement.balance.amount < 0 else "CRDT"
    assert root.findtext(f"{stmt}/n:Bal/n:CdtDbtInd", namespaces=ns) == expected
    stmt_date = root.findtext(f"{stmt}/n:Bal/n:Dt/n:Dt", namespaces=ns)
    assert stmt_date == statement.statement_date.isoformat()


@given(balance_statements, message_ids)
def test_un_documento_no_se_lee_con_el_namespace_de_la_otra_version(
    statement: BalanceStatement, message_id: str
) -> None:
    xml = to_xml(statement, message_id=message_id, created_at=NOW, version=Camt053Version.V08)
    with pytest.raises(Iso20022FormatError):
        from_xml(xml, Camt053Version.V13)


@pytest.mark.skipif(
    not all(official_xsd_available(xsd_path_for(v)) for v in Camt053Version),
    reason="XSD oficial no presente: ver docs/profiles.md",
)
@settings(max_examples=50)
@given(balance_statements, message_ids, versions)
def test_todo_xml_generado_valida_contra_el_xsd_oficial(
    statement: BalanceStatement, message_id: str, version: Camt053Version
) -> None:
    xml = to_xml(statement, message_id=message_id, created_at=NOW, version=version)
    assert validate_xml(xml, xsd_path_for(version)) == []
