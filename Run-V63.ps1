[CmdletBinding()]
param(
    [ValidateSet('Replay','Live','Confirm','Compare','Report','Demo','Test','Verify')][string]$Mode='Demo',
    [ValidateSet('dev','external')][string]$Split='dev',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe",
    [string]$HomeDir='results/loan/workflow_v63',
    [string]$Inputs='results/loan/workflow_v60/inputs',
    [string]$ReportDir='research/iciit2027/v63',
    [ValidateRange(1,8)][int]$Workers=7,
    [ValidatePattern('^(N|T)[0-9]{2}$')][string]$Question='T13',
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
        'Replay' { $options+=@('v62.run','--inputs',$Inputs,'--split',$Split,'--workers',$Workers,'--out',(Join-Path $HomeDir 'replay')) }
        'Compare' { $options+=@('v63.bpic','--inputs',$Inputs,'--split',$Split,'--workers',$Workers,'--out',$HomeDir) }
        'Live' { $options+=@('v63.live','--out',$HomeDir) }
        'Confirm' { $options+=@('v63.confirm','--out',$HomeDir) }
        'Report' { $options+=@('v63.report','--out',$HomeDir,'--dest',$ReportDir) }
        'Verify' { $options+=@('v63.report','--dest',$ReportDir,'--verify') }
        'Demo' { $options+=@('v63','--dest',$ReportDir,'--question',$Question) }
        'Test' {
            $tmp=Join-Path $env:TEMP ('iciit27-v63-'+[guid]::NewGuid().ToString('N'))
            $options+=@('pytest','-q','v63/test_v63.py','v62/test_v62.py','v61/test_v61.py','v60/test_v60.py','v55/tests','-p','no:cacheprovider','--basetemp',$tmp,'--tb=short')
        }
    }
    if ($Mode -in @('Live','Confirm')) {
        if ($Offline) { $options+='--offline' }
        elseif ($Interactive) { $options+='--interactive' }
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.3 exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH=$previous
    Pop-Location
}
