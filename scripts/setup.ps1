<#
.SYNOPSIS
  Prepares the Personal AI Platform on Windows (no administrator rights required).
.DESCRIPTION
  Checks the environment, creates the Python virtual environment, installs backend and
  frontend dependencies, builds the frontend, applies database migrations and creates the
  first admin API key. Models are NOT downloaded unless -PullDefaultModel is given.
.PARAMETER PullDefaultModel
  Download the default model (qwen2.5:1.5b, about 1 GB) with Ollama if it is missing.
#>
param(
    [switch]$PullDefaultModel
)

. (Join-Path $PSScriptRoot '_common.ps1')

Write-Step 'Checking environment'
$os = (Get-CimInstance Win32_OperatingSystem).Caption
Write-Ok "OS: $os"
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Write-Ok "RAM: $ramGb GB"

$python = Find-Python
if (-not $python) {
    Write-Fail 'Python 3.11+ not found. Install it with: winget install -e --id Python.Python.3.12 --scope user'
    exit 1
}
Write-Ok "Python: $(& $python --version) ($python)"

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Fail 'Node.js not found. Install it with: winget install -e --id OpenJS.NodeJS.LTS'
    exit 1
}
Write-Ok "Node.js: $(node --version), npm $(npm --version)"

if (Get-Command git -ErrorAction SilentlyContinue) { Write-Ok "Git: $(git --version)" } else { Write-Warn 'Git not found (optional)' }

$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($smi) {
    $gpu = & nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader 2>$null
    Write-Ok "GPU: $gpu"
} else {
    Write-Warn 'nvidia-smi not found: GPU metrics will show Unavailable and Ollama may run on CPU.'
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) {
    Write-Ok "Ollama CLI: $(& ollama --version 2>$null)"
} else {
    Write-Warn 'Ollama not found. Install it from https://ollama.com/download (Windows installer, no admin needed).'
}
if (Test-Http "$OllamaUrl/api/version") { Write-Ok "Ollama server reachable at $OllamaUrl" }
else { Write-Warn "Ollama server not reachable at $OllamaUrl. Start the Ollama app before using chat." }

Write-Step 'Configuring .env'
$envFile = Join-Path $RepoRoot '.env'
if (-not (Test-Path $envFile)) {
    Copy-Item (Join-Path $RepoRoot '.env.example') $envFile
    Write-Ok 'Created .env from .env.example'
} else {
    Write-Ok '.env already exists (left unchanged)'
}

Write-Step 'Backend: Python virtual environment and dependencies'
if (-not (Test-Path $VenvPython)) {
    & $python -m venv (Join-Path $BackendDir '.venv')
    if ($LASTEXITCODE -ne 0) { Write-Fail 'Could not create the virtual environment'; exit 1 }
}
& $VenvPython -m pip install --disable-pip-version-check -q -r (Join-Path $BackendDir 'requirements-dev.txt')
if ($LASTEXITCODE -ne 0) { Write-Fail 'pip install failed'; exit 1 }
Write-Ok 'Backend dependencies installed'

Write-Step 'Database migrations'
Push-Location $BackendDir
try {
    & $VenvPython -m app.cli migrate
    if ($LASTEXITCODE -ne 0) { Write-Fail 'Migration failed'; exit 1 }
    Write-Step 'Admin API key'
    & $VenvPython -m app.cli create-key --name admin --scopes admin --if-none
} finally {
    Pop-Location
}

Write-Step 'Frontend: dependencies and production build'
Push-Location $FrontendDir
try {
    if (Test-Path 'package-lock.json') { npm ci --no-fund --no-audit } else { npm install --no-fund --no-audit }
    if ($LASTEXITCODE -ne 0) { Write-Fail 'npm install failed'; exit 1 }
    npm run build
    if ($LASTEXITCODE -ne 0) { Write-Fail 'Frontend build failed'; exit 1 }
    Write-Ok 'Frontend built into frontend/dist'
} finally {
    Pop-Location
}

Write-Step 'Default model (qwen2.5:1.5b)'
if ($ollama -and (Test-Http "$OllamaUrl/api/version")) {
    $installed = (& ollama list 2>$null) -join "`n"
    if ($installed -match 'qwen2\.5:1\.5b') {
        Write-Ok 'qwen2.5:1.5b is installed'
    } elseif ($PullDefaultModel) {
        & ollama pull qwen2.5:1.5b
    } else {
        Write-Warn 'qwen2.5:1.5b is not installed. Run: ollama pull qwen2.5:1.5b  (about 1 GB), or use Model Manager in the UI, or re-run setup with -PullDefaultModel.'
    }
} else {
    Write-Warn 'Skipped model check (Ollama not available).'
}

Write-Host ''
Write-Host 'Setup complete. Start the platform with: .\scripts\start.ps1' -ForegroundColor Green
Write-Host 'If an admin API key was printed above, store it now; it cannot be shown again.' -ForegroundColor Yellow
