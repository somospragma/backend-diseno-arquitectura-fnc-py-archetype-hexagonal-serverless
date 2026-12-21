"""DTOs del perfil BIAN v14 (Service Domain CurrentAccount, CR CurrentAccountFacility).

Subconjunto minimo de los schemas oficiales (`contracts/bian/CurrentAccount.yaml`) que el
dominio usa. Los nombres de campo son EXACTAMENTE los del YAML (PascalCase). Cada clase
declara `OFFICIAL_SCHEMA`: el schema oficial contra el que el test de contrato valida
sus propiedades (FIN-O-002/003).

Mapa de campos: CurrentAccountNumber.Account = id de la cuenta; CustomerReference
.ItemInventoryType = titular; AssociationReference.ContactPoint = email del titular
(PII, enmascarado en respuestas); AccountType.Currentaccounttypevalues = tipo;
AccountBalance.BalanceEntry = saldo; AccountStatus.Accountstatustypevalues = estado
(Enabled=ACTIVE, Disabled=FROZEN, Deleted=CLOSED). AccountCurrency se valida (ISO 4217)
pero NO se persiste: el agregado base no modela moneda (ver docs/bian.md).
"""

from __future__ import annotations

from decimal import Decimal
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from accounts.domain.shared.currency import MINOR_UNITS

# Subconjunto soportado del enum oficial Accountstatustypevalues (Proforma/Pending no aplican).
SupportedStatus = Literal["Enabled", "Disabled", "Deleted"]
AccountTypeValue = Literal[
    "BusinessCurrentAccount", "PersonalCurrentAccount", "StandardCurrentAccount"
]


class _Bian(BaseModel):
    model_config = ConfigDict(extra="forbid")

    OFFICIAL_SCHEMA: ClassVar[str]


def _check_currency(value: str | None) -> str | None:
    if value is not None and value not in MINOR_UNITS:
        raise ValueError("Invalid ISO 4217 currency code")
    return value


# ---- Tipos anidados ----


class AccountIdentificationDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "AccountIdentification"

    Account: str = Field(min_length=1, max_length=64)


class ItemInventoryDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "ItemInventory"

    ItemInventoryType: str = Field(min_length=1, max_length=120)


class PartyInputDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Party"

    ContactPoint: EmailStr


class PartyDto(_Bian):
    """Salida: el email viaja enmascarado, por eso no se valida como EmailStr."""

    OFFICIAL_SCHEMA: ClassVar[str] = "Party"

    ContactPoint: str


class AccountTypeInputDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Currentaccounttypevalues"

    Currentaccounttypevalues: AccountTypeValue


class AccountTypeDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Currentaccounttypevalues"

    Currentaccounttypevalues: str


class BalanceInputDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Balance"

    BalanceEntry: str = Field(pattern=r"^\d{1,15}(\.\d{1,2})?$")


class BalanceDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Balance"

    BalanceEntry: str
    CreditDebitIndicator: Literal["CRDT"] = "CRDT"


class AccountStatusInputDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Accountstatustypevalues"

    Accountstatustypevalues: SupportedStatus


class AccountStatusDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "Accountstatustypevalues"

    Accountstatustypevalues: str


# ---- Requests (un schema oficial por operacion) ----


class InitiateCurrentAccountFacilityDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "InitiateCurrentAccountFacility"

    CurrentAccountNumber: AccountIdentificationDto | None = None  # lo asigna el servicio
    CustomerReference: ItemInventoryDto
    AssociationReference: PartyInputDto
    AccountType: AccountTypeInputDto
    AccountCurrency: str | None = Field(default=None, min_length=3, max_length=3)
    AccountBalance: BalanceInputDto | None = None

    @field_validator("AccountCurrency")
    @classmethod
    def _validate_currency(cls, value: str | None) -> str | None:
        return _check_currency(value)

    # Accesores en terminos del dominio: el resto del codigo no depende de los nombres BIAN.
    @property
    def holder_name(self) -> str:
        return self.CustomerReference.ItemInventoryType

    @property
    def email(self) -> str:
        return str(self.AssociationReference.ContactPoint)

    @property
    def account_type(self) -> str:
        return self.AccountType.Currentaccounttypevalues

    @property
    def initial_balance(self) -> float:
        entry = self.AccountBalance.BalanceEntry if self.AccountBalance else "0"
        return float(Decimal(entry))


class UpdateCurrentAccountFacilityDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "UpdateCurrentAccountFacility"

    CustomerReference: ItemInventoryDto | None = None
    AssociationReference: PartyInputDto | None = None
    AccountType: AccountTypeInputDto | None = None
    AccountCurrency: str | None = Field(default=None, min_length=3, max_length=3)
    AccountBalance: BalanceInputDto | None = None

    @field_validator("AccountCurrency")
    @classmethod
    def _validate_currency(cls, value: str | None) -> str | None:
        return _check_currency(value)

    @property
    def holder_name(self) -> str | None:
        return self.CustomerReference.ItemInventoryType if self.CustomerReference else None

    @property
    def email(self) -> str | None:
        return str(self.AssociationReference.ContactPoint) if self.AssociationReference else None

    @property
    def account_type(self) -> str | None:
        return self.AccountType.Currentaccounttypevalues if self.AccountType else None

    @property
    def balance(self) -> float | None:
        if self.AccountBalance is None:
            return None
        return float(Decimal(self.AccountBalance.BalanceEntry))


class ControlCurrentAccountFacilityDto(_Bian):
    OFFICIAL_SCHEMA: ClassVar[str] = "ControlCurrentAccountFacility"

    AccountStatus: AccountStatusInputDto

    @property
    def status(self) -> str:
        return self.AccountStatus.Accountstatustypevalues


# ---- Response (misma forma para Initiate/Update/Control/Retrieve) ----

RESPONSE_OFFICIAL_SCHEMAS = (
    "InitiateCurrentAccountFacility",
    "UpdateCurrentAccountFacility",
    "ControlCurrentAccountFacility",
    "RetrieveCurrentAccountFacility",
)


class CurrentAccountFacilityDto(_Bian):
    # Se valida contra TODOS los schemas de RESPONSE_OFFICIAL_SCHEMAS.
    OFFICIAL_SCHEMA: ClassVar[str] = "RetrieveCurrentAccountFacility"

    CurrentAccountNumber: AccountIdentificationDto
    CustomerReference: ItemInventoryDto
    AssociationReference: PartyDto
    AccountType: AccountTypeDto
    AccountBalance: BalanceDto
    AccountStatus: AccountStatusDto

    @classmethod
    def of(
        cls,
        *,
        account_id: str,
        holder_name: str,
        contact_point: str,
        account_type: str,
        balance_entry: str,
        status: str,
    ) -> CurrentAccountFacilityDto:
        """Construye la vista a partir de primitivos ya traducidos por el mapper."""
        return cls(
            CurrentAccountNumber=AccountIdentificationDto(Account=account_id),
            CustomerReference=ItemInventoryDto(ItemInventoryType=holder_name),
            AssociationReference=PartyDto(ContactPoint=contact_point),
            AccountType=AccountTypeDto(Currentaccounttypevalues=account_type),
            AccountBalance=BalanceDto(BalanceEntry=balance_entry),
            AccountStatus=AccountStatusDto(Accountstatustypevalues=status),
        )
