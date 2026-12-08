<#
.SYNOPSIS
  Stops the backend (and dev server) started by start.ps1. Ollama is left running.
#>
. (Join-Path $PSScriptRoot '_common.ps1')

$stopped = 0
foreach ($name in 'backend', 'frontend') {
    $pidFile = Join-Path $RunDir "$name.pid"
    if (Test-Path $pidFile) {
        $processId = [int](Get-Content $pidFile)
        if (Get-Process -Id $processId -ErrorAction SilentlyContinue) {
            Stop-ProcessTree $processId
            $stopped++
        }
        Remove-Item $pidFile -Force
    }
}

# Also catch processes left over from a previous session (matched by command line, not by port).
foreach ($process in Get-ProjectProcesses) {
    Stop-ProcessTree $process.ProcessId
    $stopped++
}

if ($stopped -gt 0) { Write-Ok 'Personal AI Platform stopped.' } else { Write-Ok 'Nothing was running.' }
