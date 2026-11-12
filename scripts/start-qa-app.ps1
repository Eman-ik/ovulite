<#
Start Ovulite for checking by hand, the way a user meets it (docs/CHECKING.md).

  .\scripts\start-qa-app.ps1

1. Starts the development database (.devdb, port 15460) if it is not running.
2. Makes a fresh QA copy of it (ovulite_qa), so nothing you do while checking touches the development data.
3. Opens the backend (port 8000) and the frontend (port 5174) in two windows of their own.
4. Creates one login per role on the copy and prints them.

Close the two windows to stop the app. The database keeps running; stop it with
  & "C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe" -D .devdb\pgdata stop
No password is written into this file: the database password is read from .devdb\app.pw when the backend starts.
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$pg = "C:\Program Files\PostgreSQL\17\bin"
$devdb = Join-Path $root ".devdb"
$python = Join-Path $root "backend\venv\Scripts\python.exe"

function Test-Port([int]$port) {
    return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

# Never stop or replace a server that is already running (CLAUDE.md): say so and leave it.
foreach ($port in 8000, 5174) {
    if (Test-Port $port) {
        Write-Host "Port $port is already in use. Close the server on it first (or use the app already running there)." -ForegroundColor Yellow
        exit 1
    }
}

# 1. The development database. pg_ctl's output goes to files, never a pipe: a pipe would keep this script waiting.
& "$pg\pg_ctl.exe" -D "$devdb\pgdata" status | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Starting the development database on port 15460..."
    $start = Start-Process -FilePath "$pg\pg_ctl.exe" -NoNewWindow -PassThru `
        -ArgumentList @("-D", "`"$devdb\pgdata`"", "-l", "`"$devdb\server.log`"", "-o", "`"-p 15460 -c listen_addresses=127.0.0.1`"", "-w", "start") `
        -RedirectStandardOutput "$devdb\pg_ctl.log" -RedirectStandardError "$devdb\pg_ctl.err"
    $start.WaitForExit()
    # Ask pg_ctl rather than read the exit code: PowerShell often reports none for a process started this way.
    & "$pg\pg_ctl.exe" -D "$devdb\pgdata" status | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Host "The database did not start; see .devdb\pg_ctl.err and .devdb\server.log." -ForegroundColor Red; exit 1 }
}

# 2. A fresh QA copy. It fails if something (a backend on ovulite_dev) is connected to the development database.
Write-Host "Making a fresh QA copy of the development database..."
& $python (Join-Path $root "backend\tests\e2e\make_qa_db.py")
if ($LASTEXITCODE -ne 0) { Write-Host "The copy failed. Stop any backend running on ovulite_dev and try again." -ForegroundColor Red; exit 1 }

# 3. The backend and the frontend, each in its own window.
$backendCommand = @"
`$env:ENVIRONMENT = 'development'
`$env:DATABASE_URL = 'postgresql://ovulite_dev:' + (Get-Content '$devdb\app.pw' -Raw).Trim() + '@127.0.0.1:15460/ovulite_qa'
`$Host.UI.RawUI.WindowTitle = 'Ovulite backend (QA copy) - close to stop'
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
"@
Start-Process powershell -WorkingDirectory (Join-Path $root "backend") -ArgumentList @("-NoExit", "-Command", $backendCommand) | Out-Null
$frontendCommand = @"
`$Host.UI.RawUI.WindowTitle = 'Ovulite frontend - close to stop'
npm run dev -- --port 5174 --strictPort
"@
Start-Process powershell -WorkingDirectory (Join-Path $root "frontend") -ArgumentList @("-NoExit", "-Command", $frontendCommand) | Out-Null

Write-Host "Waiting for the backend and the frontend..."
$ready = $false
for ($i = 0; $i -lt 120; $i++) {
    if ((Test-Port 8000) -and (Test-Port 5174)) { $ready = $true; break }
    Start-Sleep -Seconds 1
}
if (-not $ready) { Write-Host "The servers did not come up in two minutes; look at their windows." -ForegroundColor Red; exit 1 }
Start-Sleep -Seconds 3

# 4. One login per role on the copy (the QA accounts the automated checks use too).
$api = "http://127.0.0.1:8000"
$adminToken = (Invoke-RestMethod -Method Post -Uri "$api/auth/login" -ContentType "application/x-www-form-urlencoded" `
    -Body @{ username = "admin"; password = "ovulite2026" }).access_token
$headers = @{ Authorization = "Bearer $adminToken" }
$password = "QaStrongPass2026!"
function Test-Login([string]$user) {
    try { Invoke-RestMethod -Method Post -Uri "$api/auth/login" -ContentType "application/x-www-form-urlencoded" `
            -Body @{ username = $user; password = $password } | Out-Null; return $true } catch { return $false }
}
foreach ($pair in @(@("qa_lab", "embryologist"), @("qa_vet", "veterinarian"), @("qa_research", "researcher"))) {
    if (-not (Test-Login $pair[0])) {
        $body = @{ username = $pair[0]; password = $password; role = $pair[1]; email = "$($pair[0])@ovulite-qa.org"; full_name = $pair[0] } | ConvertTo-Json
        Invoke-RestMethod -Method Post -Uri "$api/admin/users" -Headers $headers -ContentType "application/json" -Body $body | Out-Null
    }
}
if (-not (Test-Login "qa_viewer")) {
    $body = @{ username = "qa_viewer"; password = $password; email = "qa_viewer@ovulite-qa.org"; full_name = "QA Viewer" } | ConvertTo-Json
    $viewer = Invoke-RestMethod -Method Post -Uri "$api/auth/register" -ContentType "application/json" -Body $body
    Invoke-RestMethod -Method Post -Uri "$api/admin/users/$($viewer.user_id)/approve" -Headers $headers | Out-Null
}

Write-Host ""
Write-Host "Ovulite is running on a copy of the development data. Open http://localhost:5174" -ForegroundColor Green
Write-Host ""
Write-Host "  Role            Username       Password"
Write-Host "  Administrator   admin          ovulite2026"
Write-Host "  Embryologist    qa_lab         $password"
Write-Host "  Veterinarian    qa_vet         $password"
Write-Host "  Researcher      qa_research    $password"
Write-Host "  Viewer          qa_viewer      $password"
Write-Host ""
Write-Host "What to try, step by step: docs\CHECKING.md. Automated user journeys: cd frontend; npm run e2e:journeys"
