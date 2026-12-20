"""Prueba de `scripts/apply-bian-profile.py` sobre una COPIA temporal del arquetipo.

Verifica: dry-run sin escritura, renombre completo, imports resueltos, sintaxis valida,
idempotencia y errores claros. (El paso de CI `bian-profile` ademas ejecuta ruff, mypy y
pytest sobre el resultado.)
"""

from __future__ import annotations

import ast
import importlib.util
import re
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "apply-bian-profile.py"
MARKER = ".bian-profile-applied"

pytestmark = pytest.mark.skipif(
    (ROOT / MARKER).exists(), reason="Perfil BIAN ya aplicado en este arbol"
)

BIAN_DTO = "src/accounts/infrastructure/entry_points/bian/dto.py"
NEW_AGGREGATE = (
    "src/accounts/domain/current_account/current_account_facility/current_account_facility.py"
)


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("apply_bian_profile", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["apply_bian_profile"] = module  # necesario para @dataclass
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def script() -> ModuleType:
    return _load_script()


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    target = tmp_path / "archetype"
    shutil.copytree(
        ROOT,
        target,
        ignore=shutil.ignore_patterns(
            ".venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".coverage"
        ),
    )
    return target


def _snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _python_files(root: Path) -> list[Path]:
    return sorted(p for base in ("src", "tests") for p in (root / base).rglob("*.py"))


def _resolve(root: Path, module: str) -> Path | None:
    for base in (root / "src", root):
        target = base.joinpath(*module.split("."))
        if (target / "__init__.py").is_file():
            return target / "__init__.py"
        if target.with_suffix(".py").is_file():
            return target.with_suffix(".py")
    return None


def _is_defined(text: str, name: str) -> bool:
    pattern = rf"^(?:(?:class|def|type)\s+{name}\b|{name}\s*(?::[^=\n]+)?=)"
    return re.search(pattern, text, re.MULTILINE) is not None


def _assert_imports_resolve(root: Path) -> None:
    for path in _python_files(root):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ImportFrom) or not node.module or node.level:
                continue
            if node.module.split(".")[0] not in ("accounts", "tests"):
                continue
            resolved = _resolve(root, node.module)
            where = f"{path.relative_to(root)}: from {node.module}"
            assert resolved is not None, f"{where}: modulo inexistente"
            text = resolved.read_text(encoding="utf-8")
            for alias in node.names:
                submodule = resolved.parent / alias.name
                is_package_member = resolved.name == "__init__.py" and (
                    submodule.is_dir() or submodule.with_suffix(".py").is_file()
                )
                assert is_package_member or _is_defined(text, alias.name), (
                    f"{where} import {alias.name}: no definido"
                )


# ---- rewrite_text (mapa explicito de tokens) ----


def test_tokens_exactos_se_renombran(script: ModuleType) -> None:
    text = "from x import Account, AccountId, CreateAccountUseCase\nacc: Account = Account.open()\n"
    new, count = script.rewrite_text(text)
    assert "CurrentAccountFacility, CurrentAccountFacilityId" in new
    assert "InitiateCurrentAccountFacilityUseCase" in new
    assert "acc: CurrentAccountFacility = CurrentAccountFacility.open()" in new
    assert count == 5


@pytest.mark.parametrize(
    "text",
    [
        'dto = {"Account": 1}',  # nombre BIAN entre comillas
        "    Account: str = Field()",  # campo DTO oficial
        "obj.Account",  # atributo
        "Dto(Account=x)",  # kwarg
        "AccountDynamoRepository",  # identificador distinto
        "MaskedAccount",
        "AccountCreated",  # tipo de evento: contrato de mensajes
        '"AccountCreated"',
    ],
)
def test_tokens_no_exactos_no_se_tocan(script: ModuleType, text: str) -> None:
    assert script.rewrite_text(text)[0] == text


def test_rutas_de_modulo_se_renombran_de_lo_especifico_a_lo_general(script: ModuleType) -> None:
    text = (
        "from accounts.domain.accounts.account.account import Account\n"
        "from accounts.domain.accounts.account.events import AccountOpened\n"
        "from accounts.domain.accounts.usecases.account_usecases import X\n"
        "from accounts.domain.accounts.ports.account_repository import Y\n"
        "from accounts.domain.accounts.criteria import Z\n"
        'modules = ["accounts.domain.accounts"]\n'
        "from accounts.domain.shared.ddd import W\n"
    )
    new, _ = script.rewrite_text(text, tokens=False)
    aggregate_module = "accounts.domain.current_account.current_account_facility"
    assert f"{aggregate_module}.current_account_facility" in new
    assert f"{aggregate_module}.events" in new
    assert "accounts.domain.current_account.usecases.current_account_facility_usecases" in new
    assert "accounts.domain.current_account.ports.current_account_facility_repository" in new
    assert "accounts.domain.current_account.criteria" in new
    assert '["accounts.domain.current_account"]' in new
    assert "accounts.domain.shared.ddd" in new
    assert "accounts.domain.accounts" not in new


# ---- Ejecucion del script ----


