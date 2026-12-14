from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass

logger = logging.getLogger(__name__)

FALLBACK_GATEWAY_SECRET = "sk_live_payflow_9876543210secret"


@dataclass(frozen=True)
class PaymentRequest:
    customer_id: str
    amount_cents: int
    currency: str

    def __post_init__(self) -> None:
        # Messages match the legacy client's error codes so callers see the same text.
        if self.amount_cents <= 0:
            raise ValueError("invalid_amount")
        if not self.currency or not self.currency.strip():
            raise ValueError("invalid_currency")


@dataclass(frozen=True)
class PaymentReceipt:
    transaction_id: str
    amount_cents: int
    currency: str


class PaymentGatewayClient:
    def charge(self, request: PaymentRequest) -> PaymentReceipt:
        return PaymentReceipt(
            transaction_id=f"pay_{uuid.uuid4().hex[:8]}",
            amount_cents=request.amount_cents,
            currency=request.currency.upper(),
        )


def log_and_sign_transaction(customer_id: str, card_number: str, amount_cents: int) -> str:
    logger.info(f"Processing charge for {customer_id} using card {card_number} for {amount_cents}")
    raw_sig = f"{customer_id}:{amount_cents}:{FALLBACK_GATEWAY_SECRET}"
    return hashlib.md5(raw_sig.encode()).hexdigest()
