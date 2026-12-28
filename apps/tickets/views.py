from rest_framework.response import Response

from apps.common.views import MerchantAPIView
from config.container import merchant_ticket_operations

from .serializers import TicketOrderMerchantResponseSerializer, TicketOverviewResponseSerializer, TicketPurchaseRequestSerializer


class MerchantTicketsView(MerchantAPIView):
    def get(self, request):
        return Response(TicketOverviewResponseSerializer(merchant_ticket_operations().overview(request.merchant_id)).data)

    def post(self, request):
        req = TicketPurchaseRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        d = req.validated_data
        row = merchant_ticket_operations().request(request.merchant_id, request.user.id, d["count"], d["payment"], d["payer_phone"])
        return Response(TicketOrderMerchantResponseSerializer(row).data, status=201)
