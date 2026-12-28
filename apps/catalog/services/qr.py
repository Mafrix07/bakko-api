"""
QR signés des boutiques : bakko://scan?m=<boutique>&c=<code>&s=<signature>.

s = HMAC-SHA256(BAKKO_QR_SIGNING_KEY, "bakko-qr-v1" | boutique | code), en base64url. La clé ne
quitte jamais le serveur : l'app transmet la signature, c'est l'API qui la vérifie.
Changer la clé rend invalides tous les QR signés déjà imprimés.
"""

from __future__ import annotations

import base64
import hashlib
import hmac

from apps.common.errors import HiddenResourceError
from apps.common.sql import Row

from ..models import Merchant


class QrSigner:
    def __init__(self, key: str) -> None:
        self._key = key.encode()

    def sign(self, merchant_id: str, code: str) -> str:
        message = "\n".join(("bakko-qr-v1", merchant_id, code)).encode()
        digest = hmac.new(self._key, message, hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).decode().rstrip("=")

    def verify(self, merchant_id: str, code: str, signature: str) -> bool:
        return hmac.compare_digest(self.sign(merchant_id, code).encode(), signature.encode("utf-8", "replace"))

    def url(self, merchant_id: str, code: str) -> str:
        return f"bakko://scan?m={merchant_id}&c={code}&s={self.sign(merchant_id, code)}"


class MerchantQrOperations:
    def __init__(self, signer: QrSigner) -> None:
        self._signer = signer

    def signed(self, merchant_id: str) -> Row:
        code = Merchant.objects.filter(id=merchant_id).values_list("code", flat=True).first()
        if code is None:
            raise HiddenResourceError()
        return {"merchant_id": merchant_id, "code": code, "url": self._signer.url(merchant_id, code)}
