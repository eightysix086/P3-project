# This wrapper loads only the allow-listed test environment, enforces a loopback
# p3_test target, disables live assistant calls, and delegates assertions to pytest.
$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $PSScriptRoot ".env.test"
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $envFile)) {
    throw "Missing tests/.env.test. Copy tests/env.test.example and configure a dedicated p3_test role first."
}
if (-not (Test-Path -LiteralPath $python)) {
    throw "Missing .venv. Create the project virtual environment and install backend/requirements-dev.txt."
}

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

if ($env:POSTGRES_DB -cne "p3_test") { throw "Tests are restricted to POSTGRES_DB=p3_test." }
if ($env:DATABASE_HOST -notin @("127.0.0.1", "localhost", "::1")) { throw "Tests are restricted to loopback PostgreSQL hosts." }
if (-not $env:POSTGRES_USER -or -not $env:POSTGRES_PASSWORD) { throw "Test database credentials are required." }

$env:SESSION_SECRET = "phase1-test-only-session-secret-32-bytes-minimum"
$env:SESSION_COOKIE_SECURE = "false"
$env:ASSISTANT_LIVE_ENABLED = "false"
$env:PYTHONPATH = Join-Path $repoRoot "backend"
& $python -m pytest @args
exit $LASTEXITCODE
