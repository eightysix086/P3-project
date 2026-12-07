# Use this PowerShell wrapper to update the dedicated test database to the latest migration before running
# integration tests. It checks the database target before starting Alembic.
# Stop the script when a command reports an error.
$ErrorActionPreference = "Stop"
# Find the repository folder one level above this script.
$repoRoot = Split-Path -Parent $PSScriptRoot
# Point to the private test settings beside this script.
$envFile = Join-Path $PSScriptRoot ".env.test"
# Find the Python executable inside the project’s Windows virtual environment.
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"

# Stop early if the private test settings are missing.
if (-not (Test-Path -LiteralPath $envFile)) {
    # Display this error and stop so the script cannot proceed with incomplete settings.
    throw "Missing tests/.env.test. Copy tests/env.test.example and configure a dedicated p3_test role first."
}
# Stop early if the virtual environment has no Python executable.
if (-not (Test-Path -LiteralPath $python)) { throw "Missing project virtual environment at .venv." }

# Read each line of the private test settings in turn.
foreach ($line in Get-Content -LiteralPath $envFile) {
    # Remove spaces from both ends of this line.
    $trimmed = $line.Trim()
    # Skip empty lines and lines that begin with the comment marker.
    if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
    # Split once at the equals sign to separate the name from its value.
    $parts = $trimmed -split "=", 2
    # Reject a line that has no equals sign.
    if ($parts.Count -ne 2) { throw "Invalid line in tests/.env.test." }
    # Read the setting name and remove surrounding spaces.
    $name = $parts[0].Trim()
    # Read the setting value and remove surrounding spaces.
    $value = $parts[1].Trim()
    # Accept only the listed database settings.
    if ($name -notin @("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD", "DATABASE_HOST", "DATABASE_PORT")) {
        # Display this error and stop so the script cannot proceed with incomplete settings.
        throw "Unexpected setting in tests/.env.test: $name"
    }
    # Load this setting for this running script and the programs it starts.
    [Environment]::SetEnvironmentVariable($name, $value, "Process")
}

# Require the dedicated p3_test database.
if ($env:POSTGRES_DB -cne "p3_test") { throw "Migrations in this script are restricted to POSTGRES_DB=p3_test." }
# Require PostgreSQL to run on the same machine.
if ($env:DATABASE_HOST -notin @("127.0.0.1", "localhost", "::1")) { throw "Migrations are restricted to loopback PostgreSQL hosts." }
# Require both a database username and a password.
if (-not $env:POSTGRES_USER -or -not $env:POSTGRES_PASSWORD) { throw "Test database credentials are required." }
# Tell Python where it can import the project backend.
$env:PYTHONPATH = Join-Path $repoRoot "backend"
# Switch to the backend folder so Alembic can find its settings.
Push-Location (Join-Path $repoRoot "backend")
# Try to apply the database updates and arrange to restore the starting folder afterward.
try {
    # Apply all pending migrations to the test database.
    & $python -m alembic upgrade head
    # Pass on Alembic’s failure code if the migration fails.
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
# Run the folder cleanup whether the migration succeeds or fails.
} finally {
    # Return to the folder where the script began.
    Pop-Location
}
