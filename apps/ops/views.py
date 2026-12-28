from rest_framework.response import Response

from apps.catalog.serializers import MerchantQrResponseSerializer
from apps.common.views import AdminAPIView
from config.container import admin_operations, merchant_qr_operations

from .serializers import (
    AdminMerchantResponseSerializer,
    AdminPayoutDecisionResponseSerializer,
    AdminPayoutResponseSerializer,
    AdminSuspendedResponseSerializer,
    AdminTicketOrderDecisionResponseSerializer,
    AdminTicketOrderResponseSerializer,
    PayoutDecisionRequestSerializer,
    TicketOrderDecisionRequestSerializer,
)


def _history(request) -> bool:
    return request.query_params.get("history") == "1"


class AdminSessionView(AdminAPIView):
    """La PWA l'appelle pour savoir si l'espace existe pour ce compte (sinon : 404)."""

    def get(self, request):
        return Response({"ok": True})


class AdminTicketOrdersView(AdminAPIView):
    def get(self, request):
        rows = admin_operations().ticket_orders(history=_history(request))
        return Response(AdminTicketOrderResponseSerializer(rows, many=True).data)


class AdminTicketOrderDecisionView(AdminAPIView):
    def post(self, request, order_id):
        req = TicketOrderDecisionRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        ops = admin_operations()
        if req.validated_data["decision"] == "validated":
            row = ops.validate_ticket_order(request.user.id, order_id)
        else:
            row = ops.refuse_ticket_order(request.user.id, order_id)
        return Response(AdminTicketOrderDecisionResponseSerializer(row).data)


class AdminPayoutsView(AdminAPIView):
    def get(self, request):
        return Response(AdminPayoutResponseSerializer(admin_operations().payouts(history=_history(request)), many=True).data)


class AdminPayoutDecisionView(AdminAPIView):
    def post(self, request, entry_id):
        req = PayoutDecisionRequestSerializer(data=request.data)
        req.is_valid(raise_exception=True)
        d, ops = req.validated_data, admin_operations()
        if d["decision"] == "paid":
            row = ops.mark_payout_paid(request.user.id, entry_id, d["note"])
        else:
            row = ops.refuse_payout(request.user.id, entry_id, d["note"])
        return Response(AdminPayoutDecisionResponseSerializer(row).data)


class AdminMerchantsView(AdminAPIView):
    def get(self, request):
        return Response(AdminMerchantResponseSerializer(admin_operations().merchants(), many=True).data)


class AdminMerchantQrView(AdminAPIView):
    def get(self, request, merchant_id):
        return Response(MerchantQrResponseSerializer(merchant_qr_operations().signed(merchant_id)).data)


class AdminSuspendedView(AdminAPIView):
    def get(self, request, merchant_id):
        return Response(AdminSuspendedResponseSerializer(admin_operations().suspended(merchant_id), many=True).data)
