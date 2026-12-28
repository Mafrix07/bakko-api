from django.urls import path

from .views import (
    MerchantOrderAdvanceView,
    MerchantOrderCancelView,
    MerchantOrderListView,
    OrderCancelView,
    OrderListCreateView,
)

client_patterns = [
    path("orders", OrderListCreateView.as_view()),
    path("orders/<uuid:order_id>/cancel", OrderCancelView.as_view()),
]

merchant_patterns = [
    path("orders", MerchantOrderListView.as_view()),
    path("orders/<uuid:order_id>/advance", MerchantOrderAdvanceView.as_view()),
    path("orders/<uuid:order_id>/cancel", MerchantOrderCancelView.as_view()),
]
