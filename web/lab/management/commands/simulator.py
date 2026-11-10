from django.core.management.base import BaseCommand,CommandError
from contracts.simulation_v1 import SCENARIOS
from lab.models import User
from lab.simulation import release,request_cancel,set_state
from lab.submissions import Actor,Rejected
from contracts.v1 import ContractError
from django.http import Http404
import json


class Command(BaseCommand):
    help='Explicit audited simulator attach/detach/cancel/release; never physical hardware.'

    def add_arguments(self,parser):
        parser.add_argument('operation',choices=['attach','detach','cancel','release'])
        parser.add_argument('--actor',required=True)
        parser.add_argument('--project')
        parser.add_argument('--device')
        parser.add_argument('--job')
        parser.add_argument('--execution',help='Attempt ID for release when a job has multiple attempts.')
        parser.add_argument('--scenario',choices=SCENARIOS,default='normal')
        parser.add_argument('--confirm-simulated',action='store_true',required=True)

    def handle(self,*args,**options):
        try:
            actor=Actor(User.objects.get(email=options['actor'].lower(),is_active=True).pk)
            if options['operation'] in ('attach','detach'):
                if not options['project'] or not options['device']:raise ContractError('Project/device required.')
                value=set_state(actor,options['project'],options['device'],attached=options['operation']=='attach',scenario=options['scenario'])
                result={'source':'simulated','attached':value.attached,'scenario':value.scenario}
            else:
                if not options['job']:raise ContractError('Job required.')
                result = release(actor, options['job'], execution_id=options['execution']) if options['operation']=='release' else request_cancel(actor,options['job'])
        except (User.DoesNotExist,Rejected,ContractError,Http404,ValueError) as exc:
            raise CommandError('Simulator action denied: '+(exc.message if isinstance(exc,Rejected) else 'verify identity, scope and safety prerequisites.')) from None
        self.stdout.write(json.dumps(result))
