[CmdletBinding()]
param(
    [ValidateSet('Dev','Compare','Verify','Test','Audit')][string]$Mode='Verify',
    [string]$Python="$env:USERPROFILE/.venvs/nsai-loan-311/Scripts/python.exe"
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
        'Dev' { $options+=@('v68.run','--dev') }
        'Compare' { $options+=@('v68.run') }
        'Verify' { $options+=@('v68.run','--verify') }
        'Audit' { $options+=@('qa.verify_v68') }
        'Test' { $options+=@('pytest','-q','v66/test_v66.py','v67/test_v67.py','v68/test_v68.py','-p','no:cacheprovider','--tb=short') }
    }
    & $Python @options
    if ($LASTEXITCODE -ne 0) { throw "v6.8 exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH=$previous
    Pop-Location
}
