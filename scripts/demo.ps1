<#
The demo stack in Docker on this laptop (docker-compose.demo.yml; DEC-107).

    scripts\demo.ps1 start    # start the demo as it was built: its containers, nothing rebuilt or migrated
    scripts\demo.ps1 up -Build     # build images from the code checked out now, start, import once, add logins
    scripts\demo.ps1 reset -Build  # back to a clean demo: wipe the demo database and uploads, then up -Build
    scripts\demo.ps1 down     # stop it (the data stays)
    scripts\demo.ps1 status
    scripts\demo.ps1 backup   # the database and the uploads folder, into backups\demo\<time>\ (git-ignored)
    scripts\demo.ps1 restore -From backups\demo\<time>   # put that backup back, replacing what the demo holds

The first `up` writes .env.demo (git-ignored) with generated passwords and the secret key. The logins are admin,
demo_lab, demo_vet and demo_research: the administrator's password is DEMO_ADMIN_PASSWORD there, the staff's
DEMO_STAFF_PASSWORD. A visitor has no login (DEC-150; demo_viewer is kept, and refused while sign-up is closed). The app is at http://localhost:5174. The development servers (ports 8000 and 5174) must
be stopped first. The literature model (about 1.3 GB) downloads on the first `up` and survives a reset.

`up` and `reset` build the images from the code checked out now, and the backend migrates the demo database to it
when it starts: they need -Build, so that the demo as rehearsed (release 0.11.0, DEC-142) is never rebuilt by accident.
`start` starts the containers already made, with their release and their time zone.

A backup (SRS REL-6; DEC-107 step 17) is a pg_dump of the demo database, a copy of its uploads folder and a manifest:
when, which commit, the migration, the dump's SHA-256 and the number of rows in the main tables. A restore refuses a dump
whose SHA-256 differs from its manifest, and fails if the restored tables do not hold the manifest's counts. The
rehearsal (docs/DEMO_SCRIPT.md) is: backup, scripts/demo_rehearsal.py, restore. Every graded image is kept in the
uploads volume (SRS FR6.9; OVULITE_UPLOADS_DIR in docker-compose.demo.yml), so a backup copies it and a restore
puts it back.
#>
param(
    [ValidateSet("start", "up", "reset", "down", "status", "backup", "restore")][string]$Action = "start",
    [string]$From,
    # up and reset build from the code checked out now; without this switch they refuse (the demo stays as rehearsed).
    [switch]$Build
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$EnvFile = Join-Path $Root ".env.demo"
$Compose = @("compose", "--env-file", $EnvFile, "-f", (Join-Path $Root "docker-compose.demo.yml"))
# Containers keep UTC unless told otherwise; the backend takes this laptop's offset so that its "today" is the
# browser's (in UTC, a transfer dated today was refused as future between midnight and 5 a.m. here). A fixed offset in
# POSIX form, which needs no time-zone files in the image; a change of clocks needs a restart of the stack.
$Offset = [TimeZoneInfo]::Local.GetUtcOffset([DateTime]::Now)
$env:DEMO_TZ = "HOST{0}{1}" -f $(if ($Offset -lt [TimeSpan]::Zero) { "+" } else { "-" }), $Offset.Duration().ToString("hh\:mm")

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

function Test-DockerEngine {
    # docker writes "cannot connect" to stderr; under "Stop" Windows PowerShell 5.1 would make that fatal.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & docker info --format "{{.ServerVersion}}" *> $null } finally { $ErrorActionPreference = $previous }
    return ($LASTEXITCODE -eq 0)
}

function Assert-Docker {
    # After a restart Docker Desktop is closed; start it and wait for its engine rather than fail.
    if (Test-DockerEngine) { return }
    $desktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $desktop)) { throw "Docker is not running and Docker Desktop was not found at $desktop." }
    Write-Host "Starting Docker Desktop..."
    Start-Process $desktop
    $deadline = (Get-Date).AddMinutes(4)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 5
        if (Test-DockerEngine) { Write-Host "Docker is running."; return }
    }
    throw "Docker Desktop did not start within 4 minutes; start it by hand and run this again."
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
    # The literature assistant's 60 licensed papers (SRS FR9.10, DEC-107 step 13); adds only what is missing.
    Invoke-Compose exec -T backend python scripts/seed_literature.py
}

