#!/usr/bin/env bash
# Descarga las especificaciones BIAN fijadas (OpenAPI + AsyncAPI del SD CurrentAccount)
# de un commit del repo bian-official/public y regenera contracts/bian/SOURCE con sha256.
#
# Uso: scripts/bian-fetch.sh <commit-sha> [release-dir]
#   release-dir: por defecto release14.0.0 (carpeta del release dentro del repo BIAN)
#
# Tras ejecutarlo: revisar el diff de contracts/bian/, correr
# `uv run pytest tests/test_bian_contract.py` (checksum, rutas, propiedades y canales)
# y actualizar docs/bian.md.
set -euo pipefail

COMMIT="${1:?uso: $0 <commit-sha> [release-dir]}"
RELEASE_DIR="${2:-release14.0.0}"
REPO="bian-official/public"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/contracts/bian"
BASE="https://raw.githubusercontent.com/$REPO/$COMMIT/$RELEASE_DIR"
OPENAPI_PATH="$RELEASE_DIR/apis-iso20022_ext-ddd/oas3/yamls/CurrentAccount.yaml"
ASYNCAPI_PATH="$RELEASE_DIR/apis-iso20022_ext-ddd/asyncapi-3.x/yamls/CurrentAccount.yaml"

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

mkdir -p "$DEST/asyncapi"
curl --proto '=https' --tlsv1.2 -fsSL "$BASE/apis-iso20022_ext-ddd/oas3/yamls/CurrentAccount.yaml" -o "$DEST/CurrentAccount.yaml"
curl --proto '=https' --tlsv1.2 -fsSL "$BASE/apis-iso20022_ext-ddd/asyncapi-3.x/yamls/CurrentAccount.yaml" -o "$DEST/asyncapi/CurrentAccount.yaml"

cat > "$DEST/SOURCE" <<SRC
repository: https://github.com/$REPO
license: Apache-2.0
release: ${RELEASE_DIR#release}
commit: $COMMIT
files:
  - path: $OPENAPI_PATH
    local: CurrentAccount.yaml
    sha256: $(sha256_of "$DEST/CurrentAccount.yaml")
  - path: $ASYNCAPI_PATH
    local: asyncapi/CurrentAccount.yaml
    sha256: $(sha256_of "$DEST/asyncapi/CurrentAccount.yaml")
SRC

echo "contracts/bian actualizado al commit $COMMIT"
