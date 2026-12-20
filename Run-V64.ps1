[CmdletBinding()]
param(
    [ValidateSet('Live','Compare','Report','Demo','Test','Verify')][string]$Mode='Demo',
    [ValidateSet('dev','external')][string]$Split='dev',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [string]$HomeDir='results/loan/workflow_v64',
    [string]$Inputs='results/loan/workflow_v60/inputs',
    [string]$ReportDir='research/iciit2027/v64',
    [ValidateRange(1,8)][int]$Workers=7,
    [ValidatePattern('^Q[0-9]{2}[ab]$')][string]$Question='Q09b',
    [string]$Text,
    [switch]$Interactive,
    [switch]$Offline
)
$ErrorActionPreference='Stop'
$previous=$env:PYTHONPATH
Push-Location $PSScriptRoot
try {
    $deps='results/loan/workflow_v62/deps'
    if (Test-Path -LiteralPath $deps) {
        $env:PYTHONPATH=((Resolve-Path -LiteralPath $deps).Path + [IO.Path]::PathSeparator + $previous)
    }
    $options=@('-B','-X','utf8','-m')
    switch ($Mode) {
        'Compare' { $options+=@('v64.bpic','--inputs',$Inputs,'--split',$Split,'--workers',$Workers,'--out',$HomeDir) }
        'Live' {
            $options+=@('v64.live','--out',$HomeDir)
            if ($Offline) { $options+='--offline' }
            elseif ($Interactive) { $options+='--interactive' }
        }
        'Report' { $options+=@('v64.report','--out',$HomeDir,'--dest',$ReportDir) }
        'Verify' { $options+=@('v64.report','--dest',$ReportDir,'--verify') }
        'Demo' {
            $options+=@('v64','--dest',$ReportDir)
            if ($Text) { $options+=@('--text',$Text) }
            else { $options+=@('--question',$Question) }
        }
        'Test' {
            $tmp=Join-Path $env:TEMP ('iciit27-v64-'+[guid]::NewGuid().ToString('N'))
            $options+=@('pytest','-q','v64/test_v64.py','v63/test_v63.py','v62/test_v62.py','v61/test_v61.py','v60/test_v60.py','v55/tests','-p','no:cacheprovider','--basetemp',$tmp,'--tb=short')
        }
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.4 exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH=$previous
    Pop-Location
}
