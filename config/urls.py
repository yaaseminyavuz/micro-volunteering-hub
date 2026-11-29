from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Micro-Volunteering Hub Yönetimi"
admin.site.site_title = "Micro-Volunteering Hub"
admin.site.index_title = "Yönetim Paneli"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("hub.urls")),
]

handler403 = "hub.views.error_403"
handler404 = "hub.views.error_404"
handler500 = "hub.views.error_500"
