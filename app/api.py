from __future__ import annotations

from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.billing_service import BillingService

app = FastAPI()

# One shared instance, so the idempotency cache survives across requests.
billing_service = BillingService()


class InvoiceRequest(BaseModel):
    customer_id: str
    amount_cents: int
    currency: str = "EUR"
    # Optional rather than "str | None": Pydantic cannot evaluate "|" unions on Python 3.9.
    idempotency_key: Optional[str] = None


@app.post("/invoices")
def create_invoice(invoice: InvoiceRequest) -> dict:
    try:
        return billing_service.process_invoice(
            customer_id=invoice.customer_id,
            amount_cents=invoice.amount_cents,
            currency=invoice.currency,
            idempotency_key=invoice.idempotency_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
