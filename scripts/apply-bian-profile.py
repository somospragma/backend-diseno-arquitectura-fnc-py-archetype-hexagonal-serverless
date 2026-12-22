#!/usr/bin/env python3
"""Aplica el perfil BIAN v14 al arquetipo python-serverless (opcion A, renombre).

Solo usa la libreria estandar. Debe ejecutarse sobre una COPIA del arquetipo: reescribe
archivos en sitio.

Que hace (ver docs/bian.md):
  1. Renombra el contexto `Accounts` -> `CurrentAccount` (paquete `domain/accounts` ->
     `domain/current_account`) y el agregado `Account` -> `CurrentAccountFacility` en
     paquetes, archivos e identificadores del dominio, casos de uso e infraestructura,
     con un mapa EXPLICITO de tokens (nunca un replace ciego de "Account").
  2. Deja el modulo BIAN (`entry_points/bian`) como entry point principal y elimina el
     entry point REST simple (salvo `--keep-rest`).
  3. Actualiza `docs/glosario.md` y `docs/bian.md`.
  4. Es idempotente (marcador `.bian-profile-applied`) y falla con un mensaje claro si no
     encuentra la estructura esperada.

Uso:
  python3 scripts/apply-bian-profile.py [--root DIR] [--dry-run] [--check] [--keep-rest]

  --dry-run    lista los cambios sin escribir nada.
  --check      solo verifica que la estructura esperada exista (o que el perfil ya este
               aplicado); no escribe. Codigo 0 = aplicable/aplicado, 2 = estructura invalida.
  --keep-rest  conserva el entry point REST (api_gateway_handler, http/dto, sus tests).

Tras aplicar: `uv run ruff check --fix --select I src tests && uv run ruff format src tests`
(el script no depende de ruff, por eso no reordena imports).
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

MARKER = ".bian-profile-applied"
SKIP_PARTS = {"__pycache__", ".venv", ".pytest_cache", ".mypy_cache", ".ruff_cache", "contracts"}
SCAN_ROOTS = ("src", "tests")
SCAN_FILES = ("pyproject.toml",)
SCAN_SUFFIXES = {".py", ".toml"}
# El test del propio script habla de los nombres viejos: no se reescribe (y se omite si aplicado).
SCAN_EXCLUDE = {"tests/test_apply_bian_profile.py"}

# El DTO BIAN usa nombres oficiales (p. ej. `AccountStatus`, `Account`) que NO deben renombrarse.
TOKEN_SKIP_FILES = {"src/accounts/infrastructure/entry_points/bian/dto.py"}

REST_FILES = (
    "src/accounts/infrastructure/entry_points/handlers/api_gateway_handler.py",
    "src/accounts/infrastructure/entry_points/http/dto.py",
    "tests/test_api_gateway_handler.py",
)

DOMAIN = "src/accounts/domain"
EXPECTED_FILES = (
    f"{DOMAIN}/accounts/account/account.py",
    f"{DOMAIN}/accounts/account/events.py",
    f"{DOMAIN}/accounts/usecases/account_usecases.py",
    f"{DOMAIN}/accounts/ports/account_repository.py",
    "src/accounts/infrastructure/entry_points/bian/bian_handler.py",
    "pyproject.toml",
    "docs/glosario.md",
    "docs/bian.md",
)

# Orden importa: de lo mas especifico a lo mas general.
PATH_REWRITES: tuple[tuple[str, str], ...] = (
    (
        r"accounts\.domain\.accounts\.account\.account\b",
        "accounts.domain.current_account.current_account_facility.current_account_facility",
    ),
    (
        r"accounts\.domain\.accounts\.account\b",
        "accounts.domain.current_account.current_account_facility",
    ),
    (
        r"accounts\.domain\.accounts\.usecases\.account_usecases\b",
        "accounts.domain.current_account.usecases.current_account_facility_usecases",
    ),
    (
        r"accounts\.domain\.accounts\.ports\.account_repository\b",
        "accounts.domain.current_account.ports.current_account_facility_repository",
    ),
    (r"accounts\.domain\.accounts\b", "accounts.domain.current_account"),
)

# Mapa explicito de identificadores EXACTOS (no se reemplaza "Account" a ciegas).
TOKENS: dict[str, str] = {
    "AccountOpened": "CurrentAccountFacilityInitiated",
    "AccountUpdated": "CurrentAccountFacilityUpdated",
    "AccountDeleted": "CurrentAccountFacilityDeleted",
    "AccountId": "CurrentAccountFacilityId",
    "AccountStatus": "CurrentAccountFacilityStatus",
    "IAccountRepository": "ICurrentAccountFacilityRepository",
    "AccountNotFoundError": "CurrentAccountFacilityNotFoundError",
    "AccountSearchCriteria": "CurrentAccountFacilitySearchCriteria",
    "CreateAccountUseCase": "InitiateCurrentAccountFacilityUseCase",
    "GetAccountUseCase": "RetrieveCurrentAccountFacilityUseCase",
    "UpdateAccountUseCase": "UpdateCurrentAccountFacilityUseCase",
    "PatchAccountUseCase": "PatchCurrentAccountFacilityUseCase",
    "DeleteAccountUseCase": "DeleteCurrentAccountFacilityUseCase",
    "SearchAccountsUseCase": "SearchCurrentAccountFacilitiesUseCase",
    "CreateAccountInput": "InitiateCurrentAccountFacilityInput",
    "ReplaceAccountInput": "ReplaceCurrentAccountFacilityInput",
    "PatchAccountInput": "PatchCurrentAccountFacilityInput",
    "Account": "CurrentAccountFacility",
}

# No tocar: nombres entre comillas, atributos (`x.Account`), kwargs (`Account=`) ni campos
# DTO (`Account: str`).
_ALTERNATIVES = "|".join(sorted(TOKENS, key=len, reverse=True))
TOKEN_PATTERN = re.compile(r"(?<![\w\"'.])(" + _ALTERNATIVES + r")(?![\w\"'=]|:\s*str\b)")

# Renombres fisicos, en este orden (los archivos antes que los directorios que los contienen).
RENAMES: tuple[tuple[str, str], ...] = (
    (
        f"{DOMAIN}/accounts/account/account.py",
        f"{DOMAIN}/accounts/account/current_account_facility.py",
    ),
    (
        f"{DOMAIN}/accounts/usecases/account_usecases.py",
        f"{DOMAIN}/accounts/usecases/current_account_facility_usecases.py",
    ),
    (
        f"{DOMAIN}/accounts/ports/account_repository.py",
        f"{DOMAIN}/accounts/ports/current_account_facility_repository.py",
    ),
    (f"{DOMAIN}/accounts/account", f"{DOMAIN}/accounts/current_account_facility"),
    (f"{DOMAIN}/accounts", f"{DOMAIN}/current_account"),
)

NOT_APPLIED_LINE = "**Perfil BIAN aplicado**: NO"
APPLIED_LINE = "**Perfil BIAN aplicado**: SI"

GLOSSARY_SECTION = """
## Equivalencias tras aplicar el perfil BIAN (`scripts/apply-bian-profile.py`)

