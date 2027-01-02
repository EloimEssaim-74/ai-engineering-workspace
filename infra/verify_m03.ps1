# Requires ordinary desktop PowerShell 7, Docker Desktop, uv and project model.
[CmdletBinding()]
param(
    [switch]$PreflightOnly,
    [string]$TempParent
)
$ErrorActionPreference='Stop'
$OutputEncoding=[Console]::OutputEncoding=[Text.Encoding]::UTF8
$project=(Resolve-Path "$PSScriptRoot/..").Path
$run=Join-Path $project ('results/m03-pg-'+(Get-Date -Format yyyyMMdd-HHmmssfff)+'-'+[Guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $run | Out-Null
$log=Join-Path $run 'verify.log'
Write-Host "Evidence $run"
function Write-RunLog([string]$Line) {
    $Line | Tee-Object -FilePath $log -Append | Write-Host
}
function Invoke-CheckedStep {
    param([string]$Program,[string[]]$Arguments)
    & $Program @Arguments 2>&1 | Tee-Object -FilePath $log -Append | Write-Host
    if($LASTEXITCODE -ne 0){throw "$Program failed ($LASTEXITCODE); see $log"}
}
function Invoke-M03Docker {
    param([string[]]$Arguments,[string]$Sql)
    if($PSBoundParameters.ContainsKey('Sql')){
        $out=@($Sql | & $dockerExe --context $context @Arguments 2>&1)
    }else{
        $out=@(& $dockerExe --context $context @Arguments 2>&1)
    }
    $code=$LASTEXITCODE
    foreach($line in $out){Write-RunLog $line.ToString()}
    if($code -ne 0){throw "Docker $($Arguments[0]) failed ($code); see $log"}
    return $out | ForEach-Object {$_.ToString()}
}
$names=@('PYTHONUTF8','PYTHONDONTWRITEBYTECODE','PYTEST_ADDOPTS','PYTHONPATH','P02_TEST_DSN','P02_M03_DSN','P02_M03_APP_DSN','POSTGRES_PASSWORD')
$saved=@{}
foreach($name in $names){$saved[$name]=[Environment]::GetEnvironmentVariable($name,'Process')}
Push-Location "$project/backend"
try {
    $env:PYTHONUTF8='1'
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:PYTEST_ADDOPTS='-p no:cacheprovider'
    $env:PYTHONPATH=$null
    $env:P02_TEST_DSN=$null
    $env:P02_M03_DSN=$null
    $env:P02_M03_APP_DSN=$null
    $python=(Resolve-Path '.venv/Scripts/python.exe').Path
    Invoke-CheckedStep git @('rev-parse','HEAD')
    # Pytest creates --basetemp with mode 0700. Do not use a PowerShell-created
    # evidence directory as its parent: Windows ACLs may differ for Python.
    $tempCode='import sys,tempfile; print(tempfile.mkdtemp(prefix="p02-m03-",dir=sys.argv[1] if len(sys.argv)>1 else None))'
    $tempArgs=@('-c',$tempCode)
    if($TempParent){$tempArgs+=@($TempParent)}
    $tempOutput=@(& $python @tempArgs 2>&1)
    $tempExit=$LASTEXITCODE
    foreach($line in $tempOutput){Write-RunLog $line.ToString()}
    if($tempExit -ne 0 -or $tempOutput.Count -ne 1 -or -not [IO.Path]::IsPathFullyQualified($tempOutput[0].ToString())){
        throw "Python could not allocate an isolated temporary root; see $log"
    }
    $testRoot=$tempOutput[0].ToString()
    Write-RunLog "Python-owned pytest root: $testRoot"
    Write-RunLog 'Local temporary-directory preflight (SQLite reopen only; not PostgreSQL evidence)'
    Invoke-CheckedStep $python @('-m','pytest','-s','-q','--tb=short','--basetemp',(Join-Path $testRoot 'preflight'),'tests/isolation/test_identity.py::test_reopen')
    Write-RunLog 'PASS P02 M03 pytest temporary-directory preflight'
    if($PreflightOnly){return}
    $dockerExe=(Get-Command docker.exe -CommandType Application -ErrorAction Stop).Source
    $context=(& $dockerExe context show)
    if($LASTEXITCODE){throw 'Cannot read Docker context'}
    $endpoint=(& $dockerExe context inspect $context --format '{{.Endpoints.docker.Host}}')
    if($LASTEXITCODE -or $endpoint -notlike 'npipe:*' -or $env:DOCKER_HOST -or $env:DOCKER_CONTEXT){throw 'Local Windows Docker context required'}
    Write-RunLog "Docker context: $context ($endpoint)"
    Invoke-M03Docker @('version','--format','{{.Server.Version}}') | Out-Null
    $target=Join-Path $run 'driver'
    Invoke-CheckedStep uv @('pip','install','--python',$python,'--target',$target,'--only-binary',':all:','psycopg[binary]==3.3.3','pypdf==7.4.1')
    $env:PYTHONPATH=$target
    Invoke-CheckedStep $python @('-c','import psycopg,pypdf,fastapi; print(psycopg.__version__,pypdf.__version__,fastapi.__version__); assert psycopg.__version__=="3.3.3" and pypdf.__version__=="7.4.1"')
    & $dockerExe --context $context image inspect postgres:16 *> $null
    if($LASTEXITCODE){Invoke-M03Docker @('pull','postgres:16') | Out-Null}
    $base=(Get-Content migrations/001.sql,migrations/002_postgres.sql -Raw) -join "`n"
    $upgrade=(Get-Content migrations/003_ingestion.sql,migrations/004_ingestion_postgres.sql -Raw) -join "`n"
    foreach($attempt in 1,2){
        Write-RunLog "P02 M03 isolated instance $attempt"
        $secret=[Guid]::NewGuid().ToString('N')+[Guid]::NewGuid().ToString('N')
        $cid=$null
        try {
            $env:POSTGRES_PASSWORD=$secret
            $created=@(Invoke-M03Docker @('run','--pull=never','--rm','-d','--label','project=P02','--label','milestone=M03','--tmpfs','/var/lib/postgresql/data','-p','127.0.0.1::5432','-e','POSTGRES_DB=p02_disposable','-e','POSTGRES_PASSWORD','postgres:16'))
            $ids=@($created | Where-Object {$_ -match '^[0-9a-f]{64}$'})
            if($ids.Count -ne 1){throw 'Unexpected Docker container ID'}
            $cid=$ids[0]
        } finally {$env:POSTGRES_PASSWORD=$saved['POSTGRES_PASSWORD']}
        try {
            $ready=$false
            for($i=0;$i -lt 60;$i++){
                $check=@(& $dockerExe --context $context exec $cid pg_isready -h 127.0.0.1 -U postgres -d p02_disposable 2>&1)
                if($LASTEXITCODE -eq 0){$ready=$true;break}
                if($check -match 'permission denied'){throw 'Docker access denied'}
                Start-Sleep -Seconds 1
            }
            if(!$ready){throw 'PostgreSQL startup timeout'}
            $psql=@('exec','-i',$cid,'psql','-X','-v','ON_ERROR_STOP=1','-U','postgres','-d','p02_disposable')
            Invoke-M03Docker -Arguments ($psql+@('-1','-f','-')) -Sql $base | Out-Null
            Invoke-M03Docker -Arguments ($psql+@('-f','-')) -Sql (Get-Content tests/isolation/rls.sql -Raw) | Out-Null
            Invoke-M03Docker -Arguments ($psql+@('-c',"INSERT INTO tenant VALUES ('m02-preserved',1,10,0)")) | Out-Null
            Invoke-M03Docker -Arguments ($psql+@('-1','-f','-')) -Sql $upgrade | Out-Null
            Invoke-M03Docker -Arguments ($psql+@('-c',"DO `$`$ BEGIN IF NOT EXISTS(SELECT FROM tenant WHERE tenant_id='m02-preserved') THEN RAISE EXCEPTION 'M02 row lost'; END IF; END `$`$; DELETE FROM tenant WHERE tenant_id='m02-preserved';")) | Out-Null
            Invoke-M03Docker -Arguments ($psql+@('-f','-')) -Sql (Get-Content tests/isolation/rls_m03.sql -Raw) | Out-Null
            $mapping=@(Invoke-M03Docker @('port',$cid,'5432/tcp'))
            if($mapping.Count -ne 1 -or $mapping[0] -notmatch '^127\.0\.0\.1:(\d+)$'){throw 'Unexpected PostgreSQL port mapping'}
            $port=$Matches[1]
            $env:P02_TEST_DSN="postgresql://postgres:$secret@127.0.0.1:$port/p02_disposable"
            Invoke-CheckedStep $python @('-m','pytest','-s','-q','--tb=short','--basetemp',(Join-Path $testRoot "m02-$attempt"),'tests/isolation/test_identity.py','-k','not reopen')
            $appSecret=[Guid]::NewGuid().ToString('N')+[Guid]::NewGuid().ToString('N')
            Invoke-M03Docker -Arguments ($psql+@('-f','-')) -Sql "CREATE ROLE p02_runtime LOGIN INHERIT NOSUPERUSER NOBYPASSRLS PASSWORD '$appSecret'; GRANT p02_app TO p02_runtime;" | Out-Null
            $env:P02_M03_APP_DSN="postgresql://p02_runtime:$appSecret@127.0.0.1:$port/p02_disposable"
            $env:P02_M03_DSN=$env:P02_TEST_DSN
            $env:P02_TEST_DSN=$null
            Invoke-CheckedStep $python @('-m','pytest','-s','-q','--tb=short','--basetemp',(Join-Path $testRoot "m03-$attempt"),'tests/isolation/test_ingestion.py')
            Write-RunLog "PASS P02 M03 PostgreSQL upgrade/RLS and ingestion round $attempt"
        } finally {
            $env:P02_M03_DSN=$null
            $env:P02_M03_APP_DSN=$null
            $env:P02_TEST_DSN=$null
            if($cid){Invoke-M03Docker @('stop',$cid) | Out-Null}
        }
    }
    Write-RunLog 'PASS P02 M03 two PostgreSQL rebuilds, RLS, ingestion and rollback'
} finally {
    Pop-Location
    foreach($name in $names){[Environment]::SetEnvironmentVariable($name,$saved[$name],'Process')}
}
