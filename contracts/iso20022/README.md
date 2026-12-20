# Contratos ISO 20022 (perfil opcional)

XSD oficiales de **camt.053** (BankToCustomerStatement) versionados en este directorio:

| Archivo | Version | Namespace | Uso |
|---|---|---|---|
| `camt.053.001.13.xsd` | 13 (edicion 2024/2025) | `urn:iso:std:iso:20022:tech:xsd:camt.053.001.13` | **por defecto** |
| `camt.053.001.08.xsd` | 08 (edicion 2018/2019) | `urn:iso:std:iso:20022:tech:xsd:camt.053.001.08` | clientes CBPR+ |

`SOURCE` registra origen, edicion, namespace y sha256 de cada archivo (mismo estilo que
`contracts/bian/SOURCE`). El test `test_sha256_de_los_xsd_coincide_con_source` falla si un XSD
cambia sin actualizar `SOURCE`. Los XSD no deben editarse a mano.

Los tests validan el XML generado contra ambos XSD con `xmlschema`
(`tests/test_iso20022_camt053.py`, `tests/test_iso20022_properties.py`). Solo se omiten si el
archivo faltara (`XSD oficial no presente: ver docs/profiles.md`).

## Como actualizar un XSD

1. Descargar el paquete de la definicion de mensaje desde
   <https://www.iso20022.org/iso-20022-message-definitions> (categoria *Bank-to-Customer Cash
   Management*, mensaje `camt.053.001.NN`). iso20022.org puede bloquear descargas automaticas.
2. Copiar `camt.053.001.NN.xsd` a este directorio con ese nombre exacto.
3. Verificar que `targetNamespace` es `urn:iso:std:iso:20022:tech:xsd:camt.053.001.NN`.
4. Calcular el hash: `shasum -a 256 camt.053.001.NN.xsd` y actualizar `sha256` (y `archive`) en
   `SOURCE`.
5. Si es una version nueva: agregarla a `Camt053Version` en
   `src/accounts/infrastructure/driven_adapters/iso20022/version.py`, confirmar que los campos del
   subconjunto (ver `docs/profiles.md`) siguen igual y ejecutar `uv run pytest tests/test_iso20022_*`.
6. Los XSD estan marcados `-text` en `.gitattributes` para que git no normalice finales
   de linea y el sha256 se conserve.
