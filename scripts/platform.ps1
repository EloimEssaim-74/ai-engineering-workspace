param([Parameter(ValueFromRemainingArguments = $true)][string[]]$PlatformArgs)

$ErrorActionPreference = 'Stop'
$entry = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'platform.py'
$python = Join-Path $env:APPDATA 'uv\python\cpython-3.10-windows-x86_64-none\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    $found = (& uv python find 3.10 2>$null | Select-Object -First 1)
    if ($LASTEXITCODE -eq 0 -and $found) {
        $python = "$found".Trim()
    } else {
        $python = 'python'
    }
}
& $python -X utf8 -B $entry @PlatformArgs
exit $LASTEXITCODE
