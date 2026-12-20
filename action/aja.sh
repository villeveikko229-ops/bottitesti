#!/usr/bin/env bash
# Aja Bottitesti CI:ssä. API-avaimet luetaan vain ympäristömuuttujista.
# Älä tulosta salaisuuksia. Poistumiskoodi 2 = valvonta hälytti.
set -euo pipefail

ACTION_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
JUURI="$(cd "${ACTION_DIR}/.." && pwd)"
cd "${JUURI}"

PYTHON="${PYTHON:-python3}"
if ! command -v "${PYTHON}" >/dev/null 2>&1; then
  PYTHON=python
fi

ULOS="${INPUT_ULOS:-tulokset/ci}"
mkdir -p "${ULOS}"

# Rakenna komento. komento.py ei tulosta API-avaimia.
KOMMENTO_TIEDOSTO="$(mktemp)"
trap 'rm -f "${KOMMENTO_TIEDOSTO}"' EXIT
if ! "${PYTHON}" "${ACTION_DIR}/komento.py" > "${KOMMENTO_TIEDOSTO}"; then
  echo "Bottitestin CI-komentoa ei voitu rakentaa." >&2
  exit 1
fi

mapfile -d '' KOMENTO < "${KOMMENTO_TIEDOSTO}"
if [[ ${#KOMENTO[@]} -eq 0 ]]; then
  echo "Bottitestin CI-komento on tyhjä." >&2
  exit 1
fi

echo "Ajetaan Bottitesti (salaisuuksia ei tulosteta)."
set +e
"${KOMENTO[@]}"
AJON_KOODI=$?
set -e

KYNNYS="${INPUT_KYNNYS:-85}"
TIIVISTA=(
  "${PYTHON}" "${ACTION_DIR}/tiivista.py"
  --kansio "${ULOS}"
  --kynnys "${KYNNYS}"
  --ajon-koodi "${AJON_KOODI}"
  --tila-tiedosto "${ULOS}/ci-tila.json"
)
if [[ "${INPUT_VALVONTA:-false}" =~ ^(1|true|TRUE|yes|on|kylla|kyllä)$ ]]; then
  TIIVISTA+=(--valvonta)
fi
if [[ "${INPUT_PR_KOMMENTTI:-false}" =~ ^(1|true|TRUE|yes|on|kylla|kyllä)$ ]]; then
  TIIVISTA+=(--pr-kommentti)
fi

set +e
"${TIIVISTA[@]}"
TIIVISTE_KOODI=$?
set -e

# Säilytä valvonnan hälytyskoodi 2, muuten tiivisteen tai ajon koodi.
if [[ "${AJON_KOODI}" -eq 2 ]]; then
  exit 2
fi
if [[ "${TIIVISTE_KOODI}" -ne 0 ]]; then
  exit "${TIIVISTE_KOODI}"
fi
exit "${AJON_KOODI}"
