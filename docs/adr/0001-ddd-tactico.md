# ADR 0001: DDD tactico en el dominio

- Estado: aceptado
- Fuente normativa: maturity framework (ARQ-O-007, ARQ-O-009..018, NOM-O-008, FIN-O-001..FIN-BP-011)

## Contexto

El dominio era anemico: `Account` era un dataclass plano, los casos de uso armaban el estado
(id, fecha, estado inicial) y construian los eventos a mano. Se requiere DDD tactico
obligatorio, con perfiles opcionales BIAN v14 e ISO 20022.

## Decision

1. **Un micro = un bounded context**: contexto `accounts`, agregado raiz `Account`. Estructura
   `src/accounts/domain/accounts/{account,ports,usecases}` + `src/accounts/domain/shared`
   (shared kernel). Reemplaza la estructura anterior `domain/{model,ports,usecases}`.
2. **Agregado rico**: hereda de `AggregateRoot`, fabricas `open` (registra `AccountOpened`) y
   `restore` (sin eventos), sin setters publicos, invariantes dentro del agregado (se valida
   todo antes de mutar: todo o nada).
3. **Value objects** inmutables y autovalidados; los financieros (`CurrencyCode`,
   `MonetaryAmount`, `Iban`, `Bic`) viven en el shared kernel. Las violaciones lanzan
   `DomainValidationError` (codigo `ACC-400-001`, el mismo del borde HTTP; se traduce a 400).
4. **Eventos de dominio**: los registra el agregado; el caso de uso guarda y DESPUES entrega
   `pull_events()` al puerto `IEventPublisher`. El `type` conserva los codigos que ya
   publicaba el arquetipo (`AccountCreated|AccountUpdated|AccountDeleted`); el mapeo evento ->
   mensaje vive en infraestructura (`driven_adapters/event_message.py`) con los mismos campos.
5. **Outbox**: el arquetipo no tiene infraestructura de outbox y no se crea una grande. La
   publicacion ocurre siempre despues de guardar con exito, pero guardar y publicar no son
   atomicos: **brecha MSG-BP-005**. Si falla la publicacion el cambio queda guardado y la API
   responde 500. Mitigacion futura: tabla outbox + DynamoDB Streams.
6. **Repositorio por agregado**: `AccountRepository` (Protocol; en Python no se usa prefijo
   `I` para el repositorio). Recibe y devuelve `Account`. Las busquedas devuelven raices.
7. **Tests de arquitectura** (ARQ-O-017): `import-linter` (`[tool.importlinter]` en
   `pyproject.toml`, `lint-imports`) para dependencias, y `tests/test_architecture.py`
   (`tests/architecture_rules.py`) para el modelo: VO inmutables, raices sin setters ni
   referencias a otras raices, repositorios, contextos independientes y entidades internas.
8. **Excepcion Flat (ARQ-O-018)**: servicios CRUD simples (< 3 endpoints) pueden usar
   Controller -> Service -> Repository sin DDD tactico; este arquetipo no la usa porque es el
   ejemplo de referencia.
9. **El ejemplo base no usa BIAN**: se usan los nombres del glosario (`Account`). BIAN se
   activa como perfil (opcion A) con `scripts/apply-bian-profile.py`, que renombra a los
   nombres del service domain (`CurrentAccount` / `CurrentAccountFacility`).

## Consecuencias

- Rutas HTTP, payloads y codigos de error del entry point REST no cambian.
- Los casos de uso publican eventos tras escribir: requiere `EVENT_BUS` configurado y permiso
  `events:PutEvents` en la Lambda de la API.
- El borrado carga el agregado para registrar `AccountDeleted`; ya no es un borrado ciego.
- Una violacion de invariante al construir el agregado (p. ej. saldo con 3 decimales) responde
  400 `ACC-400-001`.
- El esquema DynamoDB no cambia (`balance` se guarda como Decimal).
