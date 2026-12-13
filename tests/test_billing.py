import threading
import time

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


# Idempotency

class CountingGateway:
    def __init__(self, delay: float = 0.0):
        self.charges = []
        self.delay = delay

    def charge(self, request):
        if self.delay:
            time.sleep(self.delay)
        self.charges.append(request)
        return PaymentReceipt(
            transaction_id=f"tx_{len(self.charges)}",
            amount_cents=request.amount_cents,
            currency=request.currency.upper(),
        )


def test_idempotent_retry_returns_cached_response_and_charges_once():
    gateway = CountingGateway()
    service = BillingService(gateway=gateway)
    first = service.process_invoice("cus_123", 2500, "EUR", idempotency_key="key-1")
    second = service.process_invoice("cus_123", 2500, "EUR", idempotency_key="key-1")
    assert second == first
    assert second["transaction_id"] == first["transaction_id"]
    assert len(gateway.charges) == 1


def test_idempotency_with_default_gateway_returns_same_transaction_id():
    service = BillingService()
    first = service.process_invoice("cus_123", 2500, idempotency_key="key-1")
    second = service.process_invoice("cus_123", 2500, idempotency_key="key-1")
    assert second["transaction_id"] == first["transaction_id"]


def test_idempotency_key_matches_currency_case_insensitively():
    gateway = CountingGateway()
    service = BillingService(gateway=gateway)
    first = service.process_invoice("cus_123", 2500, "eur", idempotency_key="key-1")
    second = service.process_invoice("cus_123", 2500, "EUR", idempotency_key="key-1")
    assert second == first
    assert len(gateway.charges) == 1


def test_different_idempotency_keys_charge_separately():
    gateway = CountingGateway()
    service = BillingService(gateway=gateway)
    first = service.process_invoice("cus_123", 2500, idempotency_key="key-1")
    second = service.process_invoice("cus_123", 2500, idempotency_key="key-2")
    assert first["transaction_id"] != second["transaction_id"]
    assert len(gateway.charges) == 2


@pytest.mark.parametrize("key", [None, ""])
def test_missing_or_empty_idempotency_key_charges_every_time(key):
    gateway = CountingGateway()
    service = BillingService(gateway=gateway)
    service.process_invoice("cus_123", 2500, idempotency_key=key)
    service.process_invoice("cus_123", 2500, idempotency_key=key)
    assert len(gateway.charges) == 2


@pytest.mark.parametrize(
    "customer_id, amount_cents, currency",
    [
        ("cus_other", 2500, "EUR"),
        ("cus_123", 9999, "EUR"),
        ("cus_123", 2500, "USD"),
    ],
)
def test_idempotency_key_reused_with_different_params_raises_conflict(customer_id, amount_cents, currency):
    gateway = CountingGateway()
    service = BillingService(gateway=gateway)
    original = service.process_invoice("cus_123", 2500, "EUR", idempotency_key="key-1")
    with pytest.raises(ValueError, match="^Idempotency key conflict$"):
        service.process_invoice(customer_id, amount_cents, currency, idempotency_key="key-1")
    assert len(gateway.charges) == 1
    # The original response is still served after a conflict.
    assert service.process_invoice("cus_123", 2500, "EUR", idempotency_key="key-1") == original


def test_failed_validation_is_not_cached():
    gateway = CountingGateway()
    service = BillingService(gateway=gateway)
    with pytest.raises(ValueError, match="^Payment failed: invalid_amount$"):
        service.process_invoice("cus_123", 0, "EUR", idempotency_key="key-1")
    response = service.process_invoice("cus_123", 2500, "EUR", idempotency_key="key-1")
    assert response["charged_amount"] == 2500
    assert len(gateway.charges) == 1


def test_mutating_returned_response_does_not_change_cache():
    service = BillingService(gateway=CountingGateway())
    first = service.process_invoice("cus_123", 2500, idempotency_key="key-1")
    first["invoice_status"] = "tampered"
    second = service.process_invoice("cus_123", 2500, idempotency_key="key-1")
    assert second["invoice_status"] == "paid"


def test_concurrent_retries_with_same_key_charge_once():
    gateway = CountingGateway(delay=0.05)
    service = BillingService(gateway=gateway)
    barrier = threading.Barrier(8)
    results = []

    def worker():
        barrier.wait()
        results.append(service.process_invoice("cus_123", 2500, idempotency_key="key-1"))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(gateway.charges) == 1
    assert len(results) == 8
    assert {result["transaction_id"] for result in results} == {"tx_1"}
