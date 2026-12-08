from django.core.management.base import BaseCommand, CommandError
from contracts.v1 import ContractError
from lab.models import User
from lab.native_storage import publish
from lab.submissions import Actor, Rejected


class Command(BaseCommand):
    help = 'Publish the installed fixed native release; separate approval and grants remain required.'

    def add_arguments(self, parser):
        for name in ('project', 'author', 'registration', 'name'):
            parser.add_argument('--' + name, required=True)
        parser.add_argument('--confirm-native', action='store_true', required=True)

    def handle(self, *args, **options):
        try:
            user = User.objects.get(email=options['author'], is_active=True)
            version = publish(Actor(user.pk), options['project'], options['registration'], {'name': options['name']}, executable=True)
        except (User.DoesNotExist, Rejected, ContractError) as error:
            raise CommandError(error.message if isinstance(error, Rejected) else 'Native publication rejected.') from None
        self.stdout.write(f'Native version {version.pk}; approve and grant this immutable version before submission.')
