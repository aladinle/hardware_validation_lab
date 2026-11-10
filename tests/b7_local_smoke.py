"""Native synthetic plugin/profile smoke; explicitly installed or Linux source mode."""
import argparse
from pathlib import Path
import sys
import tempfile
import threading
from uuid import uuid4

parser=argparse.ArgumentParser();parser.add_argument('--wheel',required=True);parser.add_argument('--source',action='store_true')
args=parser.parse_args();root=Path(__file__).resolve().parent.parent
if args.source:sys.path.insert(0,str(root))
import agent
if not args.source and 'site-packages' not in agent.__file__:raise SystemExit('Installed smoke must run outside the checkout.')
from agent.runner import run_can
from contracts.plugins import executable_manifest
from contracts.runner_v1 import Limits
from workloads.registry import verify_wheel
wheel=Path(args.wheel).resolve();digest=verify_wheel(wheel)
folder=Path(tempfile.mkdtemp(prefix='b7-local-source-' if args.source else 'b7-local-installed-',dir=root/'.local'))
cases=[('file','simulated_file_io',b'file content',b'file content','normal','PASS'),
       ('network','simulated_network_trace',b'{"sequences":[1,2],"max_latency_ms":10}',b'{"packets":[{"sequence":1,"latency_ms":20}]}','normal','FAIL'),
       ('communication','simulated_communication_trace',b'{"messages":["aabb"]}',b'{"frames":[{"payload":"aabb","checksum":17}]}','normal','PASS')]
for scenario,outcome in (('timeout','TIMEOUT'),('malformed','ERROR'),('worker_crash','ERROR'),('cleanup_error','PASS'),('cooperative_wait','CANCELLED')):
    cases.append((scenario,'can_payload_compare',b'AA BB',b'AA BB',scenario,outcome))
for name,plugin,expected,actual,scenario,outcome in cases:
    scope=folder/name;scope.mkdir();(scope/'expected.txt').write_bytes(expected);(scope/'actual.txt').write_bytes(actual)
    cancel=threading.Event();timer=None
    if scenario=='cooperative_wait':timer=threading.Timer(.6,cancel.set);timer.start()
    try:
        result=run_can(executable_manifest(0,digest,plugin=plugin),scope/'expected.txt',scope/'actual.txt',wheel,scope/'run',parameters={'header_bytes':0},
            limits=Limits(wall_seconds=1 if scenario=='timeout' else 5,cpu_percent=100 if sys.platform.startswith('linux') else 50),
            cancel=cancel,simulation={'scenario':scenario,'journal_id':str(uuid4())})
    finally:
        if timer:timer.cancel();timer.join()
    assert result['outcome']==outcome,(name,result)
    assert result['termination_confirmed'] is True,(name,result)
    if scenario=='cleanup_error':assert result['cleanup_status']=='ERROR' and result['quarantine_required']
    print(f'PASS {name}: {result["outcome"]}, termination confirmed, cleanup={result["cleanup_status"]}',flush=True)
print('Retained native evidence: '+str(folder),flush=True)
