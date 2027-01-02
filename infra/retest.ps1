param([ValidateSet('test','native')][string]$Mode='test', [string]$Python, [switch]$PullIfMissing)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false

function Resolve-P04Python {
    $candidates = if ($Python) {
        (Get-Command $Python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    } else {
        '.\.venv\Scripts\python.exe'
        Get-Command python,python3 -All -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty Source
        Get-ChildItem "$env:APPDATA\uv\python\cpython-*\python.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -ExpandProperty FullName
    }
    foreach ($exe in $candidates) {
        if (!$exe -or $exe -like '*\Microsoft\WindowsApps\*' -or !(Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
        try {
            & $exe -I -c 'import sys; sys.exit(sys.version_info < (3,11))' *> $null
            if ($LASTEXITCODE -eq 0) { return (Resolve-Path -LiteralPath $exe).Path }
        } catch { continue }
    }
    throw 'No usable Python 3.11+. Supply -Python with the full path to python.exe.'
}

$priorEncoding = [Console]::OutputEncoding
Push-Location (Split-Path $PSScriptRoot)
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $r=New-Item -ItemType Directory "results/m02-r-$(Get-Date -Format yyyyMMddHHmmssfff)"
    Write-Host $r.FullName
    $Python=Resolve-P04Python
    $Python | Set-Content "$r/env.log"
    & $Python -V *>> "$r/env.log"
    git rev-parse HEAD >> "$r/env.log"
    foreach ($step in 'static',$Mode) {
        if ($step -eq 'test') {
            docker --context desktop-linux version *>> "$r/env.log"
            if ($LASTEXITCODE) { throw "Docker desktop-linux unavailable. See $r/env.log" }
            docker --context desktop-linux image inspect postgres:16-bookworm --format '{{.Id}}' *> "$r/image.log"
            $inspect=$LASTEXITCODE
            Get-Content "$r/image.log" >> "$r/env.log"
            if ($inspect) {
                if (!(Select-String -Quiet -Path "$r/image.log" -SimpleMatch 'No such image')) {
                    throw "Image inspection failed. See $r/image.log"
                }
                if (!$PullIfMissing) { throw 'Missing postgres:16-bookworm. Retry with -PullIfMissing.' }
                Write-Host 'Pulling postgres:16-bookworm'
                docker --context desktop-linux pull postgres:16-bookworm *> "$r/pull.log"
                if ($LASTEXITCODE) { throw "Image pull failed. See $r/pull.log" }
            }
        }
        $file="$r/$step.log"
        & $Python -X utf8 -u infra/pg.py $step *> $file
        $code=$LASTEXITCODE
        "$Python -X utf8 -u infra/pg.py $step exit=$code" | Tee-Object -Append "$r/commands.log"
        Get-Content $file -Tail 4
        if ($code -ne 0) { throw "Failed $step, see $file" }
    }
    if ((Get-Content $file -Tail 1) -cne 'PASS independent rebuilds') { throw 'Missing PASS marker' }
} finally {
    [Console]::OutputEncoding = $priorEncoding
    Pop-Location
}
