"""Fixed opt-in synthetic fault profiles, never commands or network destinations."""
from .v1 import ContractError, exact_keys, identifier

SCENARIOS=('normal','timeout','cooperative_wait','malformed','worker_crash','cleanup_error')


def simulation(value):
    exact_keys(value,{'scenario','journal_id'})
    if value['scenario'] not in SCENARIOS:raise ContractError('Unknown simulator scenario.')
    return {'scenario':value['scenario'],'journal_id':identifier(value['journal_id'])}
