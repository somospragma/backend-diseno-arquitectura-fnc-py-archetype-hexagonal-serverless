# Accounts Serverless (Python)

Arquetipo base de Pragma para microservicios **serverless** en **Python 3.13** con
arquitectura hexagonal, gestionado con **uv** y empaquetado como Lambda. Es el
showcase de referencia de la policy `pragma-python-serverless`: un dominio de ejemplo
(`accounts`) que ejercita todo el framework de madurez backend enfocado en serverless.

Es el equivalente Python del arquetipo `node-serverless`: misma estructura hexagonal,
mismos handlers (API Gateway / SQS / SNS / EventBridge), mismas reglas SRV-*.

No es solo AWS Lambda como concepto aislado: es el patron general serverless (handlers
por evento, sin estado en memoria, idempotencia, cold start, partial batch failure)
sobre AWS (API Gateway, SQS, SNS, EventBridge, DynamoDB).

## Requisitos

- Python 3.13 (uv puede instalarlo: `uv python install 3.13`).
- uv >= 0.7 (gestor de paquetes y entornos de Python).

## Comandos

| Comando | Descripcion |
|---|---|
| `uv sync` | Instala dependencias (lockfile `uv.lock`, versiones resueltas y reproducibles). |
| `uv run mypy src` | Chequeo de tipos estricto. |
| `uv run ruff check .` | Linter. |
| `uv run ruff format --check .` | Verifica formato. |
| `PYTHONPATH=src uv run lint-imports` | Contratos de arquitectura (import-linter, ARQ-O-017). |
| `uv run pytest` | pytest + cobertura con gate `--cov-fail-under=90`. |

No hay `build` de bundle como en Node: el artefacto de despliegue es el codigo Python
+ dependencias (empaquetadas por la IaC de despliegue — SAM/CDK/Terraform — o un layer).
El **AWS SDK (boto3) lo provee el runtime de Lambda**, por eso boto3 es dependencia de
desarrollo/tests pero NO se empaqueta (SRV-BP-006, cold start).

## Estructura hexagonal
```
src/accounts/
  domain/                          # NUCLEO framework-free (sin boto3, sin handlers)
    shared/                        # shared kernel: ddd.py (AggregateRoot, Entity, DomainEvent, ValueObject),
                                   # errors.py, currency.py, money.py (MonetaryAmount), iban.py, bic.py
    accounts/                      # bounded context Accounts
      account/                     # agregado raiz: account.py, value_objects.py, events.py, errors.py
      ports/                       # IAccountRepository, IIdempotencyStore, IEventPublisher,
                                   # INotificationPublisher, ICacheGateway, IBalanceStatementGateway (Protocol)
      usecases/                    # Create/Get/Update/Patch/Delete/Search (orquestan el agregado)
      criteria.py                  # AccountSearchCriteria (no es parte del agregado)
      balance_statement.py         # [perfil ISO 20022] VO BalanceStatement
  infrastructure/
    entry_points/
      handlers/                    # Handlers serverless (adaptadores de entrada por evento)
        api_gateway_handler.py     #  - API Gateway (REST proxy, todos los verbos + POST /search)
        sqs_handler.py             #  - SQS (partial batch failure + idempotencia)
        sns_handler.py             #  - SNS (fan-out)
        eventbridge_handler.py     #  - EventBridge (bus de eventos)
        sfn_task_handler.py        #  - Step Functions task
      http/                        # response.py (Problem Details + headers seguridad), dto.py (Pydantic v2)
      bian/                        # [perfil BIAN v14] handler, dto, mapper, events (borrable)
    driven_adapters/               # Adaptadores de salida (implementan los ports)
      dynamodb/                    #  - Repositorio (Query, NUNCA Scan) + store de idempotencia
      sns/                         #  - Publisher de notificaciones
      eventbridge/                 #  - Publisher de eventos
      cache/                       #  - Redis (TTL obligatorio + degradacion)
      rds/                         #  - Pool consciente de Lambda (max_size=1, fuera del handler)
      iso20022/                    #  - [perfil ISO 20022] camt.053.001.13 (defecto) / .08 + validador XSD (borrable)
      event_message.py             #  - evento de dominio -> mensaje serializable (contrato estable)
    helpers/                       # masking (PII), observability (Powertools logger/metrics/tracer)
  application/
    composition/                   # container.py (composition root; get_container() lazy singleton)
contracts/                         # bian/ (OpenAPI + AsyncAPI fijados), iso20022/ (XSD oficiales v13/v08 + SOURCE sha256)
docs/                              # glosario.md, adr/, profiles.md, bian.md
scripts/                           # apply-bian-profile.py, bian-fetch.sh
tests/                             # pytest + moto + hypothesis (sin SAM/LocalStack)
```
Regla de dependencia hacia adentro: `domain/` no importa nada de `infrastructure/`,
`application/` ni boto3/pydantic/powertools/redis (contratos `import-linter`). Los ports se
declaran como `typing.Protocol` (tipado estructural). Los handlers exportan una funcion core
testeable (`route_api_gateway`, `process_sqs_batch`, `process_sns_event`, `process_eventbridge`)
y un `handler` que la cablea con el `container`.
## Modelo de dominio (DDD)
Un micro = un bounded context. Mapa contexto -> agregado -> operaciones:
| Contexto | Agregado raiz | Operaciones (caso de uso) | Evento (`type` estable) |
|---|---|---|---|
| `accounts` | `Account` | `Account.open` (Create) | `AccountOpened` (`AccountCreated`) |
| | | `replace` (Update, PUT) / `apply_patch` (Patch) | `AccountUpdated` (`AccountUpdated`) |
| | | `delete` (Delete) | `AccountDeleted` (`AccountDeleted`) |
| | | Get / Search (lectura) | n/a |
- `Account` hereda de `AggregateRoot`: constructor de uso interno, fabricas `open`/`restore`
  (esta ultima no registra eventos), sin setters. Las invariantes viven dentro (value objects
  `AccountId`, `EmailAddress`, `Money`, `AccountStatus`).
