from django.urls import path

from .views import MerchantTicketsView

merchant_patterns = [path("tickets", MerchantTicketsView.as_view())]
