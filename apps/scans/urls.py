from django.urls import path

from .views import MerchantScanDecisionView, MerchantScanListView, ScanSubmitView

client_patterns = [path("scans", ScanSubmitView.as_view())]

merchant_patterns = [
    path("scans", MerchantScanListView.as_view()),
    path("scans/<uuid:scan_id>/decision", MerchantScanDecisionView.as_view()),
]
