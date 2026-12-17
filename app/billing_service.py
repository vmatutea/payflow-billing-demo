from __future__ import annotations

import threading

from app.payment_gateway import PaymentGatewayClient, PaymentRequest


class BillingService:
    def __init__(self, gateway: PaymentGatewayClient | None = None) -> None:
        self.gateway = gateway or PaymentGatewayClient()
        self._idempotency_cache: dict[str, tuple[tuple[str, int, str], dict]] = {}
        self._idempotency_lock = threading.Lock()

    def process_invoice(
        self,
        customer_id: str,
        amount_cents: int,
        currency: str = "EUR",
        idempotency_key: str | None = None,
    ) -> dict:
        if not idempotency_key:
            return self._charge_invoice(customer_id, amount_cents, currency)

        # Currency is compared in upper case because the gateway charges "eur" and "EUR" identically.
        params = (customer_id, amount_cents, currency.upper())
        # Held across the charge so concurrent retries with the same key cannot both reach the gateway.
        with self._idempotency_lock:
            cached = self._idempotency_cache.get(idempotency_key)
            if cached is not None:
                cached_params, cached_response = cached
                if cached_params != params:
                    raise ValueError("Idempotency key conflict")
                return dict(cached_response)

            response = self._charge_invoice(customer_id, amount_cents, currency)
            self._idempotency_cache[idempotency_key] = (params, response)
            return dict(response)

    def _charge_invoice(self, customer_id: str, amount_cents: int, currency: str) -> dict:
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
