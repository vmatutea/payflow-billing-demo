from __future__ import annotations
from app.legacy_gateway import LegacyPaymentClient


class BillingService:
    def __init__(self, gateway: LegacyPaymentClient | None = None) -> None:
        self.gateway = gateway or LegacyPaymentClient()

    def process_invoice(self, customer_id: str, amount_cents: int, currency: str = "EUR") -> dict:
        result = self.gateway.charge_card(customer_id=customer_id, amount_cents=amount_cents, currency=currency)
        if not result.get("ok"):
            raise ValueError(f"Payment failed: {result.get('error')}")
        return {
            "invoice_status": "paid",
            "transaction_id": result["tx_id"],
            "charged_amount": result["amount"],
            "currency": result["currency"],
        }

