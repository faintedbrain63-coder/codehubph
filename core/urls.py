from django.urls import path

from core import views
from core import tool_views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("tools/", tool_views.tool_list, name="tools"),
    path("tools/<slug:slug>/", tool_views.tool_detail, name="tool_detail"),
    path("ads.txt", views.ads_txt, name="ads_txt"),
    path("portfolio/", views.portfolio_list, name="portfolio_list"),
    path("portfolio/images/<int:pk>/", views.portfolio_image, name="portfolio_image"),
    path("portfolio/<slug:slug>/", views.portfolio_detail, name="portfolio_detail"),
    path("contact/", views.contact, name="contact"),
    path("terms/", views.terms, name="terms"),
    path("privacy/", views.privacy, name="privacy"),
    path("license/", views.license_agreement, name="license"),
    path("legal/<slug:kind>/<slug:version>/", views.legal_document, name="legal_document"),
]
