"""Generadores hypothesis de dominio (reutilizables): valores validos, no primitivos sueltos."""

from __future__ import annotations

import string
from datetime import date
from decimal import Decimal

from hypothesis import strategies as st

from accounts.domain.accounts.balance_statement import BalanceStatement
from accounts.domain.shared.bic import Bic
from accounts.domain.shared.currency import MINOR_UNITS, CurrencyCode
from accounts.domain.shared.iban import Iban
from accounts.domain.shared.money import MonetaryAmount

_UPPER = string.ascii_uppercase
_ALNUM = string.ascii_uppercase + string.digits

currency_codes = st.sampled_from(sorted(MINOR_UNITS)).map(CurrencyCode)

# IBAN valido: pais de 2 letras + BBAN 11-30 alfanumerico, con digitos de control calculados.
ibans = st.builds(
    Iban.build,
    country=st.text(alphabet=_UPPER, min_size=2, max_size=2),
    bban=st.text(alphabet=_ALNUM, min_size=11, max_size=30),
)

bics = st.builds(
    lambda bank, country, location, branch: Bic(bank + country + location + branch),
    bank=st.text(alphabet=_UPPER, min_size=4, max_size=4),
    country=st.text(alphabet=_UPPER, min_size=2, max_size=2),
    location=st.text(alphabet=_ALNUM, min_size=2, max_size=2),
    branch=st.one_of(st.just(""), st.text(alphabet=_ALNUM, min_size=3, max_size=3)),
)


@st.composite
def monetary_amounts(draw: st.DrawFn) -> MonetaryAmount:
    """Importe con la escala de su moneda (0, 2 o 3 decimales segun ISO 4217)."""
    currency = draw(currency_codes)
    scale = currency.minor_units
    units = draw(st.integers(min_value=-(10**12), max_value=10**12))
    return MonetaryAmount(Decimal(units).scaleb(-scale), currency)


statement_dates = st.dates(min_value=date(2000, 1, 1), max_value=date(2099, 12, 31))

balance_statements = st.builds(
    BalanceStatement,
    account=ibans,
    balance=monetary_amounts(),
    statement_date=statement_dates,
)
