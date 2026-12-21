#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Test','Demo','Ask','Audit','Draft','Review')]
    [string]$Mode='Check',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$InferencePython,
    [string]$ModelPath,
    [string]$LockSha256,
    [string]$Question,
    [string]$Grant,
    [string]$Clause,
    [int]$Part,
    [string]$Digest,
    [string]$Reviewer,
    [ValidateSet('accept','reject','revise')][string]$Decision,
    [switch]$SymbolicOnly
)
$ErrorActionPreference='Stop'
$arguments=@('-B','-X','utf8','-m','v81',$Mode.ToLowerInvariant())
if ($SymbolicOnly) { $arguments += '--symbolic-only' }
$options=@{InferencePython='python'; ModelPath='model-path'; LockSha256='pin'; Question='question'; Grant='grant'; Clause='clause'; Part='part'; Digest='digest'; Reviewer='reviewer'; Decision='decision'}
foreach ($parameter in $options.Keys) {
    if ($PSBoundParameters.ContainsKey($parameter)) {
        $arguments += ('--'+$options[$parameter])
        $arguments += [string]$PSBoundParameters[$parameter]
    }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw "BPIC v8.1 failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
}
