"""Opt-in trusted-LAN phone boundary; default localhost settings are unchanged."""
import ipaddress
import re

from django.conf import settings
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.urls import Resolver404, resolve


def private_ipv4(value):
    address = ipaddress.IPv4Address(value)
    if not any(address in ipaddress.IPv4Network(network) for network in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError('Phone review requires explicit RFC1918 IPv4 addresses.')
    return str(address)


class PhoneBoundaryMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        authority = request.get_host()
        allowed = {f'{host}:8443' for host in (settings.PHONE_HOST, '127.0.0.1')}
        if (not request.is_secure() or authority not in allowed
                or request.META.get('REMOTE_ADDR') not in {settings.PHONE_CLIENT, settings.PHONE_HOST, '127.0.0.1'}):
            return HttpResponse('Phone session boundary rejected.', status=403)
        if request.method not in {'GET', 'HEAD', 'POST'}:
            return HttpResponse(status=405)
        names = {'home', 'login', 'logout', 'project', 'section', 'detail', 'queue', 'queue_simulator',
                 'input_upload', 'workbench', 'job_page', 'batch_page', 'cancel_job', 'phone_static'}
        try:
            name = resolve(request.path_info, urlconf=settings.ROOT_URLCONF).url_name
        except Resolver404:
            name = None
            if request.method in {'GET', 'HEAD'} and not request.path_info.endswith('/'):
                try:
                    canonical = resolve(request.path_info + '/', urlconf=settings.ROOT_URLCONF).url_name
                except Resolver404:
                    canonical = None
                if canonical in names:
                    return HttpResponsePermanentRedirect(request.get_full_path(force_append_slash=True))
        uuid = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
        read_api = re.fullmatch(rf'/api/v1/(?:outputs/{uuid}|jobs/{uuid}(?:/result|/attempts/{uuid}/result)?)', request.path_info)
        if name not in names and not (request.method in {'GET', 'HEAD'} and read_api):
            return HttpResponse('Route unavailable in the phone review.', status=403)
        return self.get_response(request)
