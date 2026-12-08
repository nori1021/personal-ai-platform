# Shared helpers for setup/start/stop/health-check. Dot-source this file.
$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend'
$VenvPython = Join-Path $BackendDir '.venv\Scripts\python.exe'
$RunDir = Join-Path $RepoRoot 'data\run'
$LogDir = Join-Path $RepoRoot 'data\logs'
$BackendPort = 8000
$FrontendDevPort = 5173
$OllamaUrl = 'http://127.0.0.1:11434'

function Write-Step([string]$Message) { Write-Host "==> $Message" -ForegroundColor Cyan }
function Write-Ok([string]$Message) { Write-Host "  [OK]   $Message" -ForegroundColor Green }
function Write-Warn([string]$Message) { Write-Host "  [WARN] $Message" -ForegroundColor Yellow }
function Write-Fail([string]$Message) { Write-Host "  [FAIL] $Message" -ForegroundColor Red }

function Find-Python {
    # Returns the path of a Python >= 3.11 interpreter, or $null.
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in '3.13', '3.12', '3.11') {
            try {
                $exe = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $exe) { $candidates += $exe.Trim() }
            } catch { }
        }
    }
    $onPath = Get-Command python -ErrorAction SilentlyContinue
    if ($onPath -and $onPath.Source -notlike '*WindowsApps*') { $candidates += $onPath.Source }
    foreach ($v in '313', '312', '311') {
        $candidates += Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
    }
    foreach ($candidate in $candidates) {
        if (-not (Test-Path $candidate)) { continue }
        $ok = & $candidate -c "import sys; print(int(sys.version_info >= (3, 11)))" 2>$null
        if ($ok -eq '1') { return $candidate }
    }
    return $null
}

function Test-Http([string]$Url, [int]$TimeoutSec = 3) {
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec
        return $response.StatusCode -lt 400
    } catch {
        return $false
    }
}

function Get-ProjectProcesses {
    # Processes started by start.ps1: uvicorn for this app and the Vite dev server of this repo.
    $escaped = [regex]::Escape($FrontendDir)
    Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -and (
            ($_.CommandLine -match 'uvicorn' -and $_.CommandLine -match 'app\.main:app') -or
            ($_.CommandLine -match 'vite' -and $_.CommandLine -match $escaped)
        )
    }
}

function Start-Detached([string]$CommandLine, [string]$WorkingDirectory) {
    # Win32_Process.Create does not inherit this console's handles, so the caller can exit
    # (or be piped) without waiting for the server. Returns the PID of the cmd.exe wrapper.
    $startup = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
    $result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine               = $CommandLine
        CurrentDirectory          = $WorkingDirectory
        ProcessStartupInformation = $startup
    }
    if ($result.ReturnValue -ne 0) { throw "Failed to start process (Win32 code $($result.ReturnValue))" }
    return [int]$result.ProcessId
}

function Stop-ProcessTree([int]$ProcessId) {
    Get-CimInstance Win32_Process -Filter "ParentProcessId=$ProcessId" -ErrorAction SilentlyContinue |
        ForEach-Object { Stop-ProcessTree $_.ProcessId }
    Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
}
