#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Test','Dev','VerifyDev','Smoke','VerifySmoke','Heldout','VerifyHeldout',
                 'Study','Adjudicate','Seal','Score','Feedback')]
    [string]$Mode='Check',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,8)][int]$Workers=4,
    [string]$LockSha256,
    [switch]$ConfirmHeldout,
    [string]$Register,
    [string]$RegisterSha256,
    [string]$Reply,
    [string]$Output,
    [string]$GoldSha256
)
$ErrorActionPreference = 'Stop'
$official = $Mode -in @('Heldout','VerifyHeldout')
if ($official -ne [bool]$ConfirmHeldout) { throw 'Only Heldout and VerifyHeldout require and accept -ConfirmHeldout.' }
if (!$PSBoundParameters.ContainsKey('LockSha256')) {
    $LockSha256 = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'V5.5.sha256') -Raw).Trim()
}
if ($LockSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Invalid pin.' }
foreach ($paramName in @('Register','RegisterSha256','Reply','Output')) {
    if (($Mode -eq 'Feedback') -ne $PSBoundParameters.ContainsKey($paramName)) {
        throw 'Only Feedback requires and accepts Register, RegisterSha256, Reply and Output together.'
    }
}
if (($Mode -eq 'Score') -ne $PSBoundParameters.ContainsKey('GoldSha256')) { throw 'Only Score requires and accepts GoldSha256.' }
function Invoke-Bpic55Python([string[]]$Arguments) {
    & $Python -X utf8 -B @Arguments
    if ($LASTEXITCODE -ne 0) { throw "BPIC v5.5 failed with exit code $LASTEXITCODE" }
}
$oldBlas = $env:OPENBLAS_NUM_THREADS
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:OPENBLAS_NUM_THREADS = '1'
    $action = ($Mode -replace '^Verify','').ToLowerInvariant()
    if ($Mode -eq 'Test') { $action = 'check' }
    $options = @('-m','v55',$action,'--lock-sha256',$LockSha256,'--workers',"$Workers")
    if ($official) { $options += '--confirm-heldout' }
    if ($Mode -like 'Verify*') { $options += '--verify' }
    if ($Mode -eq 'Score') { $options += @('--gold-sha256',$GoldSha256) }
    if ($Mode -eq 'Feedback') {
        $options += @('--register',$Register,'--register-sha256',$RegisterSha256,'--reply',$Reply,'--output',$Output)
    }
    Invoke-Bpic55Python $options
    if ($Mode -eq 'Heldout') { Invoke-Bpic55Python ($options+@('--verify')) }
    if ($Mode -eq 'Test') {
        Invoke-Bpic55Python @('-m','pytest','-q','-p','no:cacheprovider','v55/tests','v54/tests','v53/tests','v52/tests','v5/tests','v401/tests','pilot401/tests')
    }
} finally {
    $env:OPENBLAS_NUM_THREADS = $oldBlas
    Pop-Location
}