- Los casos de uso guardan y DESPUES entregan `account.pull_events()` al puerto
  `IEventPublisher`. No hay outbox: brecha MSG-BP-005 (ver `docs/adr/0001-ddd-tactico.md`).
- Un puerto de repositorio por agregado (`IAccountRepository`): recibe y devuelve `Account`.
- Reglas verificadas en CI: `lint-imports` (dependencias) y `tests/test_architecture.py` (modelo).
- Terminos en `docs/glosario.md`.
## Perfiles opcionales
Modulos aislados y borrables (detalle y pasos en `docs/profiles.md`):
- **BIAN v14** (SD `CurrentAccount`, CR `CurrentAccountFacility`):
  `src/accounts/infrastructure/entry_points/bian/`, contratos fijados en `contracts/bian/`, test
  de contrato (checksum, rutas, propiedades, canales). `scripts/apply-bian-profile.py` renombra
  el dominio a los nombres BIAN. Ver `docs/bian.md`.
- **ISO 20022** (camt.053.001.13 saliente por defecto; .08 soportada para clientes CBPR+):
  `src/accounts/infrastructure/driven_adapters/iso20022/`. Version con `ISO20022_CAMT053_VERSION`
  (`13` por defecto o `08`; otro valor falla al arranque). Los XSD oficiales estan versionados en
  `contracts/iso20022/` (sha256 en `SOURCE`) y se validan con `xmlschema` en los tests.
- Quitar un perfil: borrar sus carpetas/archivos listados en `docs/profiles.md`.
## Handlers serverless

- **API Gateway** (`api_gateway_handler.py`): REST proxy `/api/v1/accounts`. Ejemplifica
  GET (uno), POST (201), PUT, PATCH, DELETE (204) y busqueda portable `POST /accounts/search`
  (QUERY es aspiracional: API Gateway no enruta el metodo QUERY).
- **SQS** (`sqs_handler.py`): partial batch failure (`batchItemFailures`, SRV-BP-007) e
  idempotencia por `messageId` (SRV-O-002).
- **SNS** (`sns_handler.py`): consumo de notificaciones fan-out, idempotente por `MessageId`.
- **EventBridge** (`eventbridge_handler.py`): consumo de eventos del bus, idempotente por `id`.
- **Step Functions task** (`sfn_task_handler.py`): un paso de orquestacion. Recibe el input del
  estado `Task` (no un evento API GW/SQS), delega en un use case y devuelve la salida para el
  siguiente estado. Idempotente por `executionId`. Los errores se propagan crudos: el `Retry`/`Catch`
  del estado en el ASL decide el reintento, no un try/except en el codigo. La maquina de estados de
  referencia esta en `statemachine/accounts.asl.json` (Retry/Catch por estado, `TimeoutSeconds`,
  `Map` con `MaxConcurrency`, ruta de fallo a DLQ). Aplica solo si el servicio orquesta con SFN.

## Alineacion con el framework serverless (SRV-*)

- **SRV-O-002 Idempotencia**: `IIdempotencyStore` + `DynamoIdempotencyStore` (put condicional
  `attribute_not_exists` con TTL). Handlers SQS/SNS/EventBridge consultan la clave (`is_marked`),
  procesan y la registran solo tras el exito: un fallo no se confunde con un duplicado.
- **SRV-O-004 Sin estado en memoria**: el `container` (lazy `@lru_cache`) y los clientes boto3
  se crean una vez por contenedor (warm start) pero NO guardan estado de negocio mutable; el
  estado vive en DynamoDB.
- **SRV-O-005 Conexiones conscientes de Lambda**: `rds/connection_pool.py` crea el pool con
  `max_size=1` FUERA del handler (singleton por contenedor). Alternativas validas: RDS Proxy / Data API.
- **SRV-BP-006 Cold start**: boto3 no se empaqueta (lo provee el runtime); dependencias minimas.
- **SRV-BP-007 Partial batch failure**: el handler SQS retorna `batchItemFailures`.

## Observabilidad y errores

- Logs estructurados JSON, metricas EMF y tracing X-Ray con AWS Lambda Powertools
  (`helpers/observability.py`), sin PII (`helpers/masking.py`).
- Errores tipo RFC 7807 (`http/response.py`): `Problem Details` con headers de seguridad
  (CSP, HSTS, X-Content-Type-Options, X-Frame-Options, Referrer-Policy) y sin exponer detalle
  interno en 5xx.
- Validacion de entrada estricta con Pydantic v2 (`http/dto.py`, `extra="forbid"`).

## Nota sobre `/actuator`

En serverless NO aplica un endpoint `/actuator/health` estilo Spring: el health y las metricas
se observan via CloudWatch/Powertools. La observabilidad se resuelve con logs/metrics/traces,
no con un endpoint de management embebido.

## Testing

Tests con pytest y `moto` (mock de AWS en memoria, sin SAM ni LocalStack): cada handler expone
una funcion core testeable, los adaptadores DynamoDB/SNS/EventBridge se prueban con `moto`, y
Redis/RDS con fakes inyectados. Gate de cobertura `--cov-fail-under=90` en `pyproject.toml`.
## Lockfile
`uv.lock` NO se edita a mano. Tras agregar las dependencias dev del DDD/perfiles
(`import-linter`, `hypothesis`, `pyyaml`, `lxml`, `types-pyyaml`) hay que regenerarlo en CI/local
con `uv lock` y commitearlo; hasta entonces `uv sync --frozen` falla.
