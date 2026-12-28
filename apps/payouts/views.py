from rest_framework.response import Response

from apps.common.throttles import PayoutRequestThrottle
from apps.common.views import ClientAPIView
from config.container import client_payout_operations

from .serializers import PayoutClientResponseSerializer, PayoutRequestSerializer
from .services.strategies import PayoutRequest


class PayoutRequestView(ClientAPIView):
    throttle_classes = [PayoutRequestThrottle]

    def post(self, request):
        req = PayoutRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        receipt = client_payout_operations().request(request.user.id, PayoutRequest(**req.validated_data))
        return Response(PayoutClientResponseSerializer(receipt.entry).data, status=201 if receipt.created else 200)
