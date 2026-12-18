#requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Dev','Screen','Demo','Compare','Stress','Test','Check')]
    [string]$Mode = 'Test',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$Log,
    [string]$Sha256,
    [string]$LockSha256,
    [switch]$References,
    [string]$Output,
    [string]$Register,
    [string]$RegisterSha256,
    [string[]]$Feedback,
    [ValidateSet('mail_and_online','either')]
    [string]$Channel = 'mail_and_online',
    [switch]$NoNeural,
    [switch]$Lookup,
    [switch]$Verify
)
$ErrorActionPreference = 'Stop'
if (!$PSBoundParameters.ContainsKey('LockSha256')) {
    $LockSha256 = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'V5.1.sha256') -Raw).Trim()
}
if ($LockSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Provide the trusted v5.1 lock SHA-256.' }
$command = @('-X','utf8','-B','-m','v5',$Mode.ToLowerInvariant(),'--lock-sha256',$LockSha256)
if ($References) {
    if ($Mode -ne 'Check') { throw 'Use Check to verify historical references.' }
    $command += '--references'
}
if ($Mode -eq 'Test') {
    $command = @('-X','utf8','-B','-m','pytest','-q','-p','no:cacheprovider','v5/tests')
}
if ($Mode -eq 'Screen') {
    if (!$Log -or !$Sha256) { throw 'Screen requires -Log and -Sha256.' }
    $command += @('--log',$Log,'--sha256',$Sha256)
} elseif ($Log -or $Sha256) { throw 'Use Screen to specify a log.' }
if ($Mode -in @('Screen','Dev')) {
    $command += @('--channel',$Channel)
    if ($NoNeural) { $command += '--no-neural' }
    if ($Lookup) { $command += '--lookup' }
    if ($Register) { $command += @('--register',$Register) }
    if ($RegisterSha256) { $command += @('--register-sha256',$RegisterSha256) }
    foreach ($item in $Feedback) { $command += @('--feedback',$item) }
} elseif ($Register -or $RegisterSha256 -or $Feedback -or $NoNeural -or $Lookup -or $PSBoundParameters.ContainsKey('Channel')) {
    throw 'Use Screen or Dev for evidence and ranking options.'
}
if ($Mode -in @('Test','Check') -and ($Verify -or $Output)) { throw 'Test and Check do not replay reports.' }
if ($Verify) { $command += '--verify' }
if ($Output) { $command += @('--output',$Output) }
Push-Location -LiteralPath $PSScriptRoot
try {
    if ($Mode -eq 'Test') {
        & $Python -X utf8 -B -m v5 check --lock-sha256 $LockSha256
        if ($LASTEXITCODE -ne 0) { throw 'Source integrity check failed.' }
    }
    & $Python @command
    if ($LASTEXITCODE -ne 0) { throw "v5 failed with exit code $LASTEXITCODE" }
} finally {
    Pop-Location
}
