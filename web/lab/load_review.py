from django.conf import settings
from django.http import HttpResponse


class LoadBoundaryMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.META.get('REMOTE_ADDR') != '127.0.0.1' or request.method not in {'GET', 'HEAD'}:
            return HttpResponse('Load-review HTTP is local and read-only.', status=403)
        request.get_host()
        response = self.get_response(request)
        response['X-HVL-Load-Run'] = settings.LOAD_RUN
        response['X-HVL-Load-User'] = str(request.user.pk) if getattr(request, 'user', None) and request.user.is_authenticated else ''
        return response
