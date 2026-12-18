#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Check','Test','Dev','VerifyDev','Smoke','VerifySmoke','Heldout','VerifyHeldout','Study','Adjudicate','Seal','Score')]
    [string]$Mode='Check',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [ValidateRange(1,8)][int]$Workers=4,
    [string]$LockSha256,
    [string]$GoldSha256,
    [switch]$ConfirmHeldout
)
$ErrorActionPreference='Stop'
$official=$Mode -in @('Heldout','VerifyHeldout')
if ($official -ne [bool]$ConfirmHeldout) { throw 'Only Heldout and VerifyHeldout require and accept -ConfirmHeldout.' }
if (($Mode -eq 'Score') -ne $PSBoundParameters.ContainsKey('GoldSha256')) { throw 'Only Score takes the independently recorded -GoldSha256 from Seal.' }
if (!$PSBoundParameters.ContainsKey('LockSha256')) {
    $LockSha256=(Get-Content -LiteralPath (Join-Path $PSScriptRoot 'V5.2.sha256') -Raw).Trim()
}
if ($LockSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Invalid release pin.' }
function Invoke-Bpic52Python([string[]] $Arguments) {
    & $Python -X utf8 -B @Arguments
    if ($LASTEXITCODE -ne 0) { throw "BPIC v5.2 failed with exit code $LASTEXITCODE" }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $common=@('--lock-sha256',$LockSha256,'--workers',"$Workers")
    if ($Mode -eq 'Test') {
        Invoke-Bpic52Python (@('-m','v52','check')+$common)
        Invoke-Bpic52Python @('-m','pytest','-q','-p','no:cacheprovider','v52/tests','v5/tests','v401/tests','pilot401/tests')
    } else {
        $action=($Mode -replace '^Verify','').ToLowerInvariant()
        $options=@('-m','v52',$action)+$common
        if ($official) { $options+='--confirm-heldout' }
        if ($Mode -like 'Verify*') { $options+='--verify' }
        if ($Mode -eq 'Score') {
            if ($GoldSha256 -notmatch '^[0-9a-f]{64}$') { throw 'Invalid gold receipt.' }
            $options+=@('--gold-sha256',$GoldSha256.ToLowerInvariant())
        }
        Invoke-Bpic52Python $options
        if ($Mode -eq 'Heldout') {
            Invoke-Bpic52Python ($options+@('--verify'))
        }
    }
} finally {
    Pop-Location
}
