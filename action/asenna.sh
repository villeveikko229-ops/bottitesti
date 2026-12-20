#!/usr/bin/env bash
# Asenna Bottitestin CI-riippuvuudet. Ei tulosta salaisuuksia.
set -euo pipefail

ACTION_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
JUURI="$(cd "${ACTION_DIR}/.." && pwd)"
cd "${JUURI}"

PYTHON="${PYTHON:-python3}"
if ! command -v "${PYTHON}" >/dev/null 2>&1; then
  PYTHON=python
fi

if [[ ! -d node_modules ]] || [[ ! -e node_modules/.bin/promptfoo ]]; then
  if [[ -f package-lock.json ]]; then
    if ! npm ci; then
      echo "npm ci ei onnistunut (lockfile voi olla eri tahdissa). Ajetaan npm install."
      npm install
    fi
  else
    npm install
  fi
fi

"${PYTHON}" -m pip install -q -r requirements.txt
