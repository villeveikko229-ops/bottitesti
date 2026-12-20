# Esimerkki: Windows Task Scheduler -ajo Bottitestin tuotantovalvonnalle.
# Luo tehtävä esimerkiksi näin (vaihda polut):
#
#   schtasks /Create /TN "Bottitesti valvonta" /SC DAILY /ST 06:00 /TR "powershell -NoProfile -File C:\polku\bottitesti\esimerkit\windows-tehtava-valvonta.ps1"
#
# Aseta BOTTITESTI_HALYTYS_WEBHOOK järjestelmän tai käyttäjän ympäristömuuttujaksi.
# Älä kirjoita webhook-osoitetta tähän tiedostoon.

$ErrorActionPreference = "Stop"
$Juuri = Split-Path -Parent $PSScriptRoot
Set-Location $Juuri

$Python = Join-Path $Juuri ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
  $Python = "python"
}

$Profiili = if ($env:BOTTITESTI_PROFIILI) { $env:BOTTITESTI_PROFIILI } else { "esimerkit\profiili-valvonta.yaml" }
$Historia = if ($env:BOTTITESTI_VALVONTA_HISTORIA) { $env:BOTTITESTI_VALVONTA_HISTORIA } else { "valvonta-historia" }

& $Python bottitesti.py --lupa --valvonta --valvonta-raportti --profiili $Profiili --valvonta-historia $Historia
exit $LASTEXITCODE
