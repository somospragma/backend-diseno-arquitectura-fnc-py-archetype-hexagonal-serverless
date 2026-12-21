from __future__ import annotations

from accounts.infrastructure.helpers.masking import mask_account, mask_email
from tests.fakes import make_account


def test_mask_email_conserva_dominio() -> None:
    assert mask_email("jane.doe@pragma.com") == "****@pragma.com"


def test_mask_email_sin_arroba_valida() -> None:
    assert mask_email("sin-arroba") == "****"
    assert mask_email("@nolocal.com") == "****"


def test_mask_account_enmascara_email() -> None:
    masked = mask_account(make_account(email="a@b.com", balance=1.0))
    assert masked.email == "****@b.com"
    assert masked.id == "acc-1"
    assert masked.balance == 1.0
    assert masked.status == "ACTIVE"
