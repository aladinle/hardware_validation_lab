from django.conf import settings
from django.test import Client, TestCase, override_settings
from .models import User


@override_settings(LOAD_RUN='test-run', ROOT_URLCONF='config.load_urls',
    MIDDLEWARE=['lab.load_review.LoadBoundaryMiddleware', *settings.MIDDLEWARE])
class LoadBoundaryTests(TestCase):
    def setUp(self):
        self.client = Client(HTTP_HOST='127.0.0.1:8766', REMOTE_ADDR='127.0.0.1')

    def test_external_and_mutating_requests_denied(self):
        self.assertEqual(self.client.post('/login/', {}).status_code, 403)
        self.assertEqual(self.client.get('/__load_identity__', REMOTE_ADDR='10.0.0.1',
            HTTP_X_FORWARDED_FOR='127.0.0.1').status_code, 403)

    def test_identity_marker_and_anonymous_session_not_a_login(self):
        response = self.client.get('/__load_identity__')
        self.assertEqual(response.json()['run_id'], 'test-run')
        self.assertFalse(response.json()['dispatch_enabled'])
        self.assertEqual(response['X-HVL-Load-User'], '')
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_marker_distinguishes_authenticated_user(self):
        user = User.objects.create_user(username='load-fixture@unit.test', email='load-fixture@unit.test')
        self.client.force_login(user)
        response = self.client.get('/__load_identity__')
        self.assertEqual(response['X-HVL-Load-User'], str(user.pk))