| Ejemplo base | Perfil BIAN v14 |
|---|---|
| Contexto `Accounts` (`domain/accounts`) | Service Domain `CurrentAccount` (`domain/current_account`) |
| Agregado `Account` | Control Record `CurrentAccountFacility` |
| `AccountOpened` / `AccountUpdated` / `AccountDeleted` | `CurrentAccountFacilityInitiated` / `...Updated` / `...Deleted` |
| `CreateAccountUseCase` | `InitiateCurrentAccountFacilityUseCase` (`/Initiate`) |
| `GetAccountUseCase` | `RetrieveCurrentAccountFacilityUseCase` (`/Retrieve`) |
| `UpdateAccountUseCase` / `PatchAccountUseCase` | `UpdateCurrentAccountFacilityUseCase` / `PatchCurrentAccountFacilityUseCase` (`/Update`, `/Control`) |
"""


class ProfileError(Exception):
    """Estructura inesperada: el mensaje explica que falta."""


@dataclass
class Plan:
    rewrites: dict[Path, str] = field(default_factory=dict)  # archivo -> contenido nuevo
    counts: dict[Path, int] = field(default_factory=dict)
    deletions: list[Path] = field(default_factory=list)
    renames: list[tuple[Path, Path]] = field(default_factory=list)

    def lines(self, root: Path) -> list[str]:
        out = [
            f"REWRITE {_rel(p, root)} ({self.counts.get(p, 0)} reemplazos)" for p in self.rewrites
        ]
        out += [f"DELETE  {_rel(p, root)}" for p in self.deletions]
        out += [f"RENAME  {_rel(a, root)} -> {_rel(b, root)}" for a, b in self.renames]
        return out


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _skipped(path: Path, root: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.relative_to(root).parts)


def _candidate_files(root: Path) -> list[Path]:
    files: list[Path] = [root / name for name in SCAN_FILES if (root / name).is_file()]
    for base in SCAN_ROOTS:
        for path in sorted((root / base).rglob("*")):
            if (
                path.is_file()
                and path.suffix in SCAN_SUFFIXES
                and not _skipped(path, root)
                and _rel(path, root) not in SCAN_EXCLUDE
            ):
                files.append(path)
    return files


def rewrite_text(text: str, *, tokens: bool = True) -> tuple[str, int]:
    """Aplica los renombres de rutas de modulo y (opcional) de identificadores."""
    total = 0
    for pattern, replacement in PATH_REWRITES:
        text, n = re.subn(pattern, replacement, text)
        total += n
    if tokens:
        text, n = TOKEN_PATTERN.subn(lambda m: TOKENS[m.group(1)], text)
        total += n
    return text, total


def check_structure(root: Path) -> None:
    missing = [name for name in EXPECTED_FILES if not (root / name).is_file()]
    if missing:
        raise ProfileError(
            "No se encontro la estructura esperada del arquetipo python-serverless "
            f"en {root}. Faltan: {', '.join(missing)}. "
            "Ejecuta el script sobre una copia SIN modificar del arquetipo."
        )
    bian_doc = (root / "docs/bian.md").read_text(encoding="utf-8")
    if NOT_APPLIED_LINE not in bian_doc:
        raise ProfileError(f"docs/bian.md no contiene la linea esperada: '{NOT_APPLIED_LINE}'")


def is_applied(root: Path) -> bool:
    return (root / MARKER).is_file()


def build_plan(root: Path, *, keep_rest: bool) -> Plan:
    plan = Plan()
    deleted: set[Path] = set()
    if not keep_rest:
        deleted = {root / name for name in REST_FILES if (root / name).exists()}
    for path in _candidate_files(root):
        if path in deleted:
            continue
        relative = path.relative_to(root).as_posix()
        original = path.read_text(encoding="utf-8")
        updated, count = rewrite_text(original, tokens=relative not in TOKEN_SKIP_FILES)
        if updated != original:
            plan.rewrites[path] = updated
            plan.counts[path] = count
    plan.deletions = sorted(deleted)
    plan.renames = [(root / src, root / dst) for src, dst in RENAMES]

    glossary = root / "docs/glosario.md"
    glossary_text = glossary.read_text(encoding="utf-8").rstrip("\n")
    plan.rewrites[glossary] = glossary_text + "\n" + GLOSSARY_SECTION
    plan.counts[glossary] = 1
    bian_doc = root / "docs/bian.md"
    plan.rewrites[bian_doc] = (
        bian_doc.read_text(encoding="utf-8").replace(NOT_APPLIED_LINE, APPLIED_LINE)
    )
    plan.counts[bian_doc] = 1
    return plan


def apply_plan(root: Path, plan: Plan) -> None:
    for path, content in plan.rewrites.items():
        path.write_text(content, encoding="utf-8")
    for path in plan.deletions:
        path.unlink()
    for src, dst in plan.renames:
        shutil.move(str(src), str(dst))
    (root / MARKER).write_text(
        "Perfil BIAN v14 aplicado por scripts/apply-bian-profile.py\n", encoding="utf-8"
    )


def run(root: Path, *, dry_run: bool, check: bool, keep_rest: bool) -> int:
    if is_applied(root):
        print(f"El perfil BIAN ya esta aplicado en {root} (marcador {MARKER}); sin cambios.")
        return 0
    try:
        check_structure(root)
        if (root / DOMAIN / "current_account").exists():
            raise ProfileError(
                "Existe domain/current_account pero falta el marcador "
                f"{MARKER}: estado inconsistente, restaura una copia limpia."
            )
        if check:
            print(f"OK: estructura aplicable en {root}.")
            return 0
        plan = build_plan(root, keep_rest=keep_rest)
    except ProfileError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 2
    prefix = "[dry-run] " if dry_run else ""
    for line in plan.lines(root):
        print(prefix + line)
    if dry_run:
        print(f"[dry-run] {len(plan.rewrites)} archivos a reescribir; no se escribio nada.")
        return 0
    apply_plan(root, plan)
    print(f"Perfil BIAN aplicado en {root}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aplica el perfil BIAN v14 (renombre).")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--dry-run", action="store_true", help="lista los cambios sin escribir")
    parser.add_argument("--check", action="store_true", help="solo verifica la estructura")
    parser.add_argument("--keep-rest", action="store_true", help="conserva el entry point REST")
    args = parser.parse_args(argv)
    return run(
        args.root.resolve(), dry_run=args.dry_run, check=args.check, keep_rest=args.keep_rest
    )


if __name__ == "__main__":
    sys.exit(main())
