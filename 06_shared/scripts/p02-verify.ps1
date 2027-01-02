# Run with pwsh -NoProfile -File from a Docker-enabled Windows desktop.
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/../..").Path
$run=Join-Path $root ('.relay/p02-'+(Get-Date -Format yyyyMMdd-HHmmssfff))
New-Item -ItemType Directory -Path $run | Out-Null
Write-Host "Evidence $run"
$log=Join-Path $run 'verify.log'
function Invoke-VerifiedStep {
    param($Program,[string[]]$Arguments)
    & $Program @Arguments 2>&1 | Tee-Object -FilePath $log -Append
    if($LASTEXITCODE -ne 0){throw "$Program failed ($LASTEXITCODE)"}
}
Push-Location "$root/02_enterprise-agent-rag/backend"
try {
    $env:PYTHONUTF8='1'
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:PYTEST_ADDOPTS='-p no:cacheprovider'
    $env:P02_TEST_DSN=$null
    $python=(Resolve-Path '.venv/Scripts/python.exe').Path
    Invoke-VerifiedStep git @('rev-parse','HEAD')
    Invoke-VerifiedStep docker @('version','--format','{{.Server.Version}}')
    $endpoint=docker context inspect --format '{{.Endpoints.docker.Host}}'
    if($LASTEXITCODE -or $endpoint -notlike 'npipe:*' -or $env:DOCKER_HOST){throw 'Local Windows Docker context required'}
    $target=Join-Path $run 'driver'
    Invoke-VerifiedStep uv @('pip','install','--python',$python,'--target',$target,'--only-binary',':all:','psycopg[binary]==3.3.3')
    $env:PYTHONPATH=$target
    Invoke-VerifiedStep $python @('-c','import psycopg; print(psycopg.__version__)')
    docker image inspect postgres:16 *> $null
    if($LASTEXITCODE){Invoke-VerifiedStep docker @('pull','postgres:16')}
    Invoke-VerifiedStep $python @('-u','migrations/verify_pg.py')
    if(@(Select-String -Path $log -Pattern 'P02 fresh migration and RLS passed').Count -ne 2){throw 'Missing two RLS checks'}
    'PASS P02 two PostgreSQL rebuilds and identity tests' | Tee-Object -FilePath $log -Append
} finally { Pop-Location }
