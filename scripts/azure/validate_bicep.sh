#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MAIN_FILE="${ROOT_DIR}/infra/bicep/main.bicep"

# Exit codes: 0 compiled and linted, 1 compilation or lint failed, 3 not run.
if ! command -v az >/dev/null 2>&1; then
  echo "BICEP_VALIDATION_STATUS=SKIPPED_TOOL_UNAVAILABLE"
  echo "Bicep was NOT compiled or linted: Azure CLI is not installed." >&2
  echo "Static text checks (make verify-azure-blueprint) are not compilation." >&2
  exit 3
fi

# Compile to stdout and discard it, so nothing in the repository is created or removed.
if ! az bicep build --file "${MAIN_FILE}" --stdout >/dev/null || ! az bicep lint --file "${MAIN_FILE}"; then
  echo "BICEP_VALIDATION_STATUS=FAILED"
  exit 1
fi
echo "BICEP_VALIDATION_STATUS=MAIN_TEMPLATE_COMPILED_AND_LINTED"
echo "Parameter files were not compiled. Nothing was deployed or validated against Azure."
