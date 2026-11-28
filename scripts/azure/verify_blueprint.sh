#!/usr/bin/env bash
set -euo pipefail

echo "Static text and file checks only; this does not compile Bicep."
python3 -m pytest tests/unit/test_azure_blueprint.py
