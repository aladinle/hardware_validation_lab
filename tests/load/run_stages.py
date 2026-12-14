"""Bounded 10/25/50-user headless stages with real hold-time and resource guards."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

import psutil

ROOT = Path(__file__).resolve().parents[2]


def totals(path):
    try:
        with path.open(newline='', encoding='utf-8-sig') as stream:
            return next(row for row in csv.DictReader(stream) if row['Name'] == 'Aggregated')
    except (OSError, StopIteration, KeyError, ValueError):
        return None


def stop_tree(process):
    try:
        parent = psutil.Process(process.pid)
        for child in reversed(parent.children(recursive=True)):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
        parent.kill()
    except psutil.NoSuchProcess:
        pass
    process.wait(timeout=10)


def run(smoke=False, ten_only=False, diagnostic=False, upper_only=False):
    study = json.loads((ROOT/'.local/load-review-current.json').read_text())
    runtime = Path(study['runtime'])
    os.environ['LAB_LOAD_RUNTIME'] = str(runtime)
    server = json.loads((runtime/'auto-server-process.json').read_text(encoding='utf-8-sig'))
    app = psutil.Process(server['pid'])
    assert abs(app.create_time()-server['created_epoch']) < .1
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with client.open(study['origin']+'/__load_identity__', timeout=5) as response:
        identity = json.load(response)
    assert identity['run_id'] == study['run_id'] and identity['database'] == study['database'] and not identity['dispatch_enabled']
    output = runtime/('auto-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    output.mkdir(exist_ok=False)
    result = {'state':'RUNNING','mode':'upper-only' if upper_only else ('diagnostic' if diagnostic else ('smoke' if smoke else ('ten-only' if ten_only else 'stages'))),'scope':'preauthenticated read-only local dev server; no production capacity claim',
              'http_client':os.environ.get('LAB_LOAD_HTTP_CLIENT','requests'),
              'gevent_loop':os.environ.get('GEVENT_LOOP','platform-default'),
              'force_native_nonblocking':os.environ.get('LAB_LOAD_FORCE_NONBLOCK')=='1',
              'close_connections':os.environ.get('LAB_LOAD_CLOSE_CONNECTIONS')=='1',
              'output':str(output),'started_at':datetime.now(timezone.utc).isoformat(),'stages':[],
              'guards':{'any_request_failure':True,'host_cpu_percent':90,'sustained_seconds':15,
                        'minimum_available_ram_bytes':512*1024*1024,'app_rss_limit_bytes':512*1024*1024,
                        'p95_ms_limit':2000}}
    status = output/'status.json'
    def save():
        temp = output/'status.tmp'
        temp.write_text(json.dumps(result,indent=2))
        os.replace(temp,status)
    (runtime/'auto-current.json').write_text(json.dumps({'output':str(output)}))
    save()
    child = None
    try:
        if upper_only:
            assert os.environ.get('LAB_LOAD_HTTP_CLIENT') == 'native-thread', 'Upper-only requires the separately validated native-thread profile.'
            plan = ((25,2,600),(50,2,600))
        elif diagnostic:
            plan = ((10,1,60),)
        elif smoke:
            plan = ((2,1,5),)
        elif ten_only:
            plan = ((10,1,300),)
        else:
            plan = ((10,1,300),(25,2,600),(50,2,600))
        for users,rate,hold in plan:
            folder = output/f'users-{users}'
            folder.mkdir()
            os.environ['GEVENT_MONITOR_THREAD_ENABLE'] = 'true'
            os.environ['GEVENT_MAX_BLOCKING_TIME'] = '2'
            os.environ['LAB_LOAD_SOCKET_TRACE'] = str(folder/'socket-delays.jsonl')
            os.environ['LAB_LOAD_NATIVE_TRACE'] = str(folder/'native-timings.jsonl')
            duration = math.ceil(users/rate)+hold+4
            args=[sys.executable,'-m','locust','-f',str(ROOT/'tests/load/locustfile.py'),
                  '--host',study['origin'],'--headless','--users',str(users),'--spawn-rate',str(rate),
                  '--run-time',str(duration)+'s','--csv',str(folder/'stats'),'--csv-full-history','--html',str(folder/'report.html')]
            result['current']={'users':users,'rate':rate,'required_hold_seconds':hold,'planned_total_seconds':duration}
            save()
            started = time.monotonic()
            pressure_since = None
            with (folder/'locust.log').open('wb') as log, (folder/'resources.jsonl').open('w') as samples:
                child=subprocess.Popen(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                while child.poll() is None:
                    if (runtime/'STOP_AUTO').exists():
                        raise InterruptedError('Operator requested stop.')
                    elapsed=time.monotonic()-started
                    if elapsed > duration+30:
                        raise RuntimeError('Stage process deadline exceeded.')
                    memory=psutil.virtual_memory()
                    cpu=psutil.cpu_percent(interval=None)
                    rss=app.memory_info().rss
                    row=totals(folder/'stats_stats.csv')
                    if row and int(row['Failure Count'])>0:
                        raise RuntimeError('Request failure; no higher stage will start.')
                    bad=(cpu>90 or memory.available<512*1024*1024 or rss>512*1024*1024
                         or (row and row['95%']!='N/A' and float(row['95%'])>2000))
                    pressure_since=(pressure_since or time.monotonic()) if bad else None
                    if pressure_since and time.monotonic()-pressure_since>=15:
                        raise RuntimeError('Sustained host/app/latency resource guard exceeded.')
                    samples.write(json.dumps({'elapsed':elapsed,'host_cpu_percent':cpu,'available_ram':memory.available,
                                               'app_rss':rss})+'\n'); samples.flush()
                    result['current'].update(elapsed_seconds=round(elapsed,1),requests=int(row['Request Count']) if row else 0,
                        failures=int(row['Failure Count']) if row else 0,p95_ms=row['95%'] if row else None)
                    save()
                    time.sleep(1)
            code=child.returncode
            child=None
            row=totals(folder/'stats_stats.csv')
            assert code==0 and row and int(row['Failure Count'])==0, f'Locust exit={code}; missing statistics or request failures.'
            with (folder/'stats_stats_history.csv').open(newline='',encoding='utf-8-sig') as stream:
                history=[r for r in csv.DictReader(stream) if r['Name']=='Aggregated']
            full=[r for r in history if int(r['User Count'])==users]
            assert full and max(int(r['User Count']) for r in history)==users, 'Requested user count was not measured.'
            first,last=float(full[0]['Timestamp']),float(full[-1]['Timestamp'])
            assert last-first>=hold, 'Insufficient measured full-user hold duration.'
            assert all(int(r['User Count'])==users for r in history if first<=float(r['Timestamp'])<=last), 'User count dropped during hold.'
            gap=max((float(b['Timestamp'])-float(a['Timestamp']) for a,b in zip(full,full[1:])),default=0)
            assert gap<=5, f'Load-generator history gap {gap:g}s exceeds 5s; hold is not qualified.'
            data=[json.loads(line) for line in (folder/'resources.jsonl').read_text().splitlines()]
            stage={'users':users,'state':'COMPLETED_NO_ERRORS','requests':int(row['Request Count']),
                'failures':0,'p95_ms':float(row['95%']),'p99_ms':float(row['99%']),
                'average_ms':float(row['Average Response Time']),'rps':float(row['Requests/s']),
                'maximum_response_ms':float(row['Max Response Time']),'maximum_history_gap_seconds':gap,
                'full_users_hold_seconds':last-first,'total_elapsed_seconds':time.monotonic()-started,
                'peak_app_working_set_bytes':max(r['app_rss'] for r in data),
                'peak_host_cpu_percent':max(r['host_cpu_percent'] for r in data),
                'minimum_available_ram_bytes':min(r['available_ram'] for r in data),
                'report_sha256':hashlib.sha256((folder/'report.html').read_bytes()).hexdigest()}
            (folder/'summary.json').write_text(json.dumps(stage,indent=2))
            result['stages'].append(stage); save(); print(json.dumps(stage),flush=True)
        result['state']='COMPLETE'
    except (Exception,KeyboardInterrupt) as error:
        result.update(state='STOPPED_INCOMPLETE',reason=f'{type(error).__name__}: {error}')
        if child is not None and child.poll() is None:
            stop_tree(child)
    finally:
        result['finished_at']=datetime.now(timezone.utc).isoformat()
        save()
    return 0 if result['state']=='COMPLETE' else 2


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--smoke', action='store_true', help='Verify automation with two users and a five-second hold only.')
    mode.add_argument('--ten-only', action='store_true', help='Run only ten users with the full five-minute hold.')
    mode.add_argument('--diagnostic', action='store_true', help='Ten-user diagnostic with a one-minute required hold; not the full stage.')
    mode.add_argument('--upper-only', action='store_true', help='Native-thread profile: 25 then 50 users, ten-minute holds, after separate stability validation.')
    options = parser.parse_args()
    raise SystemExit(run(options.smoke, options.ten_only, options.diagnostic, options.upper_only))
