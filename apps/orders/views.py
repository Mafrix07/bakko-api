from rest_framework.response import Response

from apps.common.views import ClientAPIView, MerchantAPIView
from config.container import client_order_operations, merchant_order_operations

from .serializers import OrderClientResponseSerializer, OrderMerchantResponseSerializer, OrderPlaceRequestSerializer
from .services.operations import OrderRequest


class OrderListCreateView(ClientAPIView):
    def get(self, request):
        return Response(OrderClientResponseSerializer(client_order_operations().mine(request.user.id), many=True).data)

    def post(self, request):
        req = OrderPlaceRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        order = client_order_operations().place(request.user.id, request.user.phone, OrderRequest(**req.validated_data))
        return Response(OrderClientResponseSerializer(order).data, status=201)


class OrderCancelView(ClientAPIView):
    def post(self, request, order_id):
        return Response(OrderClientResponseSerializer(client_order_operations().cancel(request.user.id, order_id)).data)


class MerchantOrderListView(MerchantAPIView):
    def get(self, request):
        return Response(OrderMerchantResponseSerializer(merchant_order_operations().recent(request.merchant_id), many=True).data)


class MerchantOrderAdvanceView(MerchantAPIView):
    def post(self, request, order_id):
        row = merchant_order_operations().advance(request.merchant_id, order_id)
        return Response(OrderMerchantResponseSerializer(row).data)


class MerchantOrderCancelView(MerchantAPIView):
    def post(self, request, order_id):
        row = merchant_order_operations().cancel(request.merchant_id, order_id)
        return Response(OrderMerchantResponseSerializer(row).data)
