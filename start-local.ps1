param([switch]$Telegram)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$py = (Resolve-Path .venv/Scripts/python.exe).Path
if (!(Test-Path .env) -and !$env:PG_DSN) {
    Write-Warning "Configurer PG_DSN dans .env selon le port de docker-compose.yml (voir .env.example)"
}
& $py -m maintidoc.access
if ($LASTEXITCODE) { throw "Configuration inaccessible" }
$env:QDRANT_URL = "local"
$env:MCP_URL = "http://127.0.0.1:23000/mcp"
function Start-MaintidocService($name,$port,$options) {
    if ($port -and (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
        Write-Warning "Port $port occupe, $name ignore"
        return
    }
    Start-Process -WindowStyle Hidden -FilePath $py -WorkingDirectory $PSScriptRoot -ArgumentList $options -RedirectStandardError ".local/$name.err.log" -RedirectStandardOutput ".local/$name.out.log"
}
Start-MaintidocService mcp 23000 '-m maintidoc.mcp_server'
Start-MaintidocService api 8011 '-m uvicorn maintidoc.api:app --host 127.0.0.1 --port 8011 --no-access-log'
Start-MaintidocService web 8501 '-m streamlit run app.py --server.address=127.0.0.1 --server.port=8501 --server.headless=true --server.fileWatcherType=none'
if ($Telegram) {
    if (!(Test-Path .local/telegram.json)) { throw "Configurer .local/telegram.json" }
    Start-MaintidocService telegram 0 '-m maintidoc.bot'
}
Write-Host "MaintiDoc http://127.0.0.1:8501 - journaux dans .local"
