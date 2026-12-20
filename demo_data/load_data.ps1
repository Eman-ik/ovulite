<#
Loads the Ovulite demonstration's data (20 December 2026, migration 072, cleaned for the repository) into a NEW, EMPTY
PostgreSQL database, and puts the demonstration's models and grading images where the development app reads them.
See demo_data/README.md.

  .\demo_data\load_data.ps1 -DatabaseUrl "postgresql://USER:PASSWORD@127.0.0.1:5432/ovulite_demo_copy"

Needs PostgreSQL 17 or newer (the backup was made by pg_dump 17) and the repository's backend venv.
#>
param(
    [Parameter(Mandatory = $true)][string]$DatabaseUrl,
    [string]$PgBin = "C:\Program Files\PostgreSQL\17\bin",
    [string]$DevPassword = "ovulite2026"
)
$ErrorActionPreference = "Stop"
$Here = $PSScriptRoot

# Programs write notices to stderr; Windows PowerShell can turn those into errors. Judge them by their exit code only.
function Invoke-Program {
    $ErrorActionPreference = "Continue"
    $exe = $args[0]
    $rest = @($args | Select-Object -Skip 1)
    & $exe @rest 2>&1 | ForEach-Object { "$_" }
}

# The repository: the nearest folder above this one that holds backend\app\main.py.
$Repo = $Here
while ($Repo -and -not (Test-Path (Join-Path $Repo "backend\app\main.py"))) { $Repo = Split-Path $Repo -Parent }
if (-not $Repo) { throw "Run this from the ovulite repository's demo_data folder." }
$Python = Join-Path $Repo "backend\venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Not found: $Python. Create the backend venv first (docs/RUNNING.md)." }

$PgRestore = Join-Path $PgBin "pg_restore.exe"
$Psql = Join-Path $PgBin "psql.exe"
foreach ($exe in @($PgRestore, $Psql)) {
    if (-not (Test-Path $exe)) { throw "Not found: $exe. Install PostgreSQL 17, or pass -PgBin." }
}
$ver = (Invoke-Program $PgRestore --version | Out-String).Trim()
if (-not ($ver -match " (\d+)\.")) { throw "Cannot read the version of $PgRestore" }
if ([int]$Matches[1] -lt 17) { throw "$ver is too old: the backup was made by pg_dump 17." }

function Read-Value([string]$sql) {
    $out = Invoke-Program $Psql -X -v ON_ERROR_STOP=1 -tA -d $DatabaseUrl -c $sql
    if ($LASTEXITCODE -ne 0) { throw "The database refused: $sql" }
    return ($out | Out-String).Trim()
}

# 1. The database must be empty: this never writes over anyone's tables.
$tables = [int](Read-Value "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")
if ($tables -ne 0) { throw "The database already has $tables tables. Create a new, empty database and pass its address." }

# 2. Check the backup, then restore it.
$Dump = Join-Path $Here "database\ovulite-demo.dump"
$manifest = Get-Content (Join-Path $Here "database\manifest.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$sha = (Get-FileHash $Dump -Algorithm SHA256).Hash.ToLower()
if ($sha -ne $manifest.dump_sha256) { throw "The backup file is damaged (its SHA-256 differs). Pull the repository again." }
Write-Host "Restoring the backup (about a minute)..."
Invoke-Program $PgRestore --no-owner --no-privileges --exit-on-error -d $DatabaseUrl $Dump | Write-Host
if ($LASTEXITCODE -ne 0) { throw "pg_restore failed (see above)." }

# 3. The restored database must hold what the backup's manifest says.
$migration = Read-Value "SELECT version_num FROM alembic_version"
if ($migration -ne $manifest.migration) { throw "Migration $migration, expected $($manifest.migration)." }
foreach ($table in @("et_transfers", "recipients", "embryos", "users")) {
    $n = [int](Read-Value "SELECT count(*) FROM $table")
    $want = [int]$manifest.counts.$table
    if ($n -ne $want) { throw "$table holds $n rows, expected $want." }
    Write-Host ("  {0,-14} {1,6}" -f $table, $n)
}

# 4. Models and grading images, where the development app reads them (both folders are ignored by git).
$Artifacts = Join-Path $Repo "ml\artifacts"
New-Item -ItemType Directory -Force $Artifacts | Out-Null
Copy-Item (Join-Path $Here "ml_artifacts\*") $Artifacts -Recurse -Force
$Uploads = Join-Path $Repo "uploads"
New-Item -ItemType Directory -Force $Uploads | Out-Null
Copy-Item (Join-Path $Here "grading_images\*") $Uploads -Recurse -Force
Write-Host "Models copied to $Artifacts; grading images to $Uploads."

# 5. Every account of this copy signs in with the development password.
$env:DATABASE_URL = $DatabaseUrl
$env:ENVIRONMENT = "development"
$env:OVULITE_DEV_PASSWORD = $DevPassword
Push-Location (Join-Path $Repo "backend")
try {
    Invoke-Program $Python (Join-Path $Here "reset_passwords.py") | Write-Host
    if ($LASTEXITCODE -ne 0) { throw "Resetting the passwords failed (see above)." }
} finally {
    Pop-Location
    Remove-Item Env:\OVULITE_DEV_PASSWORD
}

$DemoModel = Join-Path $Here "demo_model\ovulite-2026-12-03"
Write-Host ""
Write-Host "Done. Start the backend from backend\ in PowerShell with:"
Write-Host "  `$env:ENVIRONMENT = 'development'"
Write-Host "  `$env:DATABASE_URL = '<the same address>'"
Write-Host "  `$env:OVULITE_DEMO_MODEL = '$DemoModel'"
Write-Host "  `$env:OVULITE_PUBLIC_SIGNUP = 'true'   # viewers sign in only with it"
Write-Host "  .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
Write-Host "Then the frontend (npm run dev in frontend\) and open http://localhost:5174 (not 127.0.0.1)."
