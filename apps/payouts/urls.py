from django.urls import path

from .views import PayoutRequestView

client_patterns = [path("payouts", PayoutRequestView.as_view())]
