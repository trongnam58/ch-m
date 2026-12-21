#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Smoke','Check','Test','Dev','VerifyDev','Inspect','Package','Ready','Heldout','Assess','Compare','Suggest')]
    [string]$Mode='Smoke',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,8)][int]$Workers=4,
    [string]$LockSha256, [string]$DevSha256,
    [switch]$ConfirmHeldout,
    [string]$InputFile, [string]$Output, [string]$EventId
)
$ErrorActionPreference='Stop'
if (($Mode -eq 'Heldout') -ne [bool]$ConfirmHeldout) { throw 'ConfirmHeldout is required only for Heldout.' }
if ($Mode -in 'Heldout','Ready' -and (!$LockSha256 -or !$DevSha256)) { throw 'Supply the saved source and dev manifest SHA-256 values.' }
$action=$Mode.ToLowerInvariant() -replace '^verifydev$','verify-dev'
$arguments=@('-B','-X','utf8','-u','-m','v83',$action,'--workers',"$Workers")
if ($ConfirmHeldout) { $arguments+='--confirm-heldout' }
if ($LockSha256) { $arguments+=@('--lock-sha256',$LockSha256) }
if ($DevSha256) { $arguments+=@('--dev-sha256',$DevSha256) }
if ($InputFile) { $arguments+=@('--input',$InputFile) }
if ($Output) { $arguments+=@('--output',$Output) }
if ($EventId) { $arguments+=@('--event-id',$EventId) }
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw "v8.3 failed ($LASTEXITCODE)." }
} finally { Pop-Location }
