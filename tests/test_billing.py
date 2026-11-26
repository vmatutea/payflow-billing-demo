import pytest
from app.billing_service import BillingService


def test_process_invoice_success():
    service = BillingService()
    response = service.process_invoice("cus_123", 2500, "eur")
    assert response["invoice_status"] == "paid"
    assert response["charged_amount"] == 2500
    assert response["currency"] == "EUR"
    assert response["transaction_id"].startswith("legacy_")


def test_process_invoice_invalid_amount():
    service = BillingService()
    with pytest.raises(ValueError, match="Payment failed"):
        service.process_invoice("cus_123", 0, "EUR")

