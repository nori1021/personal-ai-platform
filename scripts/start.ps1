<#
.SYNOPSIS
  Starts the Personal AI Platform in the background (localhost only).
.PARAMETER Dev
  Also start the Vite dev server on http://127.0.0.1:5173 (hot reload).
.PARAMETER Rebuild
  Rebuild the frontend before starting.
#>
param(
    [switch]$Dev,
    [switch]$Rebuild
)

. (Join-Path $PSScriptRoot '_common.ps1')

if (-not (Test-Path $VenvPython)) {
    Write-Fail 'Backend virtual environment not found. Run .\scripts\setup.ps1 first.'
    exit 1
}
New-Item -ItemType Directory -Force -Path $RunDir, $LogDir | Out-Null

if (Test-Http "$OllamaUrl/api/version") {
    Write-Ok "Ollama is running at $OllamaUrl"
} else {
    Write-Warn "Ollama is not reachable at $OllamaUrl. The UI will start, but chat returns LLM_UNAVAILABLE until Ollama runs."
}

$backendUrl = "http://127.0.0.1:$BackendPort"
if (Test-Http "$backendUrl/api/v1/health") {
    Write-Warn "Backend already running at $backendUrl"
} else {
    $dist = Join-Path $FrontendDir 'dist\index.html'
    if ($Rebuild -or -not (Test-Path $dist)) {
        Write-Step 'Building frontend'
        Push-Location $FrontendDir
        try { npm run build | Out-Host } finally { Pop-Location }
    }

    Write-Step 'Starting backend'
    $out = Join-Path $LogDir 'backend.out.log'
    $err = Join-Path $LogDir 'backend.err.log'
    $command = "cmd.exe /c `"`"$VenvPython`" -m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort 1>`"$out`" 2>`"$err`"`""
    $backendPid = Start-Detached $command $BackendDir
    Set-Content -Path (Join-Path $RunDir 'backend.pid') -Value $backendPid

    $deadline = (Get-Date).AddSeconds(40)
    while ((Get-Date) -lt $deadline -and -not (Test-Http "$backendUrl/api/v1/health")) {
        if (-not (Get-Process -Id $backendPid -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 500
    }
    if (Test-Http "$backendUrl/api/v1/health") {
        Write-Ok "Backend running at $backendUrl (PID $backendPid)"
    } else {
        Write-Fail "Backend did not start. See $(Join-Path $LogDir 'backend.err.log')"
        exit 1
    }
}

if ($Dev) {
    Write-Step 'Starting Vite dev server'
    $out = Join-Path $LogDir 'frontend.out.log'
    $err = Join-Path $LogDir 'frontend.err.log'
    $vitePid = Start-Detached "cmd.exe /c `"npm run dev 1>`"$out`" 2>`"$err`"`"" $FrontendDir
    Set-Content -Path (Join-Path $RunDir 'frontend.pid') -Value $vitePid
    Write-Ok "Dev UI: http://127.0.0.1:$FrontendDevPort"
}

Write-Host ''
Write-Host "Open http://127.0.0.1:$BackendPort in your browser. API docs: http://127.0.0.1:$BackendPort/docs" -ForegroundColor Green
Write-Host 'Stop with: .\scripts\stop.ps1'
