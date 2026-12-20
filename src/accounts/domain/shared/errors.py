"""Jerarquia de errores de dominio (shared kernel).

Los handlers los traducen a estados HTTP / respuestas (RFC 7807-like). El dominio
nunca conoce codigos HTTP.
"""

from __future__ import annotations


class DomainError(Exception):
    """Error base de dominio. Cada subtipo aporta un codigo estable."""

    code: str = "ACC-500-000"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class BusinessError(DomainError):
    """Error de negocio (mapeable a 4xx)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class TechnicalError(DomainError):
    """Error tecnico (mapeable a 5xx); nunca expone detalle interno al cliente."""

    def __init__(self, code: str, message: str, cause: Exception | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.cause = cause


class DomainValidationError(DomainError):
    """Invariante de dominio violada al construir un value object o agregado.

    Usa el codigo de validacion del catalogo (ACC-400-001), el mismo que devuelve el
    borde HTTP ante un payload invalido; `to_problem` lo traduce a 400.
    """

    code = "ACC-400-001"
