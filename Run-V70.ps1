# Verification is offline by default. The live switch can use network only for missing groups.
[CmdletBinding(DefaultParameterSetName='Verify')]
param(
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [Parameter(ParameterSetName='Live',Mandatory=$true)] [switch]$Live,
    [Parameter(ParameterSetName='Live')] [ValidateRange(1,5)] [int]$Slot=1,
    [Parameter(ParameterSetName='Audit',Mandatory=$true)] [switch]$AuditOnly
)
$ErrorActionPreference = 'Stop'
$oldPath = $env:PYTHONPATH
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf) -and -not $PSBoundParameters.ContainsKey('Python')) {
        $Python = 'python'
    }
    $deps = Join-Path $PSScriptRoot 'results/loan/workflow_v62/deps'
    if (Test-Path -LiteralPath $deps -PathType Container) { $env:PYTHONPATH = $deps }
    if ($Live) {
        & $Python -B -X utf8 -m v70.run
        if ($LASTEXITCODE -ne 0) { throw 'Input freeze failed' }
        & $Python -B -X utf8 -m v70.run --live --slot $Slot
        if ($LASTEXITCODE -ne 0) { throw 'Live run paused. Inspect the journal before resuming.' }
        & $Python -B -X utf8 -m v70.score
        if ($LASTEXITCODE -ne 0) { throw 'Initial scoring failed' }
    }
    if (-not $AuditOnly) {
        & $Python -B -X utf8 -m unittest v70.test_v70
        if ($LASTEXITCODE -ne 0) { throw 'Constraint tests failed' }
        & $Python -B -X utf8 -m v70.score --verify
        if ($LASTEXITCODE -ne 0) { throw 'Offline verification failed' }
    }
    & $Python -B -X utf8 -m v70.audit
    if ($LASTEXITCODE -ne 0) { throw 'Independent audit failed' }
}
finally {
    $env:PYTHONPATH = $oldPath
    Pop-Location
}
