param([ValidateSet('prepare','serve','ui','smoke','stop')][string]$Action='ui')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if($Action -eq 'prepare'){
    & .\.venv\Scripts\python scripts/prepare_load_review.py
    if($LASTEXITCODE -ne 0){throw 'Load fixture preparation failed; preserve its runtime.'}
    exit
}
$study=Get-Content -LiteralPath '.local/load-review-current.json' -Raw | ConvertFrom-Json
if($study.database -notmatch '^hvl_load_[0-9a-f]{12}$'){throw 'Invalid isolated database'}
$env:LAB_LOAD_RUNTIME=$study.runtime
if($Action -eq 'stop'){
    $owned=Get-Content -LiteralPath (Join-Path $study.runtime 'processes.json') -Raw | ConvertFrom-Json
    foreach($record in $owned){
        $process=Get-Process -Id $record.pid -ErrorAction SilentlyContinue
        if($null -eq $process){continue}
        if($process.StartTime.ToUniversalTime().Ticks -ne $record.start_ticks){throw 'PID identity changed; refusing to stop it'}
        Stop-Process -InputObject $process
    }
    Write-Output 'Recorded load server/UI processes stopped; database and reports preserved.'
    exit
}
if($Action -eq 'serve'){
    $env:PGHOST='127.0.0.1'; $env:PGPORT='55449'; $env:PGDATABASE=$study.database; $env:PGUSER='lab_local'
    $env:PGPASSWORD=(Get-Content '.local/pg-password.txt' -Raw).Trim()
    $env:LAB_DB='postgres'; $env:LAB_LOCAL_DEV='1'; $env:LAB_LOAD_TEST='1'; $env:LAB_LOAD_RUN=$study.run_id
    $env:LAB_SECRET_KEY=(Get-Content -LiteralPath (Join-Path $study.runtime 'secret.txt') -Raw).Trim()
    & .\.venv\Scripts\python web/manage.py runserver 127.0.0.1:8766 --noreload --insecure --settings=config.load_settings
}else{
    $loadArgs=@('-m','locust','-f','tests/load/locustfile.py','--host','http://127.0.0.1:8766')
    if($Action -eq 'smoke'){$loadArgs+=@('--headless','--users','5','--spawn-rate','1','--run-time','15s','--csv',(Join-Path $study.runtime 'smoke'))}
    else{$loadArgs+=@('--web-host','127.0.0.1','--web-port','8089','--csv',(Join-Path $study.runtime 'manual'),'--csv-full-history')}
    & .\.local\load-client-venv\Scripts\python @loadArgs
}
if($LASTEXITCODE -ne 0){throw 'Load review command failed; inspect its logs.'}
