param([ValidateSet('test','native')][string]$Mode='test', [string]$Python='python')
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false
Push-Location (Split-Path $PSScriptRoot)
try {
    $r=New-Item -ItemType Directory "results/m02-r-$(Get-Date -Format yyyyMMddHHmmssfff)"
    Write-Host $r.FullName
    & $Python -V *> "$r/env.log"
    git rev-parse HEAD >> "$r/env.log"
    if ($Mode -eq 'test') {
        docker --context desktop-linux version *>> "$r/env.log"
        docker --context desktop-linux image inspect postgres:16-bookworm --format '{{.Id}}' *>> "$r/env.log"
    }
    foreach ($step in 'static',$Mode) {
        $file="$r/$step.log"
        & $Python -X utf8 -u infra/pg.py $step *> $file
        $code=$LASTEXITCODE
        "$Python -X utf8 -u infra/pg.py $step exit=$code" | Tee-Object -Append "$r/commands.log"
        Get-Content $file -Tail 4
        if ($code -ne 0) { throw "Failed $step, see $file" }
    }
    if ((Get-Content $file -Tail 1) -cne 'PASS independent rebuilds') { throw 'Missing PASS marker' }
} finally {
    Pop-Location
}
