#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=backend backend/.venv/bin/python scripts/export-contract.py
npm --prefix frontend run contract