# The tables a backup's manifest counts, and a restore checks.
$CountedTables = @("organizations", "users", "clients", "donors", "sires", "recipients", "opu_sessions", "ivf_batches",
    "embryos", "et_transfers", "pregnancy_checks", "insemination_cycles", "client_orders", "predictions",
    "embryo_ai_assessments", "review_flags", "literature_documents", "literature_chunks")

function Invoke-Sql([string]$Sql, [string]$Database = "ovulite") {
    Invoke-Compose exec -T db psql -U ovulite -d $Database -v ON_ERROR_STOP=1 -At -F "=" -c $Sql
}

function Get-Counts {
    $sql = ($CountedTables | ForEach-Object { "select '$_', count(*) from $_" }) -join " union all "
    $counts = [ordered]@{}
    foreach ($row in (Invoke-Sql $sql)) {
        if ("$row" -match '^([a-z_]+)=(\d+)$') { $counts[$Matches[1]] = [int64]$Matches[2] }
    }
    return $counts
}

function Wait-Database {
    $deadline = (Get-Date).AddMinutes(2)
    while ((Get-Date) -lt $deadline) {
        $previous = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try { & docker @Compose exec -T db pg_isready -U ovulite -d postgres *> $null } finally { $ErrorActionPreference = $previous }
        if ($LASTEXITCODE -eq 0) { return }
        Start-Sleep -Seconds 2
    }
    throw "The demo database did not start within 2 minutes."
}

function Invoke-Backup {
    $stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
    $dir = Join-Path $Root "backups\demo\$stamp"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $dump = Join-Path $dir "ovulite-demo.dump"
    Invoke-Compose exec -T db pg_dump -U ovulite -d ovulite -Fc -f /tmp/ovulite-demo.dump | Out-Null
    Invoke-Compose cp db:/tmp/ovulite-demo.dump $dump | Out-Null
    Invoke-Compose exec -T db rm -f /tmp/ovulite-demo.dump | Out-Null
    Invoke-Compose cp backend:/app/uploads (Join-Path $dir "uploads") | Out-Null
    $migration = (Invoke-Sql "select version_num from alembic_version") | Where-Object { "$_" -match '^\d{3}_' } | Select-Object -First 1
    $manifest = [ordered]@{
        taken_at        = (Get-Date).ToString("o")
        commit          = "$(& git -C $Root rev-parse HEAD)".Trim()
        migration       = "$migration".Trim()
        dump_sha256     = (Get-FileHash $dump -Algorithm SHA256).Hash.ToLower()
        dump_bytes      = (Get-Item $dump).Length
        uploaded_files  = @(Get-ChildItem (Join-Path $dir "uploads") -Recurse -File -ErrorAction SilentlyContinue).Count
        counts          = Get-Counts
    }
    $manifest | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $dir "manifest.json") -Encoding utf8
    Write-Host "Backup written to backups\demo\$stamp ($([math]::Round($manifest.dump_bytes / 1MB, 1)) MB dump, $($manifest.uploaded_files) uploaded file(s), migration $($manifest.migration))."
    Write-Host "Restore it with: scripts\demo.ps1 restore -From backups\demo\$stamp"
}

