#requires -Version 7.0
<#
BPIC2017 v9.0. Every mode except Live is offline. No mode reads D4.

  Test      run every test
  Dev       evaluate on the 125 dev cases and write the release model (about 9 minutes)
  External  owner run on other real cases with the frozen dev model
  Live      owner run of the language model; sends requests with your key
  Report    re-render the report of -Result
  Verify    check the files of -Result against the manifest and the code
#>
[CmdletBinding()]
param(
    [ValidateSet('Test','Dev','External','Live','Report','Verify')]
    [string]$Mode = 'Verify',
    [ValidateSet('dev','external')]
    [string]$Result = 'dev',
    [string]$Python = "$env:USERPROFILE/.venvs/nsai-compliance/Scripts/python.exe",
    [string]$Events = "$env:USERPROFILE/nsai_archive_bpic2017/data/interim/bpic2017_events.parquet",
    [ValidateRange(1,64)]
    [int]$Workers = 3,
    [switch]$ConfirmExternal,
    [ValidateRange(0,400)]
    [int]$Limit = 140
)
$ErrorActionPreference = 'Stop'
if ($ConfirmExternal.IsPresent -ne ($Mode -eq 'Live')) {
    throw 'Only -Mode Live sends requests. It requires -ConfirmExternal, and no other mode takes it.'
}
$out = Join-Path $PSScriptRoot "results/loan/workflow_v90/$Result"
$base = @('-B','-X','utf8','-u','-m')
switch ($Mode) {
    'Test' { $arguments = $base + @('pytest','-q','--tb=short','-p','no:cacheprovider','v90','lawkg','openlaw','research') }
    'Dev' { $arguments = $base + @('v90','dev','--workers',"$Workers") }
    'External' { $arguments = $base + @('v90','external','--events',$Events,'--workers',"$Workers") }
    'Live' { $arguments = $base + @('v90','live','--confirm-external','--limit',"$Limit") }
    'Report' { $arguments = $base + @('v90','report','--out',$out) }
    'Verify' { $arguments = $base + @('v90','verify','--out',$out) }
}
$saved = $env:OPENBLAS_NUM_THREADS
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:OPENBLAS_NUM_THREADS = '1'
    & $Python @arguments
    if ($LASTEXITCODE -ne 0) { throw 'BPIC 9.0 stopped.' }
} finally {
    $env:OPENBLAS_NUM_THREADS = $saved
    Pop-Location
}
