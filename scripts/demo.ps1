<#
The demo stack in Docker on this laptop (docker-compose.demo.yml; DEC-107).

    scripts\demo.ps1 up       # build, start, import the datasets once, add one login per role
    scripts\demo.ps1 reset    # back to a clean demo: wipe the demo database and uploads, then up
    scripts\demo.ps1 down     # stop it (the data stays)
    scripts\demo.ps1 status

The first `up` writes .env.demo (git-ignored) with generated passwords and the secret key. The logins are admin,
demo_lab, demo_vet, demo_research and demo_viewer: the administrator's password is DEMO_ADMIN_PASSWORD there, the
others' DEMO_STAFF_PASSWORD. The app is at http://localhost:5174. The development servers (ports 8000 and 5174) must
be stopped first. The literature model (about 1.3 GB) downloads on the first `up` and survives a reset.
#>
param([ValidateSet("up", "reset", "down", "status")][string]$Action = "up")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$EnvFile = Join-Path $Root ".env.demo"
$Compose = @("compose", "--env-file", $EnvFile, "-f", (Join-Path $Root "docker-compose.demo.yml"))

function New-Secret([int]$Length) {
    $alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    $bytes = New-Object byte[] $Length
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $alphabet[$_ % $alphabet.Length] })
}

function Invoke-Compose {
    # Docker writes its progress to stderr, which Windows PowerShell 5.1 would turn into a terminating error under
    # $ErrorActionPreference = "Stop"; success is judged by the exit code instead.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & docker @Compose @args 2>&1 | ForEach-Object { "$_" } } finally { $ErrorActionPreference = $previous }
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($args -join ' ') failed (exit $LASTEXITCODE)" }
}

function Assert-PortsFree {
    foreach ($port in 8000, 5174) {
        $owner = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($owner) {
            $name = (Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue).ProcessName
            if ($name -notin @("com.docker.backend", "wslrelay", "vpnkit", "docker", "dockerd")) {
                throw "Port $port is in use by $name (pid $($owner.OwningProcess)). Stop the development servers first."
            }
        }
    }
}

function Wait-Backend {
    Write-Host "Waiting for the backend (migrations run on its first start)..."
    $deadline = (Get-Date).AddMinutes(10)
    while ((Get-Date) -lt $deadline) {
        try {
            if ((Invoke-WebRequest "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200) { return }
        } catch { Start-Sleep -Seconds 3 }
    }
    throw "The backend did not answer within 10 minutes; see: docker compose -f docker-compose.demo.yml logs backend"
}

function Invoke-Seed {
    $count = "$(Invoke-Compose exec -T db psql -U ovulite -d ovulite -At -c "select count(*) from et_transfers")".Trim()
    if ($count -eq "0") {
        Write-Host "Importing the datasets (931 transfers and their records)..."
        Invoke-Compose exec -T backend sh -c 'python scripts/import_ovulite_datasets.py --datasets /app/OVULITE_DATASETS --database-url "$DATABASE_URL" --commit --report-dir /app/.runtime/import-report > /app/.runtime/import.log 2>&1; status=$?; tail -8 /app/.runtime/import.log; exit $status'
    } else {
        Write-Host "The demo database already holds $count transfers; nothing imported."
    }
    Invoke-Compose exec -T backend python scripts/seed_demo_accounts.py
}

if (-not (Test-Path $EnvFile)) {
    @(
        "# The demo stack's secrets (scripts/demo.ps1). Git-ignored; keep it off chat and screenshots.",
        "DEMO_DB_PASSWORD=$(New-Secret 24)",
        "DEMO_SECRET_KEY=$(New-Secret 48)",
        "DEMO_ADMIN_PASSWORD=$(New-Secret 16)",
        "DEMO_STAFF_PASSWORD=$(New-Secret 14)"
    ) | Set-Content -Path $EnvFile -Encoding ascii
    Write-Host "Wrote .env.demo with new passwords."
}

switch ($Action) {
    "up" {
        Assert-PortsFree
        Invoke-Compose up -d --build
        Wait-Backend
        Invoke-Seed
        Write-Host ""
        Write-Host "Ovulite demo: http://localhost:5174"
        Write-Host "Logins: admin, demo_lab, demo_vet, demo_research, demo_viewer (passwords in .env.demo)."
    }
    "reset" {
        Invoke-Compose down
        foreach ($volume in "ovulite-demo_demo_pgdata", "ovulite-demo_demo_uploads", "ovulite-demo_demo_runtime") {
            & docker volume rm $volume 2>$null | Out-Null
        }
        Write-Host "Demo database and uploads wiped."
        & $PSCommandPath up
    }
    "down" { Invoke-Compose down }
    "status" { Invoke-Compose ps }
}