function Invoke-Restore {
    if (-not $From) { throw "Name the backup: scripts\demo.ps1 restore -From backups\demo\<time>" }
    $dir = (Resolve-Path $From).Path
    $dump = Join-Path $dir "ovulite-demo.dump"
    $manifestFile = Join-Path $dir "manifest.json"
    if (-not (Test-Path $dump) -or -not (Test-Path $manifestFile)) { throw "$dir holds no ovulite-demo.dump and manifest.json." }
    $manifest = Get-Content $manifestFile -Raw | ConvertFrom-Json
    if ((Get-FileHash $dump -Algorithm SHA256).Hash.ToLower() -ne $manifest.dump_sha256) {
        throw "The dump's SHA-256 differs from its manifest: it is not the file that was backed up. Nothing restored."
    }
    $started = Get-Date
    Invoke-Compose up -d db | Out-Null
    Wait-Database
    # Nothing may hold the database while it is replaced.
    Invoke-Compose stop frontend backend | Out-Null
    Invoke-Compose cp $dump db:/tmp/restore.dump | Out-Null
    Invoke-Sql "drop database if exists ovulite with (force)" "postgres" | Out-Null
    Invoke-Sql "create database ovulite owner ovulite" "postgres" | Out-Null
    Invoke-Compose exec -T db pg_restore -U ovulite -d ovulite --exit-on-error /tmp/restore.dump | Out-Null
    Invoke-Compose exec -T db rm -f /tmp/restore.dump | Out-Null
    Invoke-Compose start backend | Out-Null
    Wait-Backend
    Invoke-Compose exec -T backend sh -c "rm -rf /app/uploads/* /app/uploads/.[!.]*" | Out-Null
    $uploads = Join-Path $dir "uploads"
    if (Test-Path $uploads) { Invoke-Compose cp "$uploads\." backend:/app/uploads | Out-Null }
    Invoke-Compose start frontend | Out-Null
    $counts = Get-Counts
    $differ = @()
    foreach ($table in $manifest.counts.PSObject.Properties) {
        if ($counts[$table.Name] -ne [int64]$table.Value) { $differ += "$($table.Name): $($counts[$table.Name]) restored, $($table.Value) backed up" }
    }
    if ($differ.Count) { throw "The restored database differs from the backup:`n$($differ -join "`n")" }
    $minutes = [math]::Round(((Get-Date) - $started).TotalMinutes, 1)
    Write-Host "Restored backups\demo\$(Split-Path $dir -Leaf) in $minutes minute(s): every counted table matches its manifest ($($CountedTables.Count) tables)."
}

if (-not (Test-Path $EnvFile)) {
    @(
        "# The demo stack's secrets (scripts/demo.ps1). Git-ignored; keep it off chat and screenshots.",
        "DEMO_DB_PASSWORD=$(New-Secret 24)",
        "DEMO_SECRET_KEY=$(New-Secret 48)",
        "DEMO_ADMIN_PASSWORD=$(New-Secret 16)",
        "DEMO_STAFF_PASSWORD=$(New-Secret 14)",
        "DEMO_VIEWER_PASSWORD=$(New-Secret 14)"
    ) | Set-Content -Path $EnvFile -Encoding ascii
    Write-Host "Wrote .env.demo with new passwords."
}
# The viewer is an outsider: their password is their own (owner, 25 November). An older .env.demo is given one.
if (-not (Select-String -Path $EnvFile -Pattern "^DEMO_VIEWER_PASSWORD=" -Quiet)) {
    Add-Content -Path $EnvFile -Value "DEMO_VIEWER_PASSWORD=$(New-Secret 14)" -Encoding ascii
    Write-Host "Added DEMO_VIEWER_PASSWORD to .env.demo."
}

switch ($Action) {
    "start" {
        # The demo as it was built: the existing containers, never a new image or a migration (DEC-129).
        Assert-Docker
        Assert-PortsFree
        Invoke-Compose start
        Wait-Backend
        $health = Invoke-RestMethod "http://127.0.0.1:8000/health" -TimeoutSec 10
        Write-Host ""
        Write-Host "Ovulite demo, release $($health.version), as built: http://localhost:5174"
    }
    "up" {
        if (-not $Build) {
            throw "up builds the images from the code checked out now and migrates the demo database to it. The demo " +
                "stays as it was rehearsed: use scripts\demo.ps1 start. To build anyway: scripts\demo.ps1 up -Build"
        }
        Assert-Docker
        Assert-PortsFree
        Invoke-Compose up -d --build
        Wait-Backend
        Invoke-Seed
        Write-Host ""
        Write-Host "Ovulite demo: http://localhost:5174"
        Write-Host "Logins: admin, demo_lab, demo_vet, demo_research (passwords in .env.demo). A visitor needs none."
    }
    "reset" {
        if (-not $Build) {
            throw "reset wipes the demo and builds it again from the code checked out now. The demo stays as rehearsed: " +
                "restore its backup instead (scripts\demo.ps1 restore -From backups\demo\<time>). To build anyway: " +
                "scripts\demo.ps1 reset -Build"
        }
        Assert-Docker
        Invoke-Compose down
        foreach ($volume in "ovulite-demo_demo_pgdata", "ovulite-demo_demo_uploads", "ovulite-demo_demo_runtime") {
            & docker volume rm $volume 2>$null | Out-Null
        }
        Write-Host "Demo database and uploads wiped."
        & $PSCommandPath up -Build
    }
    "down" { Assert-Docker; Invoke-Compose down }
    "status" { Assert-Docker; Invoke-Compose ps }
    "backup" { Assert-Docker; Invoke-Backup }
    "restore" { Assert-Docker; Invoke-Restore }
}
