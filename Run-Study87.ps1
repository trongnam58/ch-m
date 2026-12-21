#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Dev','Verify','Review','Synthetic','Test')]
    [string]$Mode = 'Check',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$Grant,
    [ValidateRange(0,2147483647)]
    [int]$Budget,
    [ValidateSet('flags','cases')]
    [string]$Goal = 'cases'
)
$ErrorActionPreference = 'Stop'
$parameters87 = @('-B','-X','utf8','-u','-m','v87',$Mode.ToLowerInvariant())
if ($Mode -eq 'Review') {
    if (-not $Grant -or -not $PSBoundParameters.ContainsKey('Budget')) {
        throw 'Review requires a trusted grant and a budget.'
    }
    $parameters87 += @('--grant',(Resolve-Path -LiteralPath $Grant).Path,'--budget',"$Budget",'--goal',$Goal)
} elseif ($Grant -or $PSBoundParameters.ContainsKey('Budget') -or $PSBoundParameters.ContainsKey('Goal')) {
    throw 'Only Review accepts a grant, goal or budget.'
}
if ($Mode -eq 'Test') {
    $parameters87 = @('-B','-X','utf8','-m','pytest','-q','--tb=short','v87','v86','v85','research/bpic86_limits','research/bpic85_review')
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @parameters87
    if ($LASTEXITCODE -ne 0) { throw 'BPIC 8.7 stopped.' }
} finally { Pop-Location }
