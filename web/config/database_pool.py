"""One explicit PostgreSQL pool configuration, shared by portal and load settings."""
from copy import deepcopy
import os

from django.core.exceptions import ImproperlyConfigured


def configure_pool(database, flag):
    value = os.environ.get(flag, '0')
    if value not in {'0', '1'}:
        raise ImproperlyConfigured(f'{flag} must be 0 or 1.')
    if value == '1' and database['ENGINE'] != 'django.db.backends.postgresql':
        raise ImproperlyConfigured(f'{flag}=1 requires PostgreSQL.')
    configured = deepcopy(database)
    configured.update(CONN_MAX_AGE=0, CONN_HEALTH_CHECKS=value == '1')
    options = configured.setdefault('OPTIONS', {})
    options.pop('pool', None)
    if value == '1':
        options['pool'] = {'min_size': 1, 'max_size': 8, 'timeout': 5}
    return configured
