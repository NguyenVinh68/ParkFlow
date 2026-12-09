param([switch]$Kiosk)
$ErrorActionPreference = "Stop"
$entry = Join-Path $PSScriptRoot "launcher.py"
if ($Kiosk) { & python $entry --kiosk } else { & python $entry }
exit $LASTEXITCODE
