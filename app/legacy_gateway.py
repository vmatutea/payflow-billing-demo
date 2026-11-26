import uuid


class LegacyPaymentClient:
    """Cliente heredado: acepta strings sin validar y devuelve dict ambiguo."""

    def charge_card(self, customer_id: str, amount_cents: int, currency: str) -> dict:
        if amount_cents <= 0:
            return {"ok": False, "error": "invalid_amount"}
        return {
            "ok": True,
            "tx_id": f"legacy_{uuid.uuid4().hex[:8]}",
            "customer": customer_id,
            "amount": amount_cents,
            "currency": currency.upper(),
        }

