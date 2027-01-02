param([string]$Python, [switch]$PullIfMissing, [switch]$LocalOnly)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false

# Keep the same interpreter discovery strategy as the M02 retest, without
# invoking it or changing shared environment / machine configuration.
function Resolve-M03Python {
    $candidates = if ($Python) {
        (Get-Command $Python -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1).Source
    } else {
        Get-Command python,python3 -All -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty Source
        Get-ChildItem "$env:APPDATA/uv/python/cpython-*/python.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -ExpandProperty FullName
    }
    foreach ($exe in $candidates) {
        if (!$exe -or $exe -like '*\Microsoft\WindowsApps\*' -or !(Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
        try {
            & $exe -I -c 'import sys; sys.exit(not ((3,11) <= sys.version_info[:2] < (3,14)))' *> $null
            if ($LASTEXITCODE -eq 0) { return (Resolve-Path -LiteralPath $exe).Path }
        } catch { continue }
    }
    throw 'No usable CPython 3.11-3.13. Supply -Python with the full path to python.exe.'
}

function Invoke-M03Step {
    param([string]$Name,[string]$Executable,[string[]]$Arguments)
    $file = Join-Path $run "$Name.log"
    & $Executable @Arguments *> $file
    $code = $LASTEXITCODE
    "$Executable $($Arguments -join ' ') exit=$code" | Tee-Object -Append "$run/commands.log"
    Get-Content $file -Tail 8
    if ($code -ne 0) { throw "Failed $Name; see $file" }
}

$oldEncoding = [Console]::OutputEncoding
$oldPythonPath = $env:PYTHONPATH
$oldUtf8 = $env:PYTHONUTF8
Push-Location (Split-Path $PSScriptRoot)
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $env:PYTHONUTF8='1'
    $run = (New-Item -ItemType Directory "results/m03-$(Get-Date -Format yyyyMMddHHmmssfff)").FullName
    Write-Host $run
    git rev-parse HEAD > "$run/env.log"
    $base = Resolve-M03Python
    & $base -V *>> "$run/env.log"
    if (!$LocalOnly) {
        Invoke-M03Step -Name docker-version -Executable docker -Arguments @('--context','desktop-linux','version')
        docker --context desktop-linux image inspect postgres:16-bookworm --format '{{.Id}}' *> "$run/image.log"
        $code = $LASTEXITCODE
        "docker image inspect postgres:16-bookworm exit=$code" >> "$run/commands.log"
        if ($code) {
            if (!(Select-String -Quiet -Path "$run/image.log" -SimpleMatch 'No such image')) {
                throw "Image inspection failed; see $run/image.log"
            }
            if (!$PullIfMissing) { throw 'Missing postgres:16-bookworm. Rerun with -PullIfMissing.' }
            Invoke-M03Step -Name pull -Executable docker -Arguments @('--context','desktop-linux','pull','postgres:16-bookworm')
            Invoke-M03Step -Name image -Executable docker -Arguments @('--context','desktop-linux','image','inspect','postgres:16-bookworm','--format','{{.Id}}')
        }
    }
    # Do not delete an existing environment; fail clearly if it is incompatible.
    $venv = Join-Path $PWD.Path 'backend/.venv/Scripts/python.exe'
    if (!(Test-Path -LiteralPath $venv)) {
        Invoke-M03Step -Name venv -Executable $base -Arguments @('-m','venv','--without-pip','backend/.venv')
    }
    Invoke-M03Step -Name python-version -Executable $venv -Arguments @('-I','-c','import sys; print(sys.version); sys.exit(not ((3,11) <= sys.version_info[:2] < (3,14)))')
    Invoke-M03Step -Name dependencies -Executable uv -Arguments @('pip','sync','--python',$venv,'backend/requirements.lock')
    Invoke-M03Step -Name dependency-check -Executable uv -Arguments @('pip','check','--python',$venv)
    Invoke-M03Step -Name installed-versions -Executable uv -Arguments @('pip','freeze','--python',$venv)
    $env:PYTHONPATH = Join-Path $PWD.Path 'backend'
    Invoke-M03Step -Name static -Executable $venv -Arguments @('-X','utf8','-u','infra/pg.py','static')
    Invoke-M03Step -Name contract -Executable $venv -Arguments @('-X','utf8','-u','tests/test_m03_contract.py')
    if ($LocalOnly) {
        Write-Host 'PASS M03 local checks (PostgreSQL not executed)'
        return
    }
    Invoke-M03Step -Name postgres -Executable $venv -Arguments @('-X','utf8','-u','infra/verify_m03.py')
    if ((Get-Content "$run/postgres.log" -Tail 1) -cne 'PASS M03 PostgreSQL acceptance') {
        throw 'Missing M03 PASS marker'
    }
    Write-Host 'PASS M03 PostgreSQL acceptance'
} finally {
    [Console]::OutputEncoding = $oldEncoding
    $env:PYTHONPATH = $oldPythonPath
    $env:PYTHONUTF8 = $oldUtf8
    Pop-Location
}
