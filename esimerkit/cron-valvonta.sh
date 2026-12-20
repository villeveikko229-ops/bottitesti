#!/usr/bin/env bash
# Esimerkki: päivittäinen tuotantovalvonta cronilla.
# Kopioi rivit omaan crontab-tiedostoosi (crontab -e) ja vaihda polut.
#
#   0 6 * * * /polku/bottitesti/esimerkit/cron-valvonta.sh >> /polku/bottitesti/valvonta-historia/cron.log 2>&1
#
# Webhook luetaan ympäristöstä. Älä kirjoita osoitetta tähän skriptiin äläkä lokiin.

set -euo pipefail
JUURI="$(cd "$(dirname "$0")/.." && pwd)"
cd "$JUURI"

if [ -f .venv/bin/activate ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

# Valinnainen: source .env, jos BOTTI_URL ja BOTTITESTI_HALYTYS_WEBHOOK ovat siellä.
# Älä tulosta ympäristömuuttujien arvoja.

python bottitesti.py --lupa --valvonta --valvonta-raportti \
  --profiili "${BOTTITESTI_PROFIILI:-esimerkit/profiili-valvonta.yaml}" \
  --valvonta-historia "${BOTTITESTI_VALVONTA_HISTORIA:-valvonta-historia}"
