"""Real localhost/native failure matrix; owns only its child API processes."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import ProxyHandler,build_opener

root=Path(__file__).resolve().parent.parent
parser=argparse.ArgumentParser()
parser.add_argument('--python',required=True);parser.add_argument('--wheel',required=True)
parser.add_argument('--cases',nargs='+',required=True)
parser.add_argument('--port',type=int,default=8775)
parser.add_argument('--suite', choices=['b7', 'b8'], default='b7')
parser.add_argument('--recheck',action='store_true',help='Replay retained completed/uncertain cases using installed modules from outside checkout.')
args=parser.parse_args()
allowed={'can','file','network','communication','cancel','timeout','malformed','worker_crash','cleanup_error','agent_crash','disconnect','lost_reply','upload_failure','detach','revocation'}
if args.suite == 'b8':
    allowed.update({'can_substitution', 'can_missing', 'can_extra', 'can_insertion', 'can_invalid', 'can_empty'})
if not set(args.cases) <= allowed or args.port not in (8775, 8778):
    raise SystemExit('Use named review cases and dedicated localhost port 8775 or 8778.')
backend=str(root/'.venv/Scripts/python.exe');native=str(Path(args.python).resolve());wheel=str(Path(args.wheel).resolve())
flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
base=os.environ.copy()
base.update(LAB_LOCAL_DEV='1',LAB_DB='postgres',LAB_SIMULATOR_DISPATCH='1')
base['LAB_SECRET_KEY']=(root/'.local/secret.txt').read_text().strip()
base['PGUSER']='lab_local';base['PGPASSWORD']=(root/'.local/pg-password.txt').read_text().strip()
base['PGHOST']='127.0.0.1';base['PGPORT']='55439'
address = f'127.0.0.1:{args.port}'
url = f'http://{address}'
opener=build_opener(ProxyHandler({}))
native_cwd=root/'.local/b7-native-cwd';native_cwd.mkdir(exist_ok=True)


def native_command(command):
    result=list(command)
    for index,value in enumerate(result):
        if value.startswith(('tests/','.local/')):result[index]=str((root/value).resolve())
    return result


for case in args.cases:
    prefix=f'{args.suite}-{case}';env={**base,'PGDATABASE':f'hardware_lab_{args.suite}_{case}_review'}
    if not args.recheck and (root/f'.local/{prefix}-proof.json').exists():
        print('Already verified; preserving '+case,flush=True);continue
    log=(root/f'.local/{prefix}-commands.txt').open('a',encoding='utf-8')
    server_log=(root/f'.local/{prefix}-server.txt').open('a',encoding='utf-8')
    server=None
    def run(command,expected=0):
        native_mode=command[0]==native
        result=subprocess.run(native_command(command) if native_mode else command,cwd=native_cwd if native_mode else root,
            env={**env,'PYTHONPATH':''} if native_mode else env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=50,creationflags=flags)
        log.write(result.stdout);log.flush()
        if result.returncode!=expected:raise RuntimeError(f'{case}: expected {expected}, got {result.returncode}\n'+result.stdout[-2000:])
        return result.stdout
    def helper(mode,*extra):return run([backend,'tests/b7_review.py',mode,*extra])
    def stop_server(process):
        if process.poll() is None:
            if os.name == 'nt':
                # The Windows venv launcher owns the actual Python server as a child.
                subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'],
                               check=True, capture_output=True, timeout=5)
            else:
                process.terminate()
        process.wait(timeout=5)

    def start_server():
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1',args.port))==0:raise RuntimeError('Review port already occupied; existing process preserved.')
        process=subprocess.Popen([backend,'web/manage.py','runserver',address,'--noreload','--insecure'],cwd=root,env=env,
            stdout=server_log,stderr=subprocess.STDOUT,creationflags=flags)
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            if process.poll() is not None:raise RuntimeError('Owned API server failed to start; inspect private server log.')
            try:
                with opener.open(url+'/ready/',timeout=1) as response:
                    if response.status==200:return process
            except OSError:time.sleep(.1)
        stop_server(process)
        raise RuntimeError('Owned API startup deadline exceeded.')
    state=f'.local/{prefix}-state.json';journal=f'.local/{prefix}-journal'
    poll=[native,'-m','agent.poller','--state-file',state,'--journal-root',journal,'--wheel',wheel]
    try:
        print('Starting '+case,flush=True)
        if args.recheck:
            server=start_server()
            run([native,'-c',"import agent; assert 'site-packages' in agent.__file__; print('Using installed native modules outside checkout')"])
            run(poll,2 if case in ('agent_crash','revocation') else 0)
            if case in ('can','file','network','communication'):
                helper('release');helper('queue-again','installed-cold-run')
                run(poll)
                run([backend,'web/manage.py','scheduler','--confirm-simulated','--iterations','1'])
                run(poll+['--count','2','--interval','1'])
            proof=helper('check');print(proof.strip(),flush=True)
            continue
        if args.suite == 'b7':
            helper('upgrade-package',wheel)
        server=start_server()
        if not (root/state).exists():
            helper('refresh-ticket')
            run([native,'-m','agent','enroll','--server',url,'--invitation-file',f'.local/{prefix}-enrollment.json','--state-file',state])
        helper('configure',wheel)
        run(poll+(['--init-journal'] if not (root/journal).exists() else []))
        run([backend,'web/manage.py','scheduler','--confirm-simulated','--iterations','1'])
        if case in ('cancel','detach','disconnect','revocation'):
            marker=root/f'.local/{prefix}-launched.marker'
            if marker.exists():raise RuntimeError('Existing launch marker preserved; inspect prior run instead of relaunching.')
            command=[native,'tests/b7_fault_poll.py','--suite',args.suite,'--case',case,'--state-file',state,'--journal-root',journal,'--wheel',wheel]
            with (root/f'.local/{prefix}-native.txt').open('w',encoding='utf-8') as native_log:
                process=subprocess.Popen(native_command(command),cwd=native_cwd,env={**env,'PYTHONPATH':''},stdout=native_log,stderr=subprocess.STDOUT,creationflags=flags)
                deadline=time.monotonic()+12
                while not marker.exists() and time.monotonic()<deadline and process.poll() is None:time.sleep(.05)
                if not marker.exists():raise RuntimeError('Native launch checkpoint not reached; inspect retained evidence.')
                if case=='disconnect':
                    stop_server(server)
                    server=None
                else:helper('revoke' if case=='revocation' else case)
                code=process.wait(timeout=40)
                if code!=(2 if case=='disconnect' else 0):raise RuntimeError(f'Unexpected native {case} exit {code}')
            if case=='disconnect':
                helper('pending');server=start_server();run(poll)
        elif case in ('agent_crash','lost_reply','upload_failure'):
            expected={'agent_crash':88,'lost_reply':89,'upload_failure':87}[case]
            run([native,'tests/b7_fault_poll.py','--suite',args.suite,'--case',case,'--state-file',state,'--journal-root',journal,'--wheel',wheel],expected)
            if case!='lost_reply':helper('pending')
            run(poll,2 if case=='agent_crash' else 0)
            if case=='agent_crash':
                helper('expire-lease');run([backend,'web/manage.py','scheduler','--confirm-simulated','--iterations','1'])
        else:run(poll+['--count','2','--interval','1'])
        if case=='can':
            helper('release');helper('queue-again')
            run(poll)
            run([backend,'web/manage.py','scheduler','--confirm-simulated','--iterations','1'])
            run(poll+['--count','2','--interval','1'])
        proof=helper('check');print(proof.strip(),flush=True)
    finally:
        if server is not None:
            stop_server(server)
        server_log.close();log.close()
print('Completed selected isolated matrix cases; evidence and credentials remain for explicit retirement.',flush=True)
