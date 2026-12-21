#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Smoke','Check','Test','Dev','VerifyDev','Inspect','Measure','Package','Heldout','Draft','Compile','Assess','Compare')]
    [string]$Mode='Smoke',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,8)][int]$Workers=4,
    [string]$LockSha256,
    [switch]$ConfirmHeldout,
    [string]$Rule, [string]$InputFile, [string]$Output, [string]$Reviews, [string]$Proposal
)
$ErrorActionPreference='Stop'
if (($Mode -eq 'Heldout') -ne [bool]$ConfirmHeldout) { throw 'Only Heldout requires -ConfirmHeldout.' }
if ($ConfirmHeldout -and !$LockSha256) { throw 'Supply the independently saved v8.2 pin.' }
$action=$Mode.ToLowerInvariant() -replace '^verifydev$','verify-dev'
$arguments=@('-B','-X','utf8','-m','v82',$action,'--workers',"$Workers")
if ($ConfirmHeldout) { $arguments+='--confirm-heldout' }
if ($LockSha256) { $arguments+=@('--lock-sha256',$LockSha256) }
if ($InputFile) { $arguments+=@('--input',$InputFile) }
foreach ($field in @('Rule','Output','Reviews','Proposal')) {
    if ($PSBoundParameters.ContainsKey($field)) {
        $arguments+=@(('--'+$field.ToLowerInvariant()),$PSBoundParameters[$field])
    }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw "v8.2 failed ($LASTEXITCODE)." }
} finally { Pop-Location }
