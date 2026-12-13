import pytest
from fastapi.testclient import TestClient

from app import api
from app.api import app
from app.billing_service import BillingService
from app.payment_gateway import PaymentReceipt

client = TestClient(app)


def test_create_invoice_success():
    response = client.post("/invoices", json={"customer_id": "cus_123", "amount_cents": 2500, "currency": "eur"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"invoice_status", "transaction_id", "charged_amount", "currency"}
    assert body["invoice_status"] == "paid"
    assert body["charged_amount"] == 2500
    assert body["currency"] == "EUR"
    assert body["transaction_id"].startswith("pay_")


def test_create_invoice_default_currency():
    response = client.post("/invoices", json={"customer_id": "cus_123", "amount_cents": 100})
    assert response.status_code == 200
    assert response.json()["currency"] == "EUR"


def test_create_invoice_invalid_amount():
    response = client.post("/invoices", json={"customer_id": "cus_123", "amount_cents": 0, "currency": "EUR"})
    assert response.status_code == 400
    assert response.json() == {"detail": "Payment failed: invalid_amount"}


def test_create_invoice_invalid_currency():
    response = client.post("/invoices", json={"customer_id": "cus_123", "amount_cents": 2500, "currency": ""})
    assert response.status_code == 400
    assert response.json() == {"detail": "Payment failed: invalid_currency"}


# Idempotency

class CountingGateway:
    def __init__(self):
        self.charges = []

    def charge(self, request):
        self.charges.append(request)
        return PaymentReceipt(
            transaction_id=f"tx_{len(self.charges)}",
            amount_cents=request.amount_cents,
            currency=request.currency.upper(),
        )


@pytest.fixture
def gateway(monkeypatch):
    counting_gateway = CountingGateway()
    monkeypatch.setattr(api, "billing_service", BillingService(gateway=counting_gateway))
    return counting_gateway


def test_duplicate_request_with_idempotency_key_returns_same_response(gateway):
    payload = {"customer_id": "cus_123", "amount_cents": 2500, "currency": "EUR", "idempotency_key": "key-1"}
    first = client.post("/invoices", json=payload)
    second = client.post("/invoices", json=payload)
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json() == first.json()
    assert second.json()["transaction_id"] == first.json()["transaction_id"]
    assert len(gateway.charges) == 1


def test_duplicate_request_with_real_gateway_returns_same_transaction_id(monkeypatch):
    monkeypatch.setattr(api, "billing_service", BillingService())
    payload = {"customer_id": "cus_123", "amount_cents": 2500, "idempotency_key": "key-1"}
    first = client.post("/invoices", json=payload)
    second = client.post("/invoices", json=payload)
    assert first.json()["transaction_id"].startswith("pay_")
    assert second.json()["transaction_id"] == first.json()["transaction_id"]


def test_requests_without_idempotency_key_charge_every_time(gateway):
    payload = {"customer_id": "cus_123", "amount_cents": 2500}
    first = client.post("/invoices", json=payload)
    second = client.post("/invoices", json=payload)
    assert first.json()["transaction_id"] != second.json()["transaction_id"]
    assert len(gateway.charges) == 2


def test_idempotency_key_reused_with_different_params_returns_400(gateway):
    client.post("/invoices", json={"customer_id": "cus_123", "amount_cents": 2500, "idempotency_key": "key-1"})
    response = client.post("/invoices", json={"customer_id": "cus_123", "amount_cents": 9999, "idempotency_key": "key-1"})
    assert response.status_code == 400
    assert response.json() == {"detail": "Idempotency key conflict"}
    assert len(gateway.charges) == 1
