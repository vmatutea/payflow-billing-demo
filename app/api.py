from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.billing_service import BillingService

app = FastAPI()


class InvoiceRequest(BaseModel):
    customer_id: str
    amount_cents: int
    currency: str = "EUR"


@app.post("/invoices")
def create_invoice(invoice: InvoiceRequest) -> dict:
    try:
        return BillingService().process_invoice(
            customer_id=invoice.customer_id,
            amount_cents=invoice.amount_cents,
            currency=invoice.currency,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
