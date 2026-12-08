from django.core.management.base import BaseCommand, CommandError
from contracts.v1 import ContractError
from scripts.network_protocol import SOURCE
from lab.native_dispatch import schedule_once
from lab.submissions import Rejected


class Command(BaseCommand):
    help = 'One explicitly enabled native network allocation scan; no network IO in this process.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm-native', action='store_true', required=True)

    def handle(self, *args, **options):
        try:
            execution = schedule_once(SOURCE)
        except (Rejected, ContractError) as error:
            raise CommandError(error.message if isinstance(error, Rejected) else str(error)) from None
        self.stdout.write(f'Native network assignment: {execution or "none"}.')
