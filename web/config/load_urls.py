from django.conf import settings
from django.http import JsonResponse
from django.urls import path
from .urls import urlpatterns


def identity(request):
    return JsonResponse({'run_id': settings.LOAD_RUN, 'database': settings.DATABASES['default']['NAME'],
                         'dispatch_enabled': False, 'scenario': 'preauthenticated-read-only'})


urlpatterns = [path('__load_identity__', identity), *urlpatterns]
