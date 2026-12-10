"""Phone opt-in boundary retains real Django session/CSRF/project authorization."""
from django.conf import settings
from django.test import Client, TestCase, override_settings

from .models import Membership, Project, Role, User
from .phone_review import private_ipv4


@override_settings(PHONE_HOST='10.0.0.176', PHONE_CLIENT='10.0.0.100', ALLOWED_HOSTS=['10.0.0.176'],
    ROOT_URLCONF='config.phone_urls',
    MIDDLEWARE=['lab.phone_review.PhoneBoundaryMiddleware', *settings.MIDDLEWARE],
    SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
    CSRF_TRUSTED_ORIGINS=['https://10.0.0.176:8443'])
class PhoneReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.project = Project.objects.create(name='Phone review')
        cls.other = Project.objects.create(name='Hidden foreign project')
        cls.users = {}
        for role in Role.values:
            user = User.objects.create_user(username=role+'@phone.test', email=role+'@phone.test', password='PhoneReview-Only-98765!')
            Membership.objects.create(user=user, project=cls.project, role=role)
            cls.users[role] = user

    def setUp(self):
        self.headers = {'HTTP_HOST': '10.0.0.176:8443', 'REMOTE_ADDR': '10.0.0.100'}
        self.client = Client(enforce_csrf_checks=True, **self.headers)

    def test_only_explicit_private_ipv4_configuration(self):
        self.assertEqual(private_ipv4('10.0.0.100'), '10.0.0.100')
        for host in ('0.0.0.0', '127.0.0.1', '8.8.8.8', '::1', '169.254.1.1', 'host.local'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                private_ipv4(host)

    def test_source_host_tls_and_forwarded_headers_cannot_bypass(self):
        self.assertEqual(self.client.get('/login/', secure=True).status_code, 200)
        self.assertEqual(self.client.get('/login/', HTTP_X_FORWARDED_PROTO='https').status_code, 403)
        self.assertEqual(self.client.get('/login/', secure=True, REMOTE_ADDR='10.0.0.101').status_code, 403)
        self.assertEqual(self.client.get('/login/', secure=True, HTTP_HOST='10.0.0.176:1234').status_code, 403)
        self.assertEqual(self.client.get('/login/', secure=True, HTTP_HOST='foreign.example').status_code, 400)

    def test_management_and_mutation_api_routes_unavailable_even_to_admin(self):
        self.client.force_login(self.users[Role.ADMIN])
        paths = [f'/projects/{self.project.pk}/agents/', f'/projects/{self.project.pk}/invite/',
            f'/api/v1/projects/{self.project.pk}/agents', f'/api/v1/projects/{self.project.pk}/principals',
            '/api/v1/agents/11111111-1111-1111-1111-111111111111/heartbeat', '/recovery/']
        for path in paths:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path, secure=True).status_code, 403)

    def test_canonical_redirect_does_not_open_management_or_replay_posts(self):
        response = self.client.get('/login?next=%2F', secure=True)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], '/login/?next=%2F')
        self.assertEqual(self.client.head('/login', secure=True).status_code, 301)
        self.assertEqual(self.client.post('/login', {}, secure=True).status_code, 403)
        self.assertEqual(self.client.get('/recovery', secure=True).status_code, 403)
        self.assertEqual(self.client.get(f'/projects/{self.project.pk}/agents', secure=True).status_code, 403)

    def test_secure_cookies_login_and_csrf_are_enforced(self):
        response = self.client.get('/login/', secure=True)
        self.assertTrue(response.cookies['csrftoken']['secure'])
        login = {'username': self.users[Role.OPERATOR].username, 'password': 'PhoneReview-Only-98765!'}
        self.assertEqual(self.client.post('/login/', login, secure=True).status_code, 403)
        token = self.client.cookies['csrftoken'].value
        response = self.client.post('/login/', {**login, 'csrfmiddlewaretoken': token}, secure=True,
            HTTP_ORIGIN='https://10.0.0.176:8443')
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.cookies['sessionid']['secure'])
        self.assertTrue(response.cookies['sessionid']['httponly'])
        token = self.client.cookies['csrftoken'].value
        self.assertEqual(self.client.post('/logout/', {'csrfmiddlewaretoken': token}, secure=True,
            HTTP_ORIGIN='https://untrusted.example').status_code, 403)

    def test_four_roles_foreign_scope_and_viewer_submit(self):
        for role, user in self.users.items():
            self.client.force_login(user)
            with self.subTest(role=role):
                self.assertEqual(self.client.get(f'/projects/{self.project.pk}/view/overview/', secure=True).status_code, 200)
                self.assertEqual(self.client.get(f'/projects/{self.other.pk}/', secure=True).status_code, 404)
        self.client.force_login(self.users[Role.VIEWER])
        self.client.get('/login/', secure=True)
        token = self.client.cookies['csrftoken'].value
        response = self.client.post(f'/projects/{self.project.pk}/queue/', {'csrfmiddlewaretoken': token}, secure=True,
                                   HTTP_ORIGIN='https://10.0.0.176:8443')
        self.assertEqual(response.status_code, 403)
