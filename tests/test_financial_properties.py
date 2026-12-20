"""Propiedades (PBT, hypothesis) de los value objects financieros (PBT-02/03/07)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from accounts.domain.shared.bic import Bic
from accounts.domain.shared.currency import MINOR_UNITS, CurrencyCode
from accounts.domain.shared.errors import DomainValidationError
from accounts.domain.shared.iban import Iban
from accounts.domain.shared.money import MonetaryAmount, decimal_scale
from tests.strategies import bics, currency_codes, ibans, monetary_amounts


@given(ibans)
def test_todo_iban_generado_es_valido_y_normalizado(iban: Iban) -> None:
    assert Iban(iban.value) == iban
    assert iban.value == iban.value.upper()
    assert 15 <= len(iban.value) <= 34


@given(ibans, st.data())
def test_alterar_un_digito_invalida_el_iban(iban: Iban, data: st.DataObject) -> None:
    digit_positions = [i for i, ch in enumerate(iban.value) if ch.isdigit()]
    position = data.draw(st.sampled_from(digit_positions))
    original = iban.value[position]
    replacement = data.draw(st.sampled_from([d for d in "0123456789" if d != original]))
    altered = iban.value[:position] + replacement + iban.value[position + 1 :]
    with pytest.raises(DomainValidationError):
        Iban(altered)


@given(ibans)
def test_iban_con_espacios_y_minusculas_se_normaliza(iban: Iban) -> None:
    spaced = " ".join(iban.value[i : i + 4] for i in range(0, len(iban.value), 4)).lower()
    assert Iban(spaced) == iban


@given(bics)
def test_todo_bic_generado_es_valido(bic: Bic) -> None:
    assert Bic(bic.value) == bic
    assert len(bic.value) in (8, 11)


@given(currency_codes)
def test_currency_code_roundtrip_y_minor_units_acotados(currency: CurrencyCode) -> None:
    assert CurrencyCode(str(currency)) == currency
    assert currency.minor_units in (0, 2, 3)


@given(monetary_amounts())
def test_monetary_amount_respeta_la_escala_de_su_moneda(amount: MonetaryAmount) -> None:
    assert decimal_scale(amount.amount) <= amount.currency.minor_units
    assert MonetaryAmount.of(amount.amount, amount.currency.value) == amount


@given(currency_codes, st.integers(min_value=1, max_value=10**9))
def test_un_decimal_de_mas_escala_que_la_moneda_se_rechaza(
    currency: CurrencyCode, units: int
) -> None:
    too_precise = Decimal(units).scaleb(-(MINOR_UNITS[currency.value] + 1))
    with pytest.raises(DomainValidationError):
        MonetaryAmount(too_precise, currency)