def test_dry_run_lista_cambios_y_no_escribe(
    script: ModuleType, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(copy)
    assert script.main(["--root", str(copy), "--dry-run"]) == 0
    assert _snapshot(copy) == before
    out = capsys.readouterr().out
    assert "[dry-run] REWRITE" in out
    assert "[dry-run] DELETE  src/accounts/infrastructure/entry_points/handlers/api_gateway" in out
    rename = "[dry-run] RENAME  src/accounts/domain/accounts -> src/accounts/domain/current_account"
    assert rename in out


def test_check_acepta_estructura_valida_sin_escribir(script: ModuleType, copy: Path) -> None:
    before = _snapshot(copy)
    assert script.main(["--root", str(copy), "--check"]) == 0
    assert _snapshot(copy) == before


def test_aplica_el_perfil_completo(script: ModuleType, copy: Path) -> None:
    original_dto = (copy / BIAN_DTO).read_bytes()
    assert script.main(["--root", str(copy)]) == 0

    domain = copy / "src/accounts/domain"
    assert (copy / NEW_AGGREGATE).is_file()
    assert not (domain / "accounts").exists()
    for name in ("events.py", "errors.py", "value_objects.py"):
        assert (domain / "current_account/current_account_facility" / name).is_file()
    assert (domain / "current_account/usecases/current_account_facility_usecases.py").is_file()
    assert (domain / "current_account/ports/current_account_facility_repository.py").is_file()
    assert (domain / "shared/ddd.py").is_file()  # el shared kernel no se renombra
    assert (copy / MARKER).is_file()

    for name in script.REST_FILES:
        assert not (copy / name).exists(), name
    assert (copy / "src/accounts/infrastructure/entry_points/bian/bian_handler.py").is_file()
    assert (copy / BIAN_DTO).read_bytes() == original_dto  # nombres oficiales intactos


def test_resultado_es_sintacticamente_valido_con_imports_resueltos(
    script: ModuleType, copy: Path
) -> None:
    assert script.main(["--root", str(copy)]) == 0
    for path in _python_files(copy):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    _assert_imports_resolve(copy)


def test_no_quedan_nombres_viejos_ni_se_rompe_el_contrato_de_mensajes(
    script: ModuleType, copy: Path
) -> None:
    assert script.main(["--root", str(copy)]) == 0
    for path in _python_files(copy):
        relative = path.relative_to(copy).as_posix()
        if relative in script.TOKEN_SKIP_FILES or relative == "tests/test_apply_bian_profile.py":
            continue
        text = path.read_text(encoding="utf-8")
        assert script.TOKEN_PATTERN.search(text) is None, relative
        assert "accounts.domain.accounts" not in text, relative
    events = (copy / NEW_AGGREGATE).parent / "events.py"
    text = events.read_text(encoding="utf-8")
    assert "class CurrentAccountFacilityInitiated" in text
    assert 'TYPE: ClassVar[str] = "AccountCreated"' in text  # tipo estable de mensaje
    pyproject = (copy / "pyproject.toml").read_text(encoding="utf-8")
    assert "accounts.domain.current_account" in pyproject
    assert "accounts.domain.accounts" not in pyproject


def test_actualiza_glosario_y_doc_bian(script: ModuleType, copy: Path) -> None:
    assert script.main(["--root", str(copy)]) == 0
    assert "**Perfil BIAN aplicado**: SI" in (copy / "docs/bian.md").read_text(encoding="utf-8")
    glossary = (copy / "docs/glosario.md").read_text(encoding="utf-8")
    assert "Equivalencias tras aplicar el perfil BIAN" in glossary
    assert "CurrentAccountFacility" in glossary


def test_es_idempotente(
    script: ModuleType, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert script.main(["--root", str(copy)]) == 0
    after_first = _snapshot(copy)
    capsys.readouterr()
    assert script.main(["--root", str(copy)]) == 0
    assert "ya esta aplicado" in capsys.readouterr().out
    assert _snapshot(copy) == after_first
    assert script.main(["--root", str(copy), "--check"]) == 0


def test_keep_rest_conserva_el_entry_point_rest_renombrado(script: ModuleType, copy: Path) -> None:
    assert script.main(["--root", str(copy), "--keep-rest"]) == 0
    handler = copy / "src/accounts/infrastructure/entry_points/handlers/api_gateway_handler.py"
    assert handler.is_file()
    assert "CurrentAccountFacilityStatus" in handler.read_text(encoding="utf-8")
    assert (copy / "tests/test_api_gateway_handler.py").is_file()
    _assert_imports_resolve(copy)


def test_falla_con_mensaje_claro_si_falta_la_estructura(
    script: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert script.main(["--root", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "No se encontro la estructura esperada" in err
    assert "account_usecases.py" in err
    assert script.main(["--root", str(tmp_path), "--check"]) == 2


def test_falla_si_el_doc_bian_no_tiene_la_linea_esperada(
    script: ModuleType, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = copy / "docs/bian.md"
    doc.write_text(doc.read_text(encoding="utf-8").replace(script.NOT_APPLIED_LINE, "x"))
    assert script.main(["--root", str(copy)]) == 2
    assert "no contiene la linea esperada" in capsys.readouterr().err


def test_falla_si_el_estado_es_inconsistente(
    script: ModuleType, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (copy / "src/accounts/domain/current_account").mkdir()
    assert script.main(["--root", str(copy)]) == 2
    assert "estado inconsistente" in capsys.readouterr().err
