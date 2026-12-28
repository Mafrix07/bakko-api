from rest_framework.response import Response

from apps.common.pagination import PageRequest
from apps.common.throttles import ScanSubmitThrottle
from apps.common.views import ClientAPIView, MerchantAPIView
from config.container import client_scan_operations, merchant_scan_operations

from .serializers import (
    ScanClientResponseSerializer,
    ScanDecisionRequestSerializer,
    ScanMerchantPageResponseSerializer,
    ScanMerchantResponseSerializer,
    ScanSubmitRequestSerializer,
)
from .services.client import ScanSubmission


class ScanSubmitView(ClientAPIView):
    throttle_classes = [ScanSubmitThrottle]

    def post(self, request):
        req = ScanSubmitRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        receipt = client_scan_operations().submit(request.user.id, request.user.phone, ScanSubmission(**req.validated_data))
        return Response(ScanClientResponseSerializer(receipt.entry).data, status=201 if receipt.created else 200)


class MerchantScanListView(MerchantAPIView):
    def get(self, request):
        page = merchant_scan_operations().recent(request.merchant_id, PageRequest.from_query(request.query_params))
        return Response(ScanMerchantPageResponseSerializer({"results": page.rows, "next_cursor": page.next_cursor}).data)


class MerchantScanDecisionView(MerchantAPIView):
    def post(self, request, scan_id):
        req = ScanDecisionRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        row = merchant_scan_operations().decide(request.merchant_id, request.user.id, scan_id, req.validated_data["accept"])
        return Response(ScanMerchantResponseSerializer(row).data)
