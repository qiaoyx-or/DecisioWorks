param([Parameter(ValueFromRemainingArguments = $true)][string[]]$StarterArgs)
$ErrorActionPreference = 'Stop'
$PythonCommand = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
& $PythonCommand (Join-Path $PSScriptRoot 'run.py') @StarterArgs
exit $LASTEXITCODE
