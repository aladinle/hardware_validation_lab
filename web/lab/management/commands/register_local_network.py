"""Explicit local bootstrap; exports only into a new ignored private directory."""
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction, DatabaseError
from django.http import Http404
from agent.client import save_new
from contracts.v1 import ContractError
from lab.agent_services import create_agent
from lab.models import Device, NetworkEndpoint, User
from lab.native_network import register
from lab.services import audit
from lab.submissions import Actor, Rejected, locked_scope
from scripts.native_network_agent import local_policy
from scripts.network_protocol import checksum


class Command(BaseCommand):
    help = 'Register a locally configured loopback software endpoint and scoped invitation; never approves or executes it.'

    def add_arguments(self, parser):
        for key in ('project', 'administrator', 'config', 'name', 'output-directory'):
            parser.add_argument('--' + key, required=True)
        parser.add_argument('--confirm-local-endpoint', action='store_true', required=True)

    def handle(self, *args, **options):
        created, output_created = [], False
        output = Path(options['output_directory']).absolute()
        try:
            private = (settings.BASE_DIR.parent / '.local').resolve()
            if output.resolve() == private or not output.resolve().is_relative_to(private):
                raise CommandError('Choose a new private output directory inside .local.')
            selected = local_policy(options['config'])
            administrator = User.objects.get(email=options['administrator'].lower(), is_active=True)
            actor = Actor(administrator.pk)
            with transaction.atomic():
                user, project, *_ = locked_scope(actor, options['project'], manager=True)
                existing = NetworkEndpoint.objects.filter(project=project, name=options['name'].strip(), configuration_sha256=checksum(selected)).first()
                if existing:
                    self.stdout.write(f'Endpoint already registered as {existing.pk}; preserve the original agent identity and journal.')
                    return
                output.mkdir(exist_ok=False)
                output_created = True
                device = Device.objects.create(project=project, name=options['name'], source='actual', capabilities=['loopback_http'])
                audit(user, project, 'network.device_configured', device.pk)
                agent, invitation = create_agent(actor, project.pk, options['name'], [str(device.pk)])
                record, _ = register(actor, project.pk, {'name': options['name'], 'device_id': str(device.pk),
                    'agent_id': str(agent.pk), 'configuration': selected})
                for name, value in (('enrollment.json', invitation), ('registration.json', {'project_id': str(project.pk),
                    'registration_id': str(record.pk), 'agent_id': str(agent.pk), 'device_id': str(device.pk)})):
                    path = output / name
                    save_new(path, value)
                    created.append(path)
            self.stdout.write(f'Configured endpoint {record.pk}; private invitation saved. No policy approval, grant or execution was created.')
        except (OSError, ValueError, ContractError, DatabaseError, User.DoesNotExist, Rejected, Http404):
            for path in created:
                path.unlink(missing_ok=True)
            if output_created:
                output.rmdir()
            raise CommandError('Network registration rejected; check local config, administrator scope and new private output directory.') from None
