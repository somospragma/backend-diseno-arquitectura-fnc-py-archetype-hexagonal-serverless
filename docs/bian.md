# Perfil BIAN v14: Service Domain CurrentAccount

**Perfil BIAN aplicado**: NO

(`scripts/apply-bian-profile.py` cambia esta linea a `SI` al renombrar el dominio. No la edites a mano:
el script falla si no la encuentra.)

- **Service Domain (SD)**: `CurrentAccount`
- **Control Record (CR) implementado**: `CurrentAccountFacility`
- **Fuente fijada**: `contracts/bian/SOURCE` (repo `bian-official/public`, release 14.0.0, commit
  `d8f05a0ed600c6574f3d3bcaba031997900c03d8`, con sha256 de cada archivo). Archivos:
  `contracts/bian/CurrentAccount.yaml` (OpenAPI 3) y `contracts/bian/asyncapi/CurrentAccount.yaml`
  (AsyncAPI 3.0).

## Operaciones del CR

La ruta oficial se monta bajo `/bian/v14` (p. ej. `/bian/v14/CurrentAccount/Initiate`,
`MOUNT_PREFIX` en `bian_handler.py`); el test de contrato compara la parte oficial, sin el prefijo.
Handler Lambda: `accounts.infrastructure.entry_points.bian.bian_handler.handler`.

| Operacion (operationId) | Metodo y ruta oficial | Caso de uso (base / tras aplicar el perfil) | Estado |
|---|---|---|---|
| `CurrentAccountFacility/Initiate` | `POST /CurrentAccount/Initiate` | `CreateAccountUseCase` / `InitiateCurrentAccountFacilityUseCase` | implementada (200) |
| `CurrentAccountFacility/Update` | `PUT /CurrentAccount/{currentaccountid}/Update` | `PatchAccountUseCase` / `PatchCurrentAccountFacilityUseCase` | implementada (200) |
| `CurrentAccountFacility/Control` | `PUT /CurrentAccount/{currentaccountid}/Control` | `PatchAccountUseCase` / `PatchCurrentAccountFacilityUseCase` (solo estado) | implementada (200) |
| `CurrentAccountFacility/Retrieve` | `GET /CurrentAccount/{currentaccountid}/Retrieve` | `GetAccountUseCase` / `RetrieveCurrentAccountFacilityUseCase` | implementada (200) |

El YAML oficial solo declara `200`; el perfil responde 200 en todas. Errores: Problem Details
(RFC 7807, `application/problem+json`) con los mismos mecanismos que el REST: validacion -> 400
`ACC-400-001`, no encontrado -> 404 `ACC-404-001`, negocio -> 422, tecnico -> 500 sin detalle. La
respuesta incluye el header `X-Correlation-Id` (el recibido o el `requestId` de API Gateway) y se
registra en el log estructurado.

## Propiedades usadas (subconjunto, nombres exactos del YAML)

| Propiedad BIAN | Campo de dominio | Nota |
|---|---|---|
| `CurrentAccountNumber.Account` | `id` | respuesta; en Initiate el id lo genera el servicio |
| `CustomerReference.ItemInventoryType` | `holder_name` | carrier: el schema oficial no modela el nombre del titular |
| `AssociationReference.ContactPoint` | `email` | carrier; enmascarado en respuestas (PII) |
| `AccountType.Currentaccounttypevalues` | `account_type` | enum oficial en la entrada (`Business/Personal/StandardCurrentAccount`) |
| `AccountCurrency` | (no se persiste) | se valida como ISO 4217; el agregado base no modela moneda |
| `AccountBalance.BalanceEntry` | `balance` | carrier: decimal como string, maximo 2 decimales |
| `AccountStatus.Accountstatustypevalues` | `status` | `Enabled`=ACTIVE, `Disabled`=FROZEN, `Deleted`=CLOSED; `Proforma`/`Pending` se rechazan (400) |

Cualquier otra propiedad del schema oficial se rechaza (DTO estricto, `extra="forbid"`).

## Eventos AsyncAPI

`AccountOpened` -> `CurrentAccountFacility/Created`; `AccountUpdated` ->
`CurrentAccountFacility/Updated` (`entry_points/bian/events.py`). `AccountDeleted` no tiene
canal BIAN. El ejemplo no publica estos canales: solo hay mapeo y test.

## BQs (Behavior Qualifiers) no implementados

AmountBlock, Booking, Charge, DebitandCredit, Deposit, Interest, IssuedDevice, Payment, Sweep.

## Renombre a nombres BIAN (opcion A)

Sobre una COPIA del arquetipo:

```bash
python3 scripts/apply-bian-profile.py --root <copia> [--dry-run] [--check] [--keep-rest]
cd <copia> && uv run ruff check --fix --select I src tests && uv run ruff format src tests
```

Renombra contexto `accounts` -> `current_account` y agregado `Account` -> `CurrentAccountFacility`
con un mapa explicito de identificadores (`TOKENS` y `PATH_REWRITES` en el script), elimina el
REST simple (salvo `--keep-rest`), agrega la tabla de equivalencias a `docs/glosario.md` y marca
este documento como aplicado. Es idempotente (marcador `.bian-profile-applied`) y falla con
mensaje claro si falta algo. No renombra el `type` de los eventos (`AccountCreated`...), que es
contrato de mensajes, ni los nombres de campo del DTO BIAN.

## Despliegue (el arquetipo no trae IaC)

Cablear una Lambda con handler `accounts.infrastructure.entry_points.bian.bian_handler.handler`
detras de API Gateway REST (proxy) con las 4 rutas bajo `/bian/v14`. Aplican las mismas
politicas que el REST: autorizador, rate limiting y permisos IAM minimos
(`dynamodb:GetItem/PutItem/DeleteItem/Query` sobre la tabla y el GSI, `events:PutEvents`).

## Actualizar la fuente

`scripts/bian-fetch.sh <commit>` descarga los dos YAML del commit indicado y regenera
`contracts/bian/SOURCE` con los sha256. Despues correr `uv run pytest tests/test_bian_contract.py`
y revisar el diff.
