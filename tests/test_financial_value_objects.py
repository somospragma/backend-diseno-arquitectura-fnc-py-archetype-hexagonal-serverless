"""Value objects financieros del shared kernel (por ejemplo; PBT en test_financial_properties)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from accounts.domain.shared.bic import Bic
from accounts.domain.shared.currency import MINOR_UNITS, CurrencyCode
from accounts.domain.shared.errors import DomainValidationError
from accounts.domain.shared.iban import Iban
from accounts.domain.shared.money import MonetaryAmount, decimal_scale

# IBAN de ejemplo publicos (mod 97 valido).
VALID_IBANS = [
    "GB82WEST12345698765432",
    "DE89370400440532013000",
    "FR1420041010050500013M02606",
    "ES9121000418450200051332",
    "NL91ABNA0417164300",
]


@pytest.mark.parametrize(("code", "digits"), [("USD", 2), ("JPY", 0), ("CLP", 0), ("KWD", 3)])
def test_currency_code_minor_units(code: str, digits: int) -> None:
    currency = CurrencyCode(code)
    assert currency.minor_units == digits
    assert str(currency) == code


@pytest.mark.parametrize("bad", ["usd", "US", "USDD", "XXX", "", "123", "ZZZ"])
def test_currency_code_invalido(bad: str) -> None:
    with pytest.raises(DomainValidationError):
        CurrencyCode(bad)


def test_tabla_de_monedas_incluye_las_de_3_y_0_decimales() -> None:
    for code in ("BHD", "KWD", "OMR", "JOD", "TND", "IQD", "LYD"):
        assert MINOR_UNITS[code] == 3
    for code in ("JPY", "KRW", "CLP"):
        assert MINOR_UNITS[code] == 0
    assert MINOR_UNITS["EUR"] == 2


def test_monetary_amount_respeta_la_escala_de_la_moneda() -> None:
    assert MonetaryAmount.of("10.25", "USD").amount == Decimal("10.25")
    assert MonetaryAmount.of(1000, "JPY").amount == Decimal(1000)
    assert MonetaryAmount.of(Decimal("1.234"), "KWD").amount == Decimal("1.234")
    assert MonetaryAmount.of("-5.00", "EUR").is_negative()
    assert not MonetaryAmount.of(0, "EUR").is_negative()


@pytest.mark.parametrize(
    ("amount", "currency"),
    [("10.5", "JPY"), ("1.001", "USD"), ("1.2345", "KWD"), ("NaN", "USD"), ("abc", "USD")],
)
def test_monetary_amount_invalido(amount: str, currency: str) -> None:
    with pytest.raises(DomainValidationError):
        MonetaryAmount.of(amount, currency)


def test_monetary_amount_rechaza_moneda_invalida_y_tipo_incorrecto() -> None:
    with pytest.raises(DomainValidationError):
        MonetaryAmount.of("1", "XXX")
    with pytest.raises(DomainValidationError):
        MonetaryAmount(1.5, CurrencyCode("USD"))  # type: ignore[arg-type]


def test_decimal_scale() -> None:
    assert decimal_scale(Decimal("1.50")) == 2
    assert decimal_scale(Decimal("1E+2")) == 0
    assert decimal_scale(Decimal(7)) == 0


@pytest.mark.parametrize("value", VALID_IBANS)
def test_iban_valido(value: str) -> None:
    assert Iban(value).value == value
    assert str(Iban(value)) == value


def test_iban_normaliza_espacios_y_mayusculas() -> None:
    iban = Iban("gb82 west 1234 5698 7654 32")
    assert iban.value == "GB82WEST12345698765432"
    assert iban.country == "GB"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "GB82",  # muy corto
        "GB82WEST12345698765433",  # digito de control incorrecto
        "1282WEST12345698765432",  # pais no alfabetico
        "GB8XWEST12345698765432",  # control no numerico
        "GB82WEST1234569876543!",  # caracter invalido
        "GB82" + "A" * 31,  # > 34 caracteres
    ],
)
def test_iban_invalido(bad: str) -> None:
    with pytest.raises(DomainValidationError):
        Iban(bad)


def test_iban_build_calcula_digitos_de_control() -> None:
    assert Iban.build("GB", "WEST12345698765432").value == "GB82WEST12345698765432"


@pytest.mark.parametrize("value", ["DEUTDEFF", "DEUTDEFF500", "NEDSZAJJXXX", "BCOECOBM"])
def test_bic_valido(value: str) -> None:
    assert Bic(value).value == value
    assert str(Bic(value)) == value


@pytest.mark.parametrize(
    "bad", ["", "DEUTDEF", "DEUTDEFF50", "deutdeff", "DEUT1EFF", "DEUTDEFF5000"]
)
def test_bic_invalido(bad: str) -> None:
    with pytest.raises(DomainValidationError):
        Bic(bad)
