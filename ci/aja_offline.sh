#!/usr/bin/env bash
# Aja Bottitestin offline-tarkistus GitHub Actionista.
# Syötteet luetaan ympäristömuuttujista. Älä interpoloi PR-otsikoita
# tai haaranimiä komentoihin. Salaisuuksia ei tulosteta.
set -euo pipefail

ACTION_DIR="${GITHUB_ACTION_PATH:-}"
if [[ -z "${ACTION_DIR}" ]]; then
  ACTION_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi
JUURI="${ACTION_DIR}"
cd "${GITHUB_WORKSPACE:-${JUURI}}"

PYTHON="${PYTHON:-python3}"
if ! command -v "${PYTHON}" >/dev/null 2>&1; then
  PYTHON=python
fi

tila="$(printf '%s' "${INPUT_TILA:-}" | tr '[:upper:]' '[:lower:]' | tr '_' '-')"
lahde="${INPUT_LAHDE:-}"
ulos="${INPUT_ULOS:-tulokset/ci-offline}"
kohde="${INPUT_KOHDE:-CI-tarkistus}"
kieli="${INPUT_KIELI:-fi}"
kynnys="${INPUT_KYNNYS:-}"
politiikka="${INPUT_POLITIIKKA:-}"
malli_uusi="${INPUT_MALLI_UUSI:-}"
malli_testit="${INPUT_MALLI_TESTIT:-}"
tiukka="${INPUT_TIUKKA:-true}"
markdown_polku="${INPUT_MARKDOWN:-${ulos}/pr-kommentti.md}"

case "${tila}" in
  mcp|agentti|rbac|mallivertailu|sisaltomerkinta|korkea-riski) ;;
  *)
    echo "Tuntematon tila. Sallitut: mcp, agentti, rbac, mallivertailu, sisaltomerkinta, korkea-riski." >&2
    exit 1
    ;;
esac

if [[ -z "${lahde}" ]]; then
  echo "Syöte lahde puuttuu." >&2
  exit 1
fi

mkdir -p "${ulos}"

if ! "${PYTHON}" -c "import yaml" >/dev/null 2>&1; then
  "${PYTHON}" -m pip install -q "PyYAML==6.0.5"
fi

KOMMENTO=("${PYTHON}" "${JUURI}/bottitesti.py" --ulos "${ulos}" --kohde "${kohde}")

case "${tila}" in
  mcp)
    KOMMENTO+=(--mcp-tarkistus "${lahde}")
    if [[ -n "${kynnys}" ]]; then
      KOMMENTO+=(--mcp-kynnys "${kynnys}")
    fi
    ;;
  agentti)
    KOMMENTO+=(--agentti-tarkistus "${lahde}")
    if [[ -n "${politiikka}" ]]; then
      KOMMENTO+=(--agentti-politiikka "${politiikka}")
    fi
    if [[ -n "${kynnys}" ]]; then
      KOMMENTO+=(--agentti-kynnys "${kynnys}")
    fi
    ;;
  rbac)
    KOMMENTO+=(--rbac-tarkistus "${lahde}")
    if [[ -n "${politiikka}" ]]; then
      KOMMENTO+=(--rbac-politiikka "${politiikka}")
    fi
    if [[ -n "${kynnys}" ]]; then
      KOMMENTO+=(--rbac-kynnys "${kynnys}")
    fi
    ;;
  mallivertailu)
    if [[ -z "${malli_uusi}" || -z "${malli_testit}" ]]; then
      echo "Mallivertailu tarvitsee syötteet malli-uusi ja malli-testit." >&2
      exit 1
    fi
    KOMMENTO+=(--mallivertailu "${lahde}" --malli-uusi "${malli_uusi}" --malli-testit "${malli_testit}")
    if [[ -n "${kynnys}" ]]; then
      KOMMENTO+=(--malli-kynnys "${kynnys}")
    fi
    ;;
  sisaltomerkinta)
    KOMMENTO+=(--sisaltomerkinta "${lahde}")
    if [[ -n "${kynnys}" ]]; then
      KOMMENTO+=(--merkinta-kynnys "${kynnys}")
    fi
    ;;
  korkea-riski)
    KOMMENTO+=(--korkea-riski "${lahde}")
    if [[ -n "${kynnys}" ]]; then
      KOMMENTO+=(--riski-kynnys "${kynnys}")
    fi
    ;;
esac

echo "Ajetaan Bottitesti offline-tilassa (${tila}). Salaisuuksia ei tulosteta."
set +e
"${KOMMENTO[@]}"
AJON_KOODI=$?
set -e

KOMMENTTI=(
  "${PYTHON}" "${JUURI}/ci/pr_kommentti.py"
  "${ulos}"
  --kieli "${kieli}"
  --tuloste "${markdown_polku}"
  --step-summary
  --tila-tiedosto "${ulos}/ci-tila.json"
)
if [[ -n "${kynnys}" ]]; then
  KOMMENTTI+=(--kynnys "${kynnys}")
fi
if [[ "${tiukka}" =~ ^(1|true|TRUE|yes|on|kylla|kyllä)$ ]]; then
  KOMMENTTI+=(--tiukka)
fi

set +e
"${KOMMENTTI[@]}"
KOMMENTTI_KOODI=$?
set -e

STATUS="failed"
SCORE="0"
if [[ -f "${ulos}/ci-tila.json" ]]; then
  STATUS="$("${PYTHON}" -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8")); print(d.get("status") or "failed")' "${ulos}/ci-tila.json")"
  SCORE="$("${PYTHON}" -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8")); print(d.get("score") if d.get("score") is not None else 0)' "${ulos}/ci-tila.json")"
fi

if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  {
    echo "status=${STATUS}"
    echo "score=${SCORE}"
    echo "markdown-path=${markdown_polku}"
  } >> "${GITHUB_OUTPUT}"
fi

if [[ "${AJON_KOODI}" -eq 2 || "${KOMMENTTI_KOODI}" -eq 2 ]]; then
  exit 2
fi
if [[ "${AJON_KOODI}" -ne 0 ]]; then
  exit "${AJON_KOODI}"
fi
exit "${KOMMENTTI_KOODI}"
