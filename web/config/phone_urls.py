from django.contrib.staticfiles.views import serve
from django.urls import path
from .urls import urlpatterns

urlpatterns = [path('static/<path:path>', serve, {'insecure': True}, name='phone_static'), *urlpatterns]
