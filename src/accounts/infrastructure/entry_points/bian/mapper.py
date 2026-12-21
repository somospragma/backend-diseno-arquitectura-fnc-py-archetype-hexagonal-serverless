"""Mapper BIAN DTO <-> casos de uso / vistas de dominio (perfil BIAN, borrable).

Traduce el estado BIAN (Enabled/Disabled/Deleted) al del dominio y enmascara la PII en
las respuestas igual que el entry point REST.
"""

from __future__ import annotations

from decimal import Decimal

from accounts.domain.accounts.account.account import Account as DomainAccount
from accounts.domain.accounts.account.value_objects import AccountStatus
from accounts.domain.accounts.usecases.account_usecases import (
    CreateAccountInput,
    PatchAccountInput,
)
from accounts.infrastructure.entry_points.bian.dto import (
    ControlCurrentAccountFacilityDto,
    CurrentAccountFacilityDto,
    InitiateCurrentAccountFacilityDto,
    UpdateCurrentAccountFacilityDto,
)
from accounts.infrastructure.helpers.masking import mask_email

TWO_PLACES = Decimal("0.01")  # el saldo del agregado tiene escala maxima 2

STATUS_FROM_BIAN: dict[str, AccountStatus] = {
    "Enabled": AccountStatus.ACTIVE,
    "Disabled": AccountStatus.FROZEN,
    "Deleted": AccountStatus.CLOSED,
}
STATUS_TO_BIAN: dict[AccountStatus, str] = {v: k for k, v in STATUS_FROM_BIAN.items()}


def to_initiate_input(dto: InitiateCurrentAccountFacilityDto) -> CreateAccountInput:
    return CreateAccountInput(
        holder_name=dto.holder_name,
        email=dto.email,
        account_type=dto.account_type,
        initial_balance=dto.initial_balance,
    )


def to_update_input(dto: UpdateCurrentAccountFacilityDto) -> PatchAccountInput:
    return PatchAccountInput(
        holder_name=dto.holder_name,
        email=dto.email,
        account_type=dto.account_type,
        balance=dto.balance,
    )


def to_control_input(dto: ControlCurrentAccountFacilityDto) -> PatchAccountInput:
    return PatchAccountInput(status=STATUS_FROM_BIAN[dto.status])


def to_view(account: DomainAccount) -> CurrentAccountFacilityDto:
    """Vista BIAN de la cuenta (email enmascarado)."""
    return CurrentAccountFacilityDto.of(
        account_id=account.id.value,
        holder_name=account.holder_name,
        contact_point=mask_email(account.email.value),
        account_type=account.account_type,
        balance_entry=format(account.balance.amount.quantize(TWO_PLACES), "f"),
        status=STATUS_TO_BIAN[account.status],
    )
