$ErrorActionPreference='Stop'
$env:PYTHONUTF8='1'
$exe = Join-Path $env:APPDATA 'uv/python/cpython-3.10-windows-x86_64-none/python.exe'
if (!(Test-Path $exe)) { $exe='python' }
& $exe "$PSScriptRoot/manage.py" @args
exit $LASTEXITCODE
