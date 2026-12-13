from fastapi.testclient import TestClient

from app.api import app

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
