"""Adaptador ISO 20022 camt.053.001.13 (por defecto) o .08 (BankToCustomerStatement).

Un solo mapper parametrizado por version (`version.Camt053Version`): solo cambia el
namespace; los campos del subconjunto son estructuralmente iguales en ambas versiones.
La version por defecto es la 13; la 08 se mantiene para clientes CBPR+.

Capa anticorrupcion: traduce el value object de dominio `BalanceStatement` al subconjunto
minimo del mensaje y viceversa. El dominio NUNCA importa este modulo (contrato
import-linter). Etapa 1: ElementTree (stdlib) sobre el subconjunto; etapa 2 (clases
generadas con xsdata desde el XSD oficial) esta descrita en docs/profiles.md.

Campos: GrpHdr/MsgId, GrpHdr/CreDtTm, Stmt/Id, Stmt/CreDtTm, Stmt/Acct/Id/IBAN,
Stmt/Bal/Tp/CdOrPrtry/Cd = CLBD, Stmt/Bal/Amt@Ccy, Stmt/Bal/CdtDbtInd, Stmt/Bal/Dt/Dt.
"""

from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

from accounts.domain.accounts.balance_statement import BalanceStatement
from accounts.domain.accounts.ports.balance_statement import IBalanceStatementGateway
from accounts.domain.shared.currency import CurrencyCode
from accounts.domain.shared.errors import BusinessError
from accounts.domain.shared.iban import Iban
from accounts.domain.shared.money import MonetaryAmount
from accounts.infrastructure.driven_adapters.iso20022.version import (
    DEFAULT_VERSION,
    Camt053Version,
    load_version,
    namespace,
)

MAX35 = 35
CLOSING_BOOKED = "CLBD"
CREDIT = "CRDT"
DEBIT = "DBIT"
_XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8"?>\n'


class Iso20022FormatError(BusinessError):
    """El documento no es un camt.053 valido (para el subconjunto soportado)."""

    def __init__(self, message: str) -> None:
        super().__init__("ACC-422-020", message)


def _q(version: Camt053Version, tag: str) -> str:
    return f"{{{namespace(version)}}}{tag}"


def _add(
    parent: ET.Element, version: Camt053Version, tag: str, text: str | None = None
) -> ET.Element:
    element = ET.SubElement(parent, _q(version, tag))
    if text is not None:
        element.text = text
    return element


def to_xml(
    statement: BalanceStatement,
    *,
    message_id: str,
    created_at: datetime,
    version: Camt053Version = DEFAULT_VERSION,
) -> str:
    """Serializa el estado de cuenta a camt.053.001.<version> (saldo de cierre CLBD)."""
    if not 1 <= len(message_id) <= MAX35:
        raise Iso20022FormatError("Invalid MsgId: expected 1..35 characters (Max35Text)")
    created = created_at.isoformat()
    amount = statement.balance.amount

    def add(parent: ET.Element, tag: str, text: str | None = None) -> ET.Element:
        return _add(parent, version, tag, text)

    root = ET.Element(_q(version, "Document"))
    stmt_root = add(root, "BkToCstmrStmt")
    header = add(stmt_root, "GrpHdr")
    add(header, "MsgId", message_id)
    add(header, "CreDtTm", created)
    stmt = add(stmt_root, "Stmt")
    add(stmt, "Id", message_id)
    add(stmt, "CreDtTm", created)
    acct_id = add(add(stmt, "Acct"), "Id")
    add(acct_id, "IBAN", statement.account.value)
    bal = add(stmt, "Bal")
    add(add(add(bal, "Tp"), "CdOrPrtry"), "Cd", CLOSING_BOOKED)
    amt = add(bal, "Amt", format(abs(amount), "f"))
    amt.set("Ccy", statement.balance.currency.value)
    add(bal, "CdtDbtInd", DEBIT if amount < 0 else CREDIT)
    add(add(bal, "Dt"), "Dt", statement.statement_date.isoformat())
    # default_namespace= rechaza el atributo sin prefijo Ccy: se registra el namespace de la
    # version como prefijo vacio antes de serializar (registro global; Lambda procesa de a uno).
    ET.register_namespace("", namespace(version))
    return _XML_DECLARATION + ET.tostring(root, encoding="unicode")


