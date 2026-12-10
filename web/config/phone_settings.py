"""Separate, explicit short-lived HTTPS phone review; not public deployment."""
from .settings import *  # noqa: F403
from lab.phone_review import private_ipv4

if os.environ.get('LAB_PHONE_REVIEW') != '1':
    raise ImproperlyConfigured('Phone review must be explicitly enabled.')
PHONE_HOST = private_ipv4(os.environ['LAB_PHONE_HOST'])
PHONE_CLIENT = private_ipv4(os.environ['LAB_PHONE_CLIENT'])
ALLOWED_HOSTS = [PHONE_HOST, '127.0.0.1']
CSRF_TRUSTED_ORIGINS = [f'https://{host}:8443' for host in ALLOWED_HOSTS]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = 'hvl_phone_session'
CSRF_COOKIE_NAME = 'hvl_phone_csrf'
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = None
USE_X_FORWARDED_HOST = False
SESSION_COOKIE_AGE = 1800
NATIVE_STORAGE_DISPATCH = False
NATIVE_NETWORK_DISPATCH = False
ROOT_URLCONF = 'config.phone_urls'
MIDDLEWARE = ['lab.phone_review.PhoneBoundaryMiddleware', *MIDDLEWARE]
