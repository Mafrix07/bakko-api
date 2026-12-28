from rest_framework.response import Response

from apps.common.pagination import PageRequest
from apps.common.views import ClientAPIView
from config.container import client_wallet_operations

from .serializers import CelebratedRequestSerializer, NoticeResponseSerializer, WalletResponseSerializer


class WalletView(ClientAPIView):
    def get(self, request):
        page = PageRequest.from_query(request.query_params)
        return Response(WalletResponseSerializer(client_wallet_operations().overview(request.user.id, page)).data)


class CelebratedView(ClientAPIView):
    def post(self, request):
        req = CelebratedRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        client_wallet_operations().mark_celebrated(request.user.id, req.validated_data["ids"])
        return Response(status=204)


class NoticesView(ClientAPIView):
    def get(self, request):
        return Response(NoticeResponseSerializer(client_wallet_operations().notices(request.user.id), many=True).data)

    def post(self, request):
        """Tout marquer comme lu."""
        client_wallet_operations().read_all(request.user.id)
        return Response(status=204)
