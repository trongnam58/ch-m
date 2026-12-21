#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Ready','Dev','Heldout','Report')]
    [string]$Mode = 'Ready',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidatePattern('^[0-9a-f]{64}$')]
    [string]$LockSha256,
    [switch]$ConfirmHeldout
)
$ErrorActionPreference = 'Stop'
if (($Mode -eq 'Heldout') -ne $ConfirmHeldout.IsPresent) {
    throw 'ConfirmHeldout is required exclusively for an owner Heldout run.'
}
if ($Mode -eq 'Heldout' -and -not $LockSha256) {
    throw 'The independent study lock is required.'
}
$parameters841 = @('-B','-X','utf8','-u','-m','research.bpic841',$Mode.ToLowerInvariant())
if ($LockSha256) { $parameters841 += @('--lock-sha256',$LockSha256) }
if ($ConfirmHeldout) { $parameters841 += '--confirm-heldout' }
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @parameters841
    if ($LASTEXITCODE -ne 0) {
        throw 'BPIC 8.4.1 stopped. Keep all receipts and do not retry a reserved run.'
    }
} finally { Pop-Location }
