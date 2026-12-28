from django.urls import path

from .views import (
    AdminMerchantQrView,
    AdminMerchantsView,
    AdminPayoutDecisionView,
    AdminPayoutsView,
    AdminSessionView,
    AdminSuspendedView,
    AdminTicketOrderDecisionView,
    AdminTicketOrdersView,
)

admin_patterns = [
    path("session", AdminSessionView.as_view()),
    path("ticket-orders", AdminTicketOrdersView.as_view()),
    path("ticket-orders/<uuid:order_id>/decision", AdminTicketOrderDecisionView.as_view()),
    path("payouts", AdminPayoutsView.as_view()),
    path("payouts/<uuid:entry_id>/decision", AdminPayoutDecisionView.as_view()),
    path("merchants", AdminMerchantsView.as_view()),
    path("merchants/<slug:merchant_id>/qr", AdminMerchantQrView.as_view()),
    path("merchants/<slug:merchant_id>/suspended", AdminSuspendedView.as_view()),
]
