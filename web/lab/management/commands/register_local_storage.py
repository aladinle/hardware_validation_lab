"""Bootstrap one native directory and enrollment ticket on the trusted local host."""
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, transaction
from django.http import Http404
from agent.client import save_new
from contracts.v1 import ContractError
from lab.agent_services import create_agent
from lab.models import Device, StorageDirectory, User
from lab.services import audit
from lab.storage_directories import register_directory
from lab.submissions import Actor, locked_scope, Rejected
from scripts.storage_observe import probe_directory
from agent.transport import AgentError


class Command(BaseCommand):
    help = 'Register one observed local directory and export a scoped agent invitation into private .local storage.'

    def add_arguments(self, parser):
        for name in ('project', 'administrator', 'directory', 'name', 'output-directory'):
            parser.add_argument('--' + name, required=True)
        parser.add_argument('--confirm-local-directory', action='store_true', required=True)

    def handle(self, *args, **options):
        created_files = []
        output_created = False
        try:
            private = (settings.BASE_DIR.parent / '.local').resolve()
            output = Path(options['output_directory']).absolute()
            if not output.resolve().is_relative_to(private) or output == private:
                raise CommandError('Choose a new private output directory inside the project .local directory.')
            observed = probe_directory(options['directory'])
            administrator = User.objects.get(email=options['administrator'].lower(), is_active=True)
            actor = Actor(administrator.pk)
            with transaction.atomic():
                user, project, *_ = locked_scope(actor, options['project'], manager=True)
                existing = StorageDirectory.objects.filter(project=project, volume_id=observed['volume_id'],
                                                           directory_key=observed['directory_key']).first()
                if existing:
                    if existing.marker_sha256 != observed['marker_sha256'] or existing.name != options['name'].strip():
                        raise Rejected('REGISTRATION_CONFLICT', 'The stored identity requires administrator review.', 409)
                    self.stdout.write(f'Directory already registered as {existing.pk}; enrollment management is available in the portal.')
                    return
                output.mkdir(exist_ok=False)
                output_created = True
                device = Device.objects.create(project=project, name=options['name'], source='actual', capabilities=['directory_storage'])
                audit(user, project, 'storage.device_registered', device.pk)
                agent, invitation = create_agent(actor, project.pk, options['name'], [str(device.pk)])
                registration, _ = register_directory(actor, project.pk, {
                    'name': options['name'], 'device_id': str(device.pk), 'agent_id': str(agent.pk),
                    **{key: observed[key] for key in ('volume_id', 'directory_key', 'marker_sha256')},
                })
                for name, data in (
                    ('enrollment.json', invitation),
                    ('registration.json', {'registration_id': str(registration.pk), 'project_id': str(project.pk),
                                           'device_id': str(device.pk), 'agent_id': str(agent.pk)}),
                ):
                    path = output / name
                    save_new(path, data)
                    created_files.append(path)
            self.stdout.write(f'Registered {registration.pk}. Private invitation saved in the selected output directory.')
        except (OSError, ValueError, ContractError, AgentError, User.DoesNotExist, Rejected, Http404, DatabaseError):
            for path in created_files:
                path.unlink(missing_ok=True)
            if output_created:
                output.rmdir()
            raise CommandError('Registration rejected; verify administrator scope, local marker and private output path.') from None
