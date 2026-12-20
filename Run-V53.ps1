#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Test','Dev','VerifyDev','Smoke','VerifySmoke','Heldout','VerifyHeldout')]
    [string]$Mode='Check',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,8)][int]$Workers=4,
    [string]$LockSha256,
    [switch]$FreshControls,
    [switch]$ConfirmHeldout
)
$ErrorActionPreference = 'Stop'
$official = $Mode -in @('Heldout','VerifyHeldout')
if ($official -ne [bool]$ConfirmHeldout) { throw 'Only Heldout and VerifyHeldout require and accept -ConfirmHeldout.' }
if ($FreshControls -and $Mode -notin @('Dev','VerifyDev')) { throw 'Only Dev and VerifyDev accept -FreshControls.' }
if (!$PSBoundParameters.ContainsKey('LockSha256')) {
    $LockSha256 = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'V5.3.sha256') -Raw).Trim()
}
if ($LockSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Invalid pin.' }
function Invoke-Bpic53Python([string[]]$Arguments) {
    & $Python -X utf8 -B @Arguments
    if ($LASTEXITCODE -ne 0) { throw "BPIC v5.3 failed with exit code $LASTEXITCODE" }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $action = ($Mode -replace '^Verify','').ToLowerInvariant()
    if ($Mode -eq 'Test') { $action = 'check' }
    $options = @('-m','v53',$action,'--lock-sha256',$LockSha256,'--workers',"$Workers")
    if ($official) { $options += '--confirm-heldout' }
    if ($FreshControls) { $options += '--fresh-controls' }
    if ($Mode -like 'Verify*') { $options += '--verify' }
    Invoke-Bpic53Python $options
    if ($Mode -eq 'Heldout') {
        Invoke-Bpic53Python ($options+@('--verify'))
    }
    if ($Mode -eq 'Test') {
        Invoke-Bpic53Python @('-m','pytest','-q','-p','no:cacheprovider','v53/tests','v52/tests','v5/tests','v401/tests','pilot401/tests')
    }
} finally {
    Pop-Location
}
