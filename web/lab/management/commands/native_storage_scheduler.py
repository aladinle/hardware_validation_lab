from django.core.management.base import BaseCommand, CommandError
from contracts.v1 import ContractError
from lab.native_dispatch import schedule_once
from lab.submissions import Rejected


class Command(BaseCommand):
    help = 'One native allocation scan. Disabled until native worker/evidence review; never runs storage IO.'

    def add_arguments(self, parser):
        parser.add_argument('--confirm-native', action='store_true', required=True)

    def handle(self, *args, **options):
        try:
            execution_id = schedule_once()
        except (Rejected, ContractError) as exc:
            raise CommandError(exc.message if isinstance(exc, Rejected) else str(exc)) from None
        self.stdout.write(f'Native assignment: {execution_id or "none"}; no workload executed by this process.')
