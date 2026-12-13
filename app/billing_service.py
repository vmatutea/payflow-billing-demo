from __future__ import annotations

from app.payment_gateway import PaymentGatewayClient, PaymentRequest


class BillingService:
    def __init__(self, gateway: PaymentGatewayClient | None = None) -> None:
        self.gateway = gateway or PaymentGatewayClient()

    def process_invoice(self, customer_id: str, amount_cents: int, currency: str = "EUR") -> dict:
        try:
            request = PaymentRequest(customer_id=customer_id, amount_cents=amount_cents, currency=currency)
        except ValueError as exc:
            raise ValueError(f"Payment failed: {exc}") from exc
        receipt = self.gateway.charge(request)
        return {
            "invoice_status": "paid",
            "transaction_id": receipt.transaction_id,
            "charged_amount": receipt.amount_cents,
            "currency": receipt.currency,
        }
