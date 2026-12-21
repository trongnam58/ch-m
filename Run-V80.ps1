#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Test','Smoke','Dev','External','Heldout','VerifySmoke','VerifyDev','VerifyExternal','VerifyHeldout',
                 'Study','Adjudicate','Seal','Score','Feedback','Ask')]
    [string]$Mode='Check',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,8)][int]$Workers=4,
    [string]$LockSha256,
    [switch]$ConfirmHeldout,
    [switch]$ConfirmExternal,
    [string]$Register,[string]$RegisterSha256,[string]$Reply,[string]$Output,
    [string]$GoldSha256,[string]$Grant,[string]$Proposal,[string]$Question
)
$ErrorActionPreference = 'Stop'
if (($Mode -in @('Heldout','VerifyHeldout')) -ne [bool]$ConfirmHeldout) { throw 'Only Heldout and VerifyHeldout require -ConfirmHeldout.' }
if (($Mode -in @('External','VerifyExternal')) -ne [bool]$ConfirmExternal) { throw 'Only External and VerifyExternal require -ConfirmExternal.' }
if (!$PSBoundParameters.ContainsKey('LockSha256')) {
    $LockSha256 = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'V8.0.sha256') -Raw).Trim()
}
if ($LockSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Invalid release pin.' }
$action = $Mode.ToLowerInvariant() -replace '^verify','verify-'
$arguments = @('-B','-X','utf8','-m','v80',$action,'--lock-sha256',$LockSha256,'--workers',"$Workers")
if ($ConfirmHeldout) { $arguments+='--confirm-heldout' }
if ($ConfirmExternal) { $arguments+='--confirm-external' }
foreach ($field in @('Register','RegisterSha256','Reply','Output','GoldSha256','Grant','Proposal','Question')) {
    if ($PSBoundParameters.ContainsKey($field)) {
        $arguments += ('--'+($field.ToLowerInvariant() -replace 'sha256','-sha256'))
        $arguments += $PSBoundParameters[$field]
    }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw "v8.0 failed ($LASTEXITCODE)." }
} finally {
    Pop-Location
}
