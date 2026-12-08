<#
.SYNOPSIS
  Checks backend, Ollama, GPU and network exposure. Exit code 0 when all critical checks pass.
.PARAMETER ApiKey
  Optional API key (or set $env:PAP_API_KEY) to also query the authenticated system status.
#>
param(
    [string]$ApiKey = $env:PAP_API_KEY
)

. (Join-Path $PSScriptRoot '_common.ps1')
$failed = 0

Write-Step 'Backend'
$backendUrl = "http://127.0.0.1:$BackendPort"
try {
    $health = Invoke-RestMethod "$backendUrl/api/v1/health" -TimeoutSec 5
    Write-Ok "Backend $($health.version) is up (mock_mode=$($health.mock_mode), llm_connected=$($health.llm_connected))"
} catch {
    Write-Fail "Backend not reachable at $backendUrl"
    $failed++
}

Write-Step 'Ollama'
try {
    $version = Invoke-RestMethod "$OllamaUrl/api/version" -TimeoutSec 5
    Write-Ok "Ollama $($version.version) at $OllamaUrl"
    $tags = Invoke-RestMethod "$OllamaUrl/api/tags" -TimeoutSec 5
    $names = @($tags.models | ForEach-Object { $_.name })
    if ($names -contains 'qwen2.5:1.5b') { Write-Ok 'Default model qwen2.5:1.5b installed' }
    else { Write-Warn "Default model qwen2.5:1.5b not installed (installed: $($names -join ', '))" }
} catch {
    Write-Fail "Ollama not reachable at $OllamaUrl"
    $failed++
}

Write-Step 'Network exposure'
foreach ($port in @($BackendPort, 11434)) {
    $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($listener in $listeners) {
        if ($listener.LocalAddress -in @('127.0.0.1', '::1')) {
            Write-Ok "Port $port listens on $($listener.LocalAddress) (localhost only)"
        } else {
            Write-Warn "Port $port listens on $($listener.LocalAddress): reachable from other machines. Use localhost or a private network (Tailscale)."
        }
    }
}

Write-Step 'GPU'
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    $gpu = & nvidia-smi --query-gpu=name,driver_version,memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Ok "GPU: $gpu" } else { Write-Warn 'nvidia-smi failed' }
} else {
    Write-Warn 'nvidia-smi not found (GPU metrics unavailable)'
}

if ($ApiKey) {
    Write-Step 'Authenticated status'
    try {
        $status = Invoke-RestMethod "$backendUrl/api/v1/system/status" -Headers @{ Authorization = "Bearer $ApiKey" } -TimeoutSec 10
        Write-Ok "Active model: $($status.active_model) (loaded: $($status.active_model_loaded))"
        foreach ($model in $status.running_models) { Write-Ok "In memory: $($model.name) on $($model.processor)" }
        Write-Ok "RAM: $($status.system.ram_used_mb) / $($status.system.ram_total_mb) MB"
    } catch {
        Write-Fail "Status request failed: $($_.Exception.Message)"
        $failed++
    }
}

Write-Host ''
if ($failed -eq 0) { Write-Host 'Health check passed.' -ForegroundColor Green } else { Write-Host "$failed critical check(s) failed." -ForegroundColor Red }
exit $failed
