#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Controls','Offline','Dev','Verify','Prepare','Review','Test')]
    [string]$Mode = 'Check',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [switch]$ConfirmApi,
    [ValidateRange(0,30)]
    [int]$MaxCalls = 0,
    [string]$Grant
)
$ErrorActionPreference = 'Stop'
if ($Mode -eq 'Prepare') {
    if (-not $ConfirmApi -or $MaxCalls -lt 1) { throw 'Prepare requires ConfirmApi and MaxCalls.' }
} elseif ($ConfirmApi -or $MaxCalls) { throw 'Only Prepare permits API calls.' }
if (($Mode -eq 'Review') -ne [bool]$Grant) { throw 'Only Review accepts a trusted grant.' }
$parameters85 = @('-B','-X','utf8','-u','-m','v85',$Mode.ToLowerInvariant())
if ($ConfirmApi) { $parameters85 += @('--confirm-api','--max-calls',"$MaxCalls") }
if ($Grant) { $parameters85 += @('--grant',(Resolve-Path -LiteralPath $Grant).Path) }
if ($Mode -eq 'Test') { $parameters85 = @('-B','-X','utf8','-m','pytest','-q','--tb=short','v85') }
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @parameters85
    if ($LASTEXITCODE -ne 0) { throw 'BPIC 8.5 stopped. No implicit retry.' }
} finally { Pop-Location }
