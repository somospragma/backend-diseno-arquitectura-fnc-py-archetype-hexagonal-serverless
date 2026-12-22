# Glosario

Lenguaje ubicuo del contexto **Accounts** (arquetipo `accounts-serverless`, Python).

| Termino | Definicion |
|---|---|
| Bounded context Accounts | Un microservicio = un bounded context. Contexto `accounts` (`src/accounts/domain/accounts/`), agregado raiz `Account`. |
| Account (cuenta) | Agregado raiz. Se abre con `Account.open(...)` (registra `AccountOpened`) y se rehidrata con `Account.restore(...)` (sin eventos). Sin setters: cambia solo por `replace`, `apply_patch` y `delete`. |
| AggregateRoot | Base del shared kernel (`domain/shared/ddd.py`). Acumula eventos de dominio de forma privada (`_record`) y los entrega con `pull_events()`. |
| Entity | Base de entidades internas (igualdad por identidad). El ejemplo no tiene entidades internas; la base existe y esta probada. |
| Value object | Tipo inmutable, autovalidado e igual por valor: `@dataclass(frozen=True, slots=True)` marcado con `ValueObject` (`AccountId`, `EmailAddress`, `Money`, `CurrencyCode`, `MonetaryAmount`, `Iban`, `Bic`). |
| Domain event | Hecho ocurrido en el dominio: `AccountOpened` (`AccountCreated`), `AccountUpdated` (`AccountUpdated`), `AccountDeleted` (`AccountDeleted`). El `type` es el codigo estable del contrato de mensajes (DetailType de EventBridge / atributo `eventType` de SNS). |
| Repository | Puerto de persistencia por agregado raiz (`IAccountRepository`): recibe y devuelve `Account`. |
| Shared kernel | Codigo compartido del dominio sin dependencias: bases DDD, errores, value objects financieros (`src/accounts/domain/shared/`). |
| CurrencyCode | Codigo de moneda ISO 4217 (lista cerrada embebida con minor units: JPY 0, USD 2, KWD 3). |
| MonetaryAmount | Importe decimal exacto + `CurrencyCode`; la escala maxima la fija la moneda. |
| Iban | Numero de cuenta internacional ISO 13616 (normalizado, 15-34 caracteres, mod 97 == 1). |
| Bic | Codigo de entidad ISO 9362 (8 u 11 caracteres). |
| Money | Saldo de la cuenta: decimal finito no negativo con maximo 2 decimales (semantica historica del arquetipo; sin moneda). |
| BalanceStatement | [Perfil ISO 20022] Saldo de una cuenta como estado de cuenta (origen del camt.053). |
| camt.053 | [Perfil ISO 20022] Mensaje Bank-to-Customer Statement. Version por defecto `camt.053.001.13`; `.08` soportada para clientes CBPR+ (`ISO20022_CAMT053_VERSION`). |
| CBPR+ | Cross-Border Payments and Reporting Plus: guia de uso de ISO 20022 (SWIFT) para pagos y reporting transfronterizos. |
| XSD oficial | Esquema ISO 20022 versionado en `contracts/iso20022/` con sha256 en `SOURCE`; valida el XML generado. |
| Outbox | Patron para publicar eventos de forma atomica con el guardado. **No existe en este arquetipo** (brecha MSG-BP-005, ver `docs/adr/0001-ddd-tactico.md`). |
| Perfil | Modulo opcional y borrable (BIAN v14, ISO 20022). Ver `docs/profiles.md`. |
