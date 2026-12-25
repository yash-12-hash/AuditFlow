$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

Write-Host "Ensuring database migrations are up to date..." -ForegroundColor Cyan
Push-Location $BackendDir
& ".\.venv\Scripts\alembic.exe" upgrade head
Pop-Location

Write-Host "Starting Backend API on http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$BackendDir'; .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000"

Write-Host "Starting Frontend Web App on http://localhost:3000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$FrontendDir'; npx next start -p 3000"

Write-Host "`nServers launched!" -ForegroundColor Cyan
Write-Host "  App:      http://localhost:3000"
Write-Host "  API Docs: http://127.0.0.1:8000/api/v1/docs"
Write-Host "  Demo:     demo@auditflow-demo.com / DemoUser123!"