def _required(parent: ET.Element, path: str, ns: dict[str, str]) -> ET.Element:
    found = parent.find(path, ns)
    if found is None:
        raise Iso20022FormatError(f"Missing element: {path}")
    return found


def _text(parent: ET.Element, path: str, ns: dict[str, str]) -> str:
    text = _required(parent, path, ns).text
    if text is None or not text.strip():
        raise Iso20022FormatError(f"Empty element: {path}")
    return text.strip()


def _closing_balance(stmt: ET.Element, ns: dict[str, str]) -> ET.Element:
    for bal in stmt.findall("n:Bal", ns):
        if _text(bal, "n:Tp/n:CdOrPrtry/n:Cd", ns) == CLOSING_BOOKED:
            return bal
    raise Iso20022FormatError("Missing closing booked balance (Bal/Tp/CdOrPrtry/Cd = CLBD)")


def from_xml(xml: str, version: Camt053Version = DEFAULT_VERSION) -> BalanceStatement:
    """Parsea un camt.053.001.<version> (subconjunto) a `BalanceStatement`.

    Estricto: un namespace distinto al de `version` (p. ej. un v08 leido como v13) se rechaza.
    """
    ns = {"n": namespace(version)}
    upper = xml.upper()
    if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
        raise Iso20022FormatError("DOCTYPE/ENTITY declarations are not allowed")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as err:
        raise Iso20022FormatError("Malformed XML") from err
    if root.tag != _q(version, "Document"):
        raise Iso20022FormatError(f"Unexpected root element or namespace: {root.tag}")
    stmt = _required(root, "n:BkToCstmrStmt/n:Stmt", ns)
    iban = _text(stmt, "n:Acct/n:Id/n:IBAN", ns)
    bal = _closing_balance(stmt, ns)
    amt = _required(bal, "n:Amt", ns)
    currency = amt.get("Ccy")
    if not currency:
        raise Iso20022FormatError("Missing attribute: Amt@Ccy")
    indicator = _text(bal, "n:CdtDbtInd", ns)
    if indicator not in (CREDIT, DEBIT):
        raise Iso20022FormatError(f"Invalid CdtDbtInd: {indicator}")
    try:
        value = Decimal(_text(bal, "n:Amt", ns))
        statement_date = date.fromisoformat(_text(bal, "n:Dt/n:Dt", ns))
    except (ArithmeticError, ValueError) as err:
        raise Iso20022FormatError("Invalid amount or date") from err
    signed = -value if indicator == DEBIT else value
    return BalanceStatement(
        account=Iban(iban),
        balance=MonetaryAmount(signed, CurrencyCode(currency)),
        statement_date=statement_date,
    )


class Camt053BalanceStatementGateway(IBalanceStatementGateway):
    """Implementa el puerto `IBalanceStatementGateway` emitiendo camt.053 (13 por defecto)."""

    def __init__(
        self,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
        version: Camt053Version | None = None,
    ) -> None:
        # Fail-fast: sin version inyectada se lee y valida ISO20022_CAMT053_VERSION al construir.
        self._version = version if version is not None else load_version()
        self._clock = clock or (lambda: datetime.now(UTC))
        # MsgId es Max35Text: uuid4().hex (32 caracteres) cabe; str(uuid4()) (36) no.
        self._id_factory = id_factory or (lambda: uuid.uuid4().hex)

    def emit(self, statement: BalanceStatement) -> str:
        return to_xml(
            statement,
            message_id=self._id_factory(),
            created_at=self._clock(),
            version=self._version,
        )
