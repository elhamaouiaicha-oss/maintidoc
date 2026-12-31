param([ValidateSet("local","technicien","lecteur")]$Compte="technicien")
$ErrorActionPreference = "Stop"
$key = (Get-Content -LiteralPath "$PSScriptRoot/.local/accounts.json" -Raw | ConvertFrom-Json).accounts.$Compte.token
if (!$key) { throw "Compte absent" }
Set-Clipboard -Value $key
Write-Host "Cle du compte $Compte copiee. Collez-la dans MaintiDoc puis videz le presse-papiers."
