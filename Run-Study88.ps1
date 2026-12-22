#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Test','Dev','Rehearse','Heldout','Report','Verify')]
    [string]$Mode = 'Verify',
    [ValidateSet('dev','rehearsal','heldout')]
    [string]$Result = 'dev',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,64)]
    [int]$Workers = 8,
    [switch]$ConfirmHeldout,
    [string]$LockSha256,
    [string]$CodeSha256
)
$ErrorActionPreference = 'Stop'
if ($ConfirmHeldout.IsPresent -ne ($Mode -eq 'Heldout')) {
    throw 'Only -Mode Heldout takes -ConfirmHeldout, and it requires it.'
}
if ($Mode -ne 'Heldout' -and ($LockSha256 -or $CodeSha256)) {
    throw 'Only -Mode Heldout takes -LockSha256 and -CodeSha256.'
}
$out = Join-Path $PSScriptRoot "results/loan/workflow_v88/$Result"
switch ($Mode) {
    'Test' {
        $arguments = @('-B','-X','utf8','-m','pytest','-q','--tb=short','-p','no:cacheprovider','v88/tests')
    }
    'Dev' { $arguments = @('-B','-X','utf8','-u','-m','v88','dev','--workers',"$Workers") }
    'Rehearse' { $arguments = @('-B','-X','utf8','-u','-m','v88','rehearse','--workers',"$Workers") }
    'Heldout' {
        if (-not $LockSha256 -or -not $CodeSha256) {
            throw 'Heldout needs -LockSha256 and -CodeSha256 saved before the run.'
        }
        $arguments = @('-B','-X','utf8','-u','-m','v88','heldout','--confirm-heldout',
            '--lock-sha256',$LockSha256,'--code-sha256',$CodeSha256,'--workers',"$Workers")
    }
    'Report' { $arguments = @('-B','-X','utf8','-m','v88','report','--out',$out) }
    'Verify' { $arguments = @('-B','-X','utf8','-m','v88','verify','--out',$out) }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw 'BPIC 8.8 stopped.' }
} finally { Pop-Location }
