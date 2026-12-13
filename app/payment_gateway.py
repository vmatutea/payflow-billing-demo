from __future__ import annotations

import uuid
from dataclasses import dataclass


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
