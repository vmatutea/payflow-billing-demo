# payflow-billing-demo

A small Python demo of a billing service that charges customer invoices through a payment gateway. It shows a migration from an untyped legacy payment client to a typed, validated one.

The payment gateway is simulated. No network calls are made and no money moves; each charge returns a randomly generated transaction ID.

## Project structure

```
app/
  billing_service.py   BillingService: processes invoices through a payment gateway
  payment_gateway.py   PaymentRequest, PaymentReceipt and PaymentGatewayClient (current client)
  legacy_gateway.py    LegacyPaymentClient (old client, kept for the migration audit)
tests/
  test_billing.py      Tests for the gateway models, client and billing service
pytest.ini             Puts the repository root on the import path for pytest
```

## How it works

A caller asks `BillingService` to process an invoice. The service turns the input into a `PaymentRequest`, which validates it. It then charges the request through the gateway and turns the resulting `PaymentReceipt` into a plain dictionary.

```mermaid
flowchart LR
    caller(["Caller"])
    result[/"Invoice result (dict)<br/>invoice_status, transaction_id,<br/>charged_amount, currency"/]
    failure[/"ValueError<br/>Payment failed: invalid_amount<br/>Payment failed: invalid_currency"/]

    subgraph app["app/"]
        billing["BillingService<br/>billing_service.py"]

        subgraph gateway["payment_gateway.py"]
            request["PaymentRequest<br/>validates amount and currency"]
            client["PaymentGatewayClient<br/>charge(request)"]
            receipt["PaymentReceipt<br/>transaction_id, amount_cents, currency"]
        end

        legacy["LegacyPaymentClient<br/>legacy_gateway.py<br/>not used, kept for audit"]
    end

    tests["tests/test_billing.py"]

    caller -->|"process_invoice()"| billing
    billing -->|"1. builds"| request
    billing -.->|"input rejected"| failure
    billing -->|"2. charge(request)"| client
    client -->|"3. returns"| receipt
    billing -->|"4. returns"| result
    tests -.->|"tests"| billing
    tests -.->|"tests"| gateway

    classDef unused stroke-dasharray: 5 5,color:#888
    class legacy unused
```

Solid arrows show the normal flow of a successful charge. Dotted arrows show the error path and what the tests cover. `LegacyPaymentClient` has a dashed border because nothing calls it anymore.

### `app/payment_gateway.py`

- `PaymentRequest(customer_id, amount_cents, currency)` is an immutable dataclass. Creating one raises `ValueError` when:
  - `amount_cents` is zero or negative (message: `invalid_amount`)
  - `currency` is empty or only whitespace (message: `invalid_currency`)
- `PaymentReceipt(transaction_id, amount_cents, currency)` is an immutable dataclass describing a successful charge.
- `PaymentGatewayClient.charge(request)` returns a `PaymentReceipt`. The transaction ID has the form `pay_` followed by 8 hexadecimal characters, and the currency is returned in upper case.

### `app/billing_service.py`

`BillingService(gateway=None)` uses a `PaymentGatewayClient` by default. You can pass any object with a compatible `charge(request)` method, for example a fake gateway in tests.

`process_invoice(customer_id, amount_cents, currency="EUR")` returns:

```python
{
    "invoice_status": "paid",
    "transaction_id": "pay_1a2b3c4d",
    "charged_amount": 2500,
    "currency": "EUR",
}
```

If the input is invalid, it raises `ValueError` with the message `Payment failed: invalid_amount` or `Payment failed: invalid_currency`, and the gateway is not called.

### `app/legacy_gateway.py`

`LegacyPaymentClient.charge_card(customer_id, amount_cents, currency)` is the client the service used before the migration. It does no input validation beyond rejecting non-positive amounts, and it reports results as a loosely structured dictionary (`ok`, `tx_id`, `amount`, `error`, and so on). Nothing in the application uses it anymore. It stays in the repository so the migration can be audited for backwards compatibility, and it will be removed later.

## Migration notes

`BillingService.process_invoice` keeps the same return keys, the same `EUR` default currency, upper-case currencies, and the same `Payment failed: invalid_amount` error. Two things changed:

- Transaction IDs now start with `pay_` instead of `legacy_`.
- An empty currency is now rejected with `Payment failed: invalid_currency`. The legacy client accepted it.

## Usage

```python
from app.billing_service import BillingService

service = BillingService()
result = service.process_invoice("cus_123", 2500, "eur")
print(result["transaction_id"], result["charged_amount"], result["currency"])
```

## Running the tests

Requires Python 3.9 or newer and pytest.

```sh
python3 -m venv .venv
.venv/bin/pip install pytest
.venv/bin/pytest
```

The tests cover request validation, the gateway receipt and transaction IDs, the billing service's return format and error messages, injecting a custom gateway, and skipping the gateway when validation fails.
