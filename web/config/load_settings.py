"""Isolated loopback, pre-authenticated read-only portal load review."""
import re
from .settings import *  # noqa: F403

if (os.environ.get('LAB_LOAD_TEST') != '1' or os.environ.get('LAB_DB') != 'postgres'
        or not re.fullmatch(r'hvl_load_[0-9a-f]{12}', os.environ.get('PGDATABASE', ''))
        or os.environ.get('PGHOST') != '127.0.0.1' or os.environ.get('PGPORT') != '55449'):
    raise ImproperlyConfigured('Load review requires its isolated local PostgreSQL database.')
LOAD_RUN = os.environ['LAB_LOAD_RUN']
LOAD_RUNTIME = Path(os.environ['LAB_LOAD_RUNTIME']).resolve()
if not LOAD_RUNTIME.is_relative_to(BASE_DIR.parent / '.local'):
    raise ImproperlyConfigured('Load runtime must be inside the private workspace .local folder.')
SIMULATOR_DISPATCH = False
NATIVE_STORAGE_DISPATCH = False
NATIVE_NETWORK_DISPATCH = False
SESSION_COOKIE_NAME = 'hvl_load_session'
CSRF_COOKIE_NAME = 'hvl_load_csrf'
SESSION_COOKIE_AGE = 7200
ARTIFACT_ROOT = LOAD_RUNTIME / 'artifacts'
EMAIL_FILE_PATH = LOAD_RUNTIME / 'mail'
ROOT_URLCONF = 'config.load_urls'
MIDDLEWARE = ['lab.load_review.LoadBoundaryMiddleware', *MIDDLEWARE]

# Keep the load switch independent, including when normal portal pooling is enabled.
DATABASES = {'default': configure_pool(DATABASES['default'], 'LAB_LOAD_DB_POOL')}
