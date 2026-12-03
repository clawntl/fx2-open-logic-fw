# SPDX-License-Identifier: AGPL-3.0-only
# Builds build/fx2la.ihx. Pass -Sdcc if sdcc is not on PATH.
param([string]$Sdcc = "sdcc")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
New-Item -ItemType Directory -Force build | Out-Null
& $Sdcc -mmcs51 --std-c11 --model-small --opt-code-speed `
  --code-loc 0x0000 --code-size 0x3E00 --xram-loc 0xE000 --xram-size 0x200 `
  -o build/fx2la.ihx src/main.c
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Get-Content build/fx2la.mem | Select-String "ROM|stack"
