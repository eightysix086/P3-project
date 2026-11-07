# Apply migrations only to the dedicated, non-superuser loopback p3_test database.
# The allow-list and process-scoped variables prevent accidental development-DB use.
$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $PSScriptRoot ".env.test"
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $envFile)) {
    throw "Missing tests/.env.test. Copy tests/env.test.example and configure a dedicated p3_test role first."
}
if (-not (Test-Path -LiteralPath $python)) { throw "Missing project virtual environment at .venv." }

foreach ($line in Get-Content -LiteralPath $envFile) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
    $parts = $trimmed -split "=", 2
    if ($parts.Count -ne 2) { throw "Invalid line in tests/.env.test." }
    $name = $parts[0].Trim()
    $value = $parts[1].Trim()
    if ($name -notin @("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD", "DATABASE_HOST", "DATABASE_PORT")) {
        throw "Unexpected setting in tests/.env.test: $name"
    }
    [Environment]::SetEnvironmentVariable($name, $value, "Process")
}

if ($env:POSTGRES_DB -cne "p3_test") { throw "Migrations in this script are restricted to POSTGRES_DB=p3_test." }
if ($env:DATABASE_HOST -notin @("127.0.0.1", "localhost", "::1")) { throw "Migrations are restricted to loopback PostgreSQL hosts." }
if (-not $env:POSTGRES_USER -or -not $env:POSTGRES_PASSWORD) { throw "Test database credentials are required." }
$env:PYTHONPATH = Join-Path $repoRoot "backend"
Push-Location (Join-Path $repoRoot "backend")
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
