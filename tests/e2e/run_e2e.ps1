$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$port = 8502
$baseUrl = "http://127.0.0.1:$port"
$resultsDir = Join-Path $repoRoot "test-results\e2e"
$null = New-Item -ItemType Directory -Force -Path $resultsDir

if (-not (Test-Path $python)) {
    throw "Project virtual environment not found: $python"
}
try {
    $null = Invoke-WebRequest -Uri "$baseUrl/_stcore/health" -TimeoutSec 2
    throw "Port $port is already serving a process. Stop it or update tests/e2e/run_e2e.ps1 before running fixtures."
} catch {
    if ($_.Exception.Message -like "Port $port is already serving*") { throw }
}

$tokenBytes = [System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32)
$env:SEMORA_E2E_FIXTURES = "1"
$env:SEMORA_E2E_TOKEN = [Convert]::ToHexString($tokenBytes).ToLowerInvariant()
$env:SEMORA_E2E_URL = $baseUrl
$serverOut = Join-Path $resultsDir "streamlit.stdout.log"
$serverErr = Join-Path $resultsDir "streamlit.stderr.log"
$server = $null
$testExitCode = 1

try {
    $server = Start-Process -FilePath $python `
        -ArgumentList @("-m", "streamlit", "run", "app.py", "--server.address", "127.0.0.1", "--server.port", "$port", "--server.headless", "true") `
        -WorkingDirectory $repoRoot -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput $serverOut -RedirectStandardError $serverErr

    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        if ($server.HasExited) {
            throw "Local Streamlit fixture server exited early. See $serverErr"
        }
        try {
            $health = Invoke-WebRequest -Uri "$baseUrl/_stcore/health" -TimeoutSec 2
            if ($health.StatusCode -eq 200) { $ready = $true; break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw "Timed out waiting for the local fixture server. See $serverErr" }

    & $python -B -m unittest discover -s (Join-Path $repoRoot "tests\e2e") -p "test_*.py" -v
    $testExitCode = $LASTEXITCODE
} finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
        $null = $server.WaitForExit(5000)
    }
    Remove-Item Env:SEMORA_E2E_FIXTURES -ErrorAction SilentlyContinue
    Remove-Item Env:SEMORA_E2E_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:SEMORA_E2E_URL -ErrorAction SilentlyContinue
}

exit $testExitCode
