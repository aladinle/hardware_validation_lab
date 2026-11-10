"""Fixed review checkpoints around real HTTP/native activity; no production fault option."""
import argparse
import os
from pathlib import Path

parser=argparse.ArgumentParser()
parser.add_argument('--suite', choices=['b7', 'b8'], default='b7')
parser.add_argument('--case',choices=['lost_reply','upload_failure','agent_crash','cancel','detach','disconnect','revocation'],required=True)
parser.add_argument('--state-file',required=True);parser.add_argument('--journal-root',required=True);parser.add_argument('--wheel',required=True)
args=parser.parse_args()
if Path(args.state_file).name!=f'{args.suite}-{args.case}-state.json':raise SystemExit('Use exact isolated review state file.')
from agent import poller
from agent.journal import Journal
from agent.transport import Transport
from agent.client import load_state
credential,_=load_state(args.state_file)
original=Journal.deliver


def deliver(self,*values,**options):
    def checkpoint(name,data):
        if name=='launched':
            marker=Path(args.journal_root).parent/f'{args.suite}-{args.case}-launched.marker'
            marker.write_text('contained native worker passed launch gate')
            if args.case=='agent_crash':os._exit(88)
    return original(self,*values,**options,_checkpoint=checkpoint)


class FaultTransport(Transport):
    uploads=0

    def post(self,path,*values,**options):
        reply=super().post(path,*values,**options)
        if args.case=='lost_reply' and path.endswith('/poll') and reply.get('assignment') is not None:os._exit(89)
        return reply

    def post_binary(self,*values,**options):
        reply=super().post_binary(*values,**options);self.uploads+=1
        if args.case=='upload_failure' and self.uploads==2:os._exit(87)
        return reply


Journal.deliver=deliver;poller.Transport=FaultTransport
raise SystemExit(poller.main(['--state-file',args.state_file,'--journal-root',args.journal_root,'--wheel',args.wheel]))
