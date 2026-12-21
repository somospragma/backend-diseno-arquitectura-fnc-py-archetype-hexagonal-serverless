"""CurrencyCode (ISO 4217): 3 letras mayusculas de una lista cerrada de codigos activos.

La tabla embebida incluye los minor units (digitos decimales) de cada moneda; los usa
`MonetaryAmount` para validar la escala maxima del importe.
"""

from __future__ import annotations

from dataclasses import dataclass

from accounts.domain.shared.ddd import ValueObject
from accounts.domain.shared.errors import DomainValidationError

# Formato "<codigo><minor units>": p. ej. "USD2", "JPY0", "KWD3".
_RAW_CODES = (
    "AED2 AFN2 ALL2 AMD2 ANG2 AOA2 ARS2 AUD2 AWG2 AZN2 BAM2 BBD2 BDT2 BGN2 BHD3 BIF0 BMD2 BND2 "
    "BOB2 BRL2 BSD2 BTN2 BWP2 BYN2 BZD2 CAD2 CDF2 CHF2 CLP0 CNY2 COP2 CRC2 CUP2 CVE2 CZK2 DJF0 "
    "DKK2 DOP2 DZD2 EGP2 ERN2 ETB2 EUR2 FJD2 FKP2 GBP2 GEL2 GHS2 GIP2 GMD2 GNF0 GTQ2 GYD2 HKD2 "
    "HNL2 HTG2 HUF2 IDR2 ILS2 INR2 IQD3 IRR2 ISK0 JMD2 JOD3 JPY0 KES2 KGS2 KHR2 KMF0 KPW2 KRW0 "
    "KWD3 KYD2 KZT2 LAK2 LBP2 LKR2 LRD2 LSL2 LYD3 MAD2 MDL2 MGA2 MKD2 MMK2 MNT2 MOP2 MRU2 MUR2 "
    "MVR2 MWK2 MXN2 MYR2 MZN2 NAD2 NGN2 NIO2 NOK2 NPR2 NZD2 OMR3 PAB2 PEN2 PGK2 PHP2 PKR2 PLN2 "
    "PYG0 QAR2 RON2 RSD2 RUB2 RWF0 SAR2 SBD2 SCR2 SDG2 SEK2 SGD2 SHP2 SLE2 SOS2 SRD2 SSP2 STN2 "
    "SVC2 SYP2 SZL2 THB2 TJS2 TMT2 TND3 TOP2 TRY2 TTD2 TWD2 TZS2 UAH2 UGX0 USD2 UYU2 UZS2 VED2 "
    "VND0 VUV0 WST2 XAF0 XCD2 XOF0 XPF0 YER2 ZAR2 ZMW2 ZWG2"
)

MINOR_UNITS: dict[str, int] = {token[:3]: int(token[3:]) for token in _RAW_CODES.split()}


@dataclass(frozen=True, slots=True)
class CurrencyCode(ValueObject):
    value: str

    def __post_init__(self) -> None:
        if self.value not in MINOR_UNITS:
            raise DomainValidationError(f"Invalid ISO 4217 currency code: {self.value!r}")

    @property
    def minor_units(self) -> int:
        """Digitos decimales maximos de la moneda (2 por defecto, 0 JPY/CLP..., 3 KWD...)."""
        return MINOR_UNITS[self.value]

    def __str__(self) -> str:
        return self.value
