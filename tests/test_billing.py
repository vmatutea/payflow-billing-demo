import pytest

from app.billing_service import BillingService
from app.payment_gateway import PaymentGatewayClient, PaymentReceipt, PaymentRequest


# PaymentRequest validation

def test_payment_request_valid():
    request = PaymentRequest(customer_id="cus_123", amount_cents=100, currency="eur")
    assert request.amount_cents == 100
    assert request.currency == "eur"


@pytest.mark.parametrize("amount", [0, -1, -2500])
def test_payment_request_rejects_non_positive_amount(amount):
    with pytest.raises(ValueError, match="invalid_amount"):
        PaymentRequest(customer_id="cus_123", amount_cents=amount, currency="EUR")


@pytest.mark.parametrize("currency", ["", "   "])
def test_payment_request_rejects_empty_currency(currency):
    with pytest.raises(ValueError, match="invalid_currency"):
        PaymentRequest(customer_id="cus_123", amount_cents=100, currency=currency)


# PaymentGatewayClient

def test_gateway_charge_returns_receipt():
    receipt = PaymentGatewayClient().charge(
        PaymentRequest(customer_id="cus_123", amount_cents=2500, currency="eur")
    )
    assert isinstance(receipt, PaymentReceipt)
    assert receipt.amount_cents == 2500
    assert receipt.currency == "EUR"
    assert receipt.transaction_id.startswith("pay_")
    assert len(receipt.transaction_id) == len("pay_") + 8


def test_gateway_charge_generates_unique_transaction_ids():
    client = PaymentGatewayClient()
    request = PaymentRequest(customer_id="cus_123", amount_cents=100, currency="EUR")
    assert client.charge(request).transaction_id != client.charge(request).transaction_id


# BillingService

def test_process_invoice_success():
    service = BillingService()
    response = service.process_invoice("cus_123", 2500, "eur")
    assert set(response) == {"invoice_status", "transaction_id", "charged_amount", "currency"}
    assert response["invoice_status"] == "paid"
    assert response["charged_amount"] == 2500
    assert response["currency"] == "EUR"
    assert response["transaction_id"].startswith("pay_")


def test_process_invoice_default_currency():
    response = BillingService().process_invoice("cus_123", 100)
    assert response["currency"] == "EUR"


def test_process_invoice_invalid_amount():
    service = BillingService()
    with pytest.raises(ValueError, match="^Payment failed: invalid_amount$"):
        service.process_invoice("cus_123", 0, "EUR")


def test_process_invoice_invalid_currency():
    service = BillingService()
    with pytest.raises(ValueError, match="^Payment failed: invalid_currency$"):
        service.process_invoice("cus_123", 2500, "")


def test_process_invoice_uses_injected_gateway():
    class FakeGateway:
        def __init__(self):
            self.requests = []

        def charge(self, request):
            self.requests.append(request)
            return PaymentReceipt(transaction_id="fake_tx", amount_cents=request.amount_cents, currency="USD")

    gateway = FakeGateway()
    response = BillingService(gateway=gateway).process_invoice("cus_42", 999, "usd")
    assert response == {
        "invoice_status": "paid",
        "transaction_id": "fake_tx",
        "charged_amount": 999,
        "currency": "USD",
    }
    assert gateway.requests == [PaymentRequest(customer_id="cus_42", amount_cents=999, currency="usd")]


def test_process_invoice_does_not_call_gateway_on_validation_error():
    class FailingGateway:
        def charge(self, request):
            raise AssertionError("gateway must not be called")

    with pytest.raises(ValueError, match="Payment failed"):
        BillingService(gateway=FailingGateway()).process_invoice("cus_123", -5, "EUR")
