# Run with pwsh -NoProfile -File from a Docker-enabled Windows desktop.
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$OutputEncoding=[Console]::OutputEncoding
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
function Invoke-P02Docker {
    param([string[]]$Arguments,[string]$Sql)
    if($PSBoundParameters.ContainsKey('Sql')){
        $out=@($Sql | & $dockerExe --context $context @Arguments 2>&1)
    }else{
        $out=@(& $dockerExe --context $context @Arguments 2>&1)
    }
    $code=$LASTEXITCODE
    foreach($line in $out){$line.ToString() | Add-Content -LiteralPath $log; Write-Host $line}
    if($code -ne 0){throw "Docker $($Arguments[0]) failed ($code)"}
    return $out | ForEach-Object { $_.ToString() }
}
Push-Location "$root/02_enterprise-agent-rag/backend"
try {
    $env:PYTHONUTF8='1'
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:PYTEST_ADDOPTS='-p no:cacheprovider'
    $env:P02_TEST_DSN=$null
    $python=(Resolve-Path '.venv/Scripts/python.exe').Path
    $dockerExe=(Get-Command docker.exe -CommandType Application -ErrorAction Stop).Source
    Invoke-VerifiedStep git @('rev-parse','HEAD')
    "Docker executable: $dockerExe" | Tee-Object -FilePath $log -Append
    $context=(& $dockerExe context show)
    if($LASTEXITCODE){throw 'Cannot read Docker context'}
    $endpoint=(& $dockerExe context inspect $context --format '{{.Endpoints.docker.Host}}')
    if($LASTEXITCODE -or $endpoint -notlike 'npipe:*' -or $env:DOCKER_HOST){throw 'Local Windows Docker context required'}
    "Docker context: $context ($endpoint)" | Tee-Object -FilePath $log -Append
    Invoke-P02Docker @('version','--format','{{.Server.Version}}') | Out-Null
    # Read-only diagnostic with exactly the same executable and context.
    $probe=@'
import subprocess, sys, shutil
print("Python:", sys.executable, flush=True)
print("Docker PATH:", shutil.which("docker"), flush=True)
p = subprocess.run([sys.argv[1], "--context", sys.argv[2], "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True)
print("Python child Docker:", p.returncode, p.stdout.strip(), p.stderr.strip(), flush=True)
'@
    & $python -c $probe $dockerExe $context 2>&1 | Tee-Object -FilePath $log -Append
    "Python probe process exit: $LASTEXITCODE" | Tee-Object -FilePath $log -Append
    $target=Join-Path $run 'driver'
    Invoke-VerifiedStep uv @('pip','install','--python',$python,'--target',$target,'--only-binary',':all:','psycopg[binary]==3.3.3')
    $env:PYTHONPATH=$target
    Invoke-VerifiedStep $python @('-c','import psycopg; print(psycopg.__version__)')
    & $dockerExe --context $context image inspect postgres:16 *> $null
    if($LASTEXITCODE){
        Invoke-P02Docker @('version','--format','{{.Server.Version}}') | Out-Null
        Invoke-P02Docker @('pull','postgres:16') | Out-Null
    }
    $migration=[IO.File]::ReadAllText((Resolve-Path 'migrations/001.sql').Path)+[Environment]::NewLine+[IO.File]::ReadAllText((Resolve-Path 'migrations/002_postgres.sql').Path)
    $rls=[IO.File]::ReadAllText((Resolve-Path 'tests/isolation/rls.sql').Path)
    foreach($attempt in 1,2){
        "P02 independent instance $attempt" | Tee-Object -FilePath $log -Append
        $secret=[Guid]::NewGuid().ToString('N')+[Guid]::NewGuid().ToString('N')
        $previousPassword=$env:POSTGRES_PASSWORD
        $cid=$null
        try {
            $env:POSTGRES_PASSWORD=$secret
            $created=@(Invoke-P02Docker @('run','--pull=never','--rm','-d','--label','project=P02','--tmpfs','/var/lib/postgresql/data','-p','127.0.0.1::5432','-e','POSTGRES_DB=p02_disposable','-e','POSTGRES_PASSWORD','postgres:16'))
            $ids=@($created | Where-Object {$_ -match '^[0-9a-f]{64}$'})
            if($ids.Count -ne 1){throw 'Unexpected Docker container ID'}
            $cid=$ids[0]
        } finally { $env:POSTGRES_PASSWORD=$previousPassword }
        try {
            $ready=$false
            for($i=0;$i -lt 60;$i++){
                $check=@(& $dockerExe --context $context exec $cid pg_isready -h 127.0.0.1 -U postgres -d p02_disposable 2>&1)
                $status=$LASTEXITCODE
                if($status -eq 0){$ready=$true;break}
                if($check -match 'permission denied'){throw 'Docker access denied during readiness check'}
                Start-Sleep -Seconds 1
            }
            if(!$ready){throw 'PostgreSQL startup timeout'}
            $psql=@('exec','-i',$cid,'psql','-X','-v','ON_ERROR_STOP=1','-U','postgres','-d','p02_disposable')
            Invoke-P02Docker -Arguments ($psql+@('-1','-f','-')) -Sql $migration | Out-Null
            Invoke-P02Docker -Arguments ($psql+@('-f','-')) -Sql $rls | Out-Null
            "P02 fresh migration and RLS passed $attempt" | Tee-Object -FilePath $log -Append
            $mapping=@(Invoke-P02Docker @('port',$cid,'5432/tcp'))
            if($mapping.Count -ne 1 -or $mapping[0] -notmatch '^127\.0\.0\.1:(\d+)$'){throw 'Unexpected PostgreSQL port mapping'}
            $port=$Matches[1]
            $env:P02_TEST_DSN="postgresql://postgres:$secret@127.0.0.1:$port/p02_disposable"
            $pytestTemp=Join-Path $run "pytest-$attempt"
            Invoke-VerifiedStep $python @('-m','pytest','-q','-s','--tb=short','--basetemp',$pytestTemp,'tests/isolation/test_identity.py','-k','not reopen')
            "P02 PostgreSQL identity passed $attempt" | Tee-Object -FilePath $log -Append
        } finally {
            $env:P02_TEST_DSN=$null
            if($cid){Invoke-P02Docker @('stop',$cid) | Out-Null}
        }
    }
    'PASS P02 two PostgreSQL rebuilds and identity tests' | Tee-Object -FilePath $log -Append
} finally { Pop-Location }
