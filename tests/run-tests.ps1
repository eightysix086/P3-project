# Use this PowerShell wrapper to run tests with the private test settings. It validates the target and
# disables real assistant calls before handing the arguments through to pytest.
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
if (-not (Test-Path -LiteralPath $python)) {
    # Display this error and stop so the script cannot proceed with incomplete settings.
    throw "Missing .venv. Create the project virtual environment and install backend/requirements-dev.txt."
}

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
if ($env:POSTGRES_DB -cne "p3_test") { throw "Tests are restricted to POSTGRES_DB=p3_test." }
# Require PostgreSQL to run on the same machine.
if ($env:DATABASE_HOST -notin @("127.0.0.1", "localhost", "::1")) { throw "Tests are restricted to loopback PostgreSQL hosts." }
# Require both a database username and a password.
if (-not $env:POSTGRES_USER -or -not $env:POSTGRES_PASSWORD) { throw "Test database credentials are required." }

# Use a fixed secret for synthetic test sessions.
$env:SESSION_SECRET = "phase1-test-only-session-secret-32-bytes-minimum"
# Allow the test client to send its cookie over local HTTP.
$env:SESSION_COOKIE_SECURE = "false"
# Disable real assistant model calls during tests.
$env:ASSISTANT_LIVE_ENABLED = "false"
# Tell Python where it can import the project backend.
$env:PYTHONPATH = Join-Path $repoRoot "backend"
# Start pytest and pass along any options the caller supplied.
& $python -m pytest @args
# Return the test runner’s exit code to the caller.
exit $LASTEXITCODE
