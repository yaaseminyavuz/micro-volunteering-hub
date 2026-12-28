"""Güvenlik başlığı ve veritabanı hataları için ara katmanlar."""
import logging

from django.db import DatabaseError
from django.http import HttpResponse
from django.template.loader import render_to_string

logger = logging.getLogger("hub")


class ContentSecurityPolicyMiddleware:
    """XSS'e karşı ikinci savunma hattı: yalnızca kendi sunucumuzdaki script'ler çalışır."""

    POLICY = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; "
        "form-action 'self'; frame-ancestors 'none'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Content-Security-Policy", self.POLICY)
        return response


class DatabaseErrorMiddleware:
    """Görünümlerde yakalanmayan veritabanı hatasını loglar ve anlaşılır bir sayfa döndürür."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, DatabaseError):
            return None
        logger.error("Veritabanı hatası: %s %s", request.method, request.path, exc_info=exception)
        # request verilmez: hata sayfası veritabanına hiç dokunmadan üretilir.
        return HttpResponse(render_to_string("503.html"), status=503)
