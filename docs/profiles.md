# Perfiles opcionales

Ambos perfiles son modulos aislados y borrables. El dominio nunca los importa: lo verifican los
contratos de `import-linter` (`lint-imports`) y `tests/test_architecture.py`.

## Perfil BIAN v14 (Service Domain CurrentAccount)

| Ruta | Contenido |
|---|---|
| `src/accounts/infrastructure/entry_points/bian/` | handler (`bian_handler.py`), DTOs Pydantic, mapper, mapeo de eventos |
| `contracts/bian/` | `CurrentAccount.yaml` (OpenAPI), `asyncapi/CurrentAccount.yaml`, `SOURCE` (commit + sha256) |
| `tests/test_bian_contract.py`, `tests/test_bian_handler.py` | contrato (checksum, rutas, propiedades, canales) y handler |
| `scripts/apply-bian-profile.py`, `tests/test_apply_bian_profile.py`, `scripts/bian-fetch.sh` | renombre a nombres BIAN, su test y actualizador de la fuente |
| `docs/bian.md` | mapa operacion / ruta / caso de uso |
| `pyproject.toml` | contrato import-linter "Nada del nucleo importa el modulo BIAN"; dev dep `pyyaml` / `types-pyyaml` |
| `.github/workflows/ci.yml` | pasos "BIAN profile" |

Activar: (1) opcional, renombrar el dominio sobre una copia: `python3 scripts/apply-bian-profile.py
--root <copia>` (`--dry-run`, `--keep-rest`); (2) cablear la Lambda (ver `docs/bian.md`,
"Despliegue").

Borrar: eliminar los archivos de la tabla, el contrato "Nada del nucleo importa el modulo BIAN" de
`pyproject.toml`, los pasos "BIAN profile" del CI y `pyyaml`/`types-pyyaml` si nada mas los usa.
Regenerar `uv.lock`.

Mapa de renombre (`--bian`): `accounts` -> `current_account` (paquete de contexto),
`Account` -> `CurrentAccountFacility` (agregado), `AccountOpened/Updated/Deleted` ->
`CurrentAccountFacilityInitiated/Updated/Deleted`, `CreateAccountUseCase` ->
`InitiateCurrentAccountFacilityUseCase`, `GetAccountUseCase` -> `RetrieveCurrentAccountFacilityUseCase`
(lista completa en `TOKENS` del script).

## Perfil ISO 20022 (camt.053.001.13 por defecto, .08 soportada)

| Ruta | Contenido |
|---|---|
| `src/accounts/infrastructure/driven_adapters/iso20022/` | `camt053.py` (dominio <-> XML con ElementTree, un solo mapper parametrizado por version, gateway), `version.py` (version configurable) y `xsd_validator.py` (`xmlschema`) |
| `src/accounts/domain/accounts/balance_statement.py` | VO `BalanceStatement(Iban, MonetaryAmount, fecha)` |
| `src/accounts/domain/accounts/ports/balance_statement.py` | puerto de salida `IBalanceStatementGateway` |
| `contracts/iso20022/` | `camt.053.001.13.xsd`, `camt.053.001.08.xsd` (oficiales, versionados), `SOURCE` (origen + sha256) y `README.md` |
| `tests/test_iso20022_camt053.py`, `tests/test_iso20022_properties.py` | ejemplos, XML invalido, version, sha256 de los XSD, validacion XSD (v13 y v08) y propiedades (hypothesis) |
| `pyproject.toml` | contrato "Dominio no importa el adaptador ISO 20022", `iso20022` en la independencia de adaptadores, dev dep `xmlschema` |

Los value objects financieros (`CurrencyCode`, `MonetaryAmount`, `Iban`, `Bic`) viven en el shared
kernel y NO forman parte del perfil.

**Version del mensaje.** Variable de entorno `ISO20022_CAMT053_VERSION`: `13` (por defecto, si
esta ausente) o `08` (clientes CBPR+). Cualquier otro valor (`""`, `8`, `v13`, `14`) levanta
`Iso20022ConfigError` (`ACC-500-020`) al construir el gateway, es decir al arranque, nunca en
runtime. Solo cambia el namespace (`urn:iso:std:iso:20022:tech:xsd:camt.053.001.<version>`): los
campos usados (`GrpHdr/MsgId`, `GrpHdr/CreDtTm`, `Stmt/Id`, `Stmt/CreDtTm`, `Stmt/Acct/Id/IBAN`,
`Stmt/Bal/Tp/CdOrPrtry/Cd`, `Stmt/Bal/Amt@Ccy`, `Stmt/Bal/CdtDbtInd`, `Stmt/Bal/Dt/Dt`) son
estructuralmente iguales en v08 y v13. `from_xml(xml, version)` es estricto: un documento con el
namespace de la otra version se rechaza.

Activar: instanciar `Camt053BalanceStatementGateway()` en `application/composition/container.py`
e inyectarlo en el caso de uso que emita estados (el ejemplo no lo cablea). Definir
`ISO20022_CAMT053_VERSION` solo si se necesita la 08.

**Validacion XSD.** Los XSD oficiales estan versionados en `contracts/iso20022/` y su sha256 se
verifica contra `contracts/iso20022/SOURCE` (`test_sha256_de_los_xsd_coincide_con_source`). Se
validan con `xmlschema` (Python puro, sin binarios nativos). Los tests de validacion corren siempre
contra v13 y v08; solo se omiten (`XSD oficial no presente: ver docs/profiles.md`) si el archivo
faltara. Para actualizar un XSD: ver `contracts/iso20022/README.md`.

Borrar: eliminar los archivos de la tabla, `tests/strategies.py` (parte de `BalanceStatement`) si
ya no se usa, y quitar de `pyproject.toml` el contrato ISO y el modulo `iso20022` de la lista de
independencia; `xmlschema` si nada mas lo usa. Regenerar `uv.lock`.

Etapa 2 (pendiente): reemplazar el mapper manual por clases generadas desde el XSD (p. ej.
`xsdata`) y ampliar los campos de camt.053 (entradas `Ntry`, saldo de apertura `OPBD`, etc.).
