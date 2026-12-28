"""Format unique des erreurs de l'API ; rien d'interne ne sort (ni trace, ni SQL)."""

from __future__ import annotations

import logging

from django.http import Http404, JsonResponse
from rest_framework import exceptions as drf
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .errors import DomainError, HiddenResourceError

logger = logging.getLogger("bakko.api")

NOT_FOUND_BODY = {"detail": "Not found."}


def api_exception_handler(exc, context):
    if isinstance(exc, HiddenResourceError) or isinstance(exc, Http404):
        return Response(NOT_FOUND_BODY, status=404)
    if isinstance(exc, DomainError):
        return Response({"error": exc.code}, status=exc.status_code)
    if isinstance(exc, drf.ValidationError):
        fields = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        return Response({"error": "invalid_request", "fields": fields}, status=400)
    if isinstance(exc, drf.Throttled):
        return Response({"error": "rate_limited", "retry_after": exc.wait and int(exc.wait)}, status=429)
    if isinstance(exc, (drf.NotAuthenticated, drf.AuthenticationFailed)):
        return Response({"error": "not_authenticated"}, status=401)
    if isinstance(exc, drf.NotFound):
        return Response(NOT_FOUND_BODY, status=404)
    response = exception_handler(exc, context)
    if response is not None:
        return Response({"error": _code_of(exc)}, status=response.status_code, headers=_safe_headers(response))
    # Inattendu : journalisé sans données de la requête, réponse générique.
    logger.exception("unhandled_error view=%s", type(context.get("view")).__name__)
    return Response({"error": "server_error"}, status=500)


def _code_of(exc: drf.APIException) -> str:
    code = getattr(exc, "default_code", "error")
    return code if isinstance(code, str) else "error"


def _safe_headers(response: Response) -> dict[str, str]:
    return {k: v for k, v in response.items() if k.lower() in {"allow", "retry-after"}}


def not_found(request, exception=None):
    """handler404 de Django : même corps que les routes cachées refusées."""
    return JsonResponse(NOT_FOUND_BODY, status=404)


def server_error(request):
    return JsonResponse({"error": "server_error"}, status=500)


def bad_request(request, exception=None):
    return JsonResponse({"error": "invalid_request"}, status=400)
