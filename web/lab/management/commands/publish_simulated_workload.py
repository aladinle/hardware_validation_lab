from django.core.management.base import BaseCommand,CommandError
from django.http import Http404
from contracts.plugins import SIMULATORS
from contracts.v1 import ContractError
from lab.models import User
from lab.submissions import Actor,Rejected,publish


class Command(BaseCommand):
    help='Publish a new immutable installed synthetic IO model; approval/grants remain separate.'

    def add_arguments(self,parser):
        parser.add_argument('project_id');parser.add_argument('definition_id');parser.add_argument('author_email')
        parser.add_argument('--plugin',choices=sorted(SIMULATORS),required=True);parser.add_argument('--wheel',required=True)

    def handle(self,project_id,definition_id,author_email,**options):
        try:
            user=User.objects.get(email=author_email.lower(),is_active=True)
            version=publish(Actor(user.pk),project_id,definition_id,workload_wheel=options['wheel'],plugin=options['plugin'])
        except (User.DoesNotExist,Rejected,ContractError,Http404,ValueError,OSError) as exc:
            raise CommandError('Synthetic publication denied; verify author, zero-header draft and matching package.') from exc
        self.stdout.write(f'Created immutable {options["plugin"]} version {version.pk}; separate approval/version and device grants required.')
