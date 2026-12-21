#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Demo','Check','Test','Ready','Robustness','Preflight','Dev','Benchmark','Prepare','Reconcile','Score','Example','Template','Request','Evaluate')]
    [string]$Mode = 'Demo',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$InputFile,
    [string]$LockSha256,
    [string]$Folder = 'results/loan/workflow_v84/BPIC84',
    [string]$Ledger = 'results/loan/workflow_v84/recipient.sqlite'
)
$ErrorActionPreference = 'Stop'
if (($Mode -in 'Request','Evaluate') -ne [bool]$InputFile) {
    throw 'Only Request and Evaluate require -InputFile.'
}
if ($LockSha256 -and ($Mode -notin 'Ready','Preflight' -or $LockSha256 -cnotmatch '^[0-9a-f]{64}$')) {
    throw 'Use the saved SHA-256 with Ready or Preflight.'
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $steps = if ($Mode -eq 'Preflight') { 'Ready','Check','Test','Benchmark','Dev','Robustness','Ready' } else { $Mode }
    foreach ($step in $steps) {
        $arguments = @('-B','-X','utf8','-m')
        if ($step -eq 'Test') {
            $arguments += @('pytest','-q','--tb=short','v84/tests','research/bpic84_forms','research/bpic83','v83/tests','v82/tests','v81','v80')
        } else {
            $arguments += @('v84',$step.ToLowerInvariant())
            if ($step -eq 'Ready' -and $LockSha256) { $arguments += @('--lock-sha256',$LockSha256) }
            if ($step -in 'Prepare','Reconcile','Score') { $arguments += @('--folder',$Folder) }
            if ($InputFile) { $arguments += @('--input',$InputFile) }
            if ($step -eq 'Request') {
                $parent = Split-Path -Parent $Ledger
                if ($parent) { [void][System.IO.Directory]::CreateDirectory($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($parent)) }
                $arguments += @('--ledger',$Ledger)
            }
        }
        & $Python @arguments
        if ($LASTEXITCODE -ne 0) { throw "BPIC84 $step failed." }
    }
} finally {
    Pop-Location
}
