# payflow-billing-demo

A small Python demo of a billing service that charges customer invoices through a payment gateway. It exposes the service over HTTP with FastAPI, and it shows a migration from an untyped legacy payment client to a typed, validated one.

The payment gateway is simulated. No network calls are made and no money moves; each charge returns a randomly generated transaction ID.

## Project structure

```
app/
  api.py               FastAPI app with the POST /invoices endpoint
  billing_service.py   BillingService: processes invoices through a payment gateway
  payment_gateway.py   PaymentRequest, PaymentReceipt and PaymentGatewayClient (current client)
  legacy_gateway.py    LegacyPaymentClient (old client, kept for the migration audit)
tests/
  test_api.py          HTTP tests for POST /invoices using FastAPI's TestClient
  test_billing.py      Tests for the gateway models, client and billing service
pytest.ini             Puts the repository root on the import path for pytest
```

## How it works

An HTTP client sends an invoice to `POST /invoices`. The API passes it to `BillingService`, which turns the input into a `PaymentRequest` that validates it. The service then charges the request through the gateway and turns the resulting `PaymentReceipt` into a plain dictionary, which the API returns as JSON.

```mermaid
flowchart LR
    caller(["HTTP client"])
    ok[/"HTTP 200<br/>invoice_status, transaction_id,<br/>charged_amount, currency"/]
    bad[/"HTTP 400<br/>detail: Payment failed: invalid_amount<br/>or Payment failed: invalid_currency"/]

    subgraph app["app/"]
        api["FastAPI app<br/>api.py<br/>POST /invoices"]
        billing["BillingService<br/>billing_service.py"]

        subgraph gateway["payment_gateway.py"]
            request["PaymentRequest<br/>validates amount and currency"]
            client["PaymentGatewayClient<br/>charge(request)"]
            receipt["PaymentReceipt<br/>transaction_id, amount_cents, currency"]
        end

        legacy["LegacyPaymentClient<br/>legacy_gateway.py<br/>not used, kept for audit"]
    end

    tests["tests/<br/>test_api.py, test_billing.py"]

    caller -->|"POST /invoices"| api
    api -->|"process_invoice()"| billing
    billing -->|"1. builds"| request
    billing -->|"2. charge(request)"| client
    client -->|"3. returns"| receipt
    api -->|"result"| ok
    api -.->|"ValueError"| bad
    tests -.->|"tests"| api
    tests -.->|"tests"| billing
    tests -.->|"tests"| gateway

    classDef unused stroke-dasharray: 5 5,color:#888
    class legacy unused
```

Solid arrows show the normal flow of a successful charge. Dotted arrows show the error path and what the tests cover. `LegacyPaymentClient` has a dashed border because nothing calls it anymore.

### `app/api.py`

`app` is a FastAPI application with one endpoint.

`POST /invoices` accepts a JSON body:

| Field             | Type    | Required | Default |
| ----------------- | ------- | -------- | ------- |
| `customer_id`     | string  | yes      |         |
| `amount_cents`    | integer | yes      |         |
| `currency`        | string  | no       | `"EUR"` |
| `idempotency_key` | string  | no       | `null`  |

It calls `process_invoice(...)` on a single `BillingService` instance shared by all requests, so the idempotency cache lasts for the life of the server process. It responds with:

- **200** and the invoice result when the charge succeeds, or the original result when the request repeats an earlier `idempotency_key` with the same parameters.
- **400** and `{"detail": "Payment failed: invalid_amount"}`, `{"detail": "Payment failed: invalid_currency"}` or `{"detail": "Idempotency key conflict"}` when `BillingService` raises `ValueError`.
- **422** when the body is malformed, for example a missing `customer_id` or a non-integer `amount_cents`. FastAPI returns this before the endpoint runs.

### `app/payment_gateway.py`

- `PaymentRequest(customer_id, amount_cents, currency)` is an immutable dataclass. Creating one raises `ValueError` when:
  - `amount_cents` is zero or negative (message: `invalid_amount`)
  - `currency` is empty or only whitespace (message: `invalid_currency`)
- `PaymentReceipt(transaction_id, amount_cents, currency)` is an immutable dataclass describing a successful charge.
- `PaymentGatewayClient.charge(request)` returns a `PaymentReceipt`. The transaction ID has the form `pay_` followed by 8 hexadecimal characters, and the currency is returned in upper case.

### `app/billing_service.py`

`BillingService(gateway=None)` uses a `PaymentGatewayClient` by default. You can pass any object with a compatible `charge(request)` method, for example a fake gateway in tests.

`process_invoice(customer_id, amount_cents, currency="EUR", idempotency_key=None)` returns:

```python
{
    "invoice_status": "paid",
    "transaction_id": "pay_1a2b3c4d",
    "charged_amount": 2500,
    "currency": "EUR",
}
```

If the input is invalid, it raises `ValueError` with the message `Payment failed: invalid_amount` or `Payment failed: invalid_currency`, and the gateway is not called.

#### Idempotency keys

Pass an `idempotency_key` so that a retried request doesn't charge the customer twice:

- The first successful call with a key charges the gateway and stores the response in memory on the `BillingService` instance.
- A later call with the same key and the same `customer_id`, `amount_cents` and `currency` returns the stored response, with the same `transaction_id`, without calling the gateway again. Currency is compared without regard to case, so `"eur"` and `"EUR"` match.
- A later call with the same key but a different `customer_id`, `amount_cents` or `currency` raises `ValueError("Idempotency key conflict")`.
- Calls without a key, or with an empty key, are charged every time.
- Failed calls are not stored, so a key can be retried after a validation error.
- Calls with keys are serialized by a lock, so concurrent retries with the same key charge the gateway only once.

The cache lives in memory only. It is lost when the process restarts, it is not shared between server processes, and entries never expire.

### `app/legacy_gateway.py`

`LegacyPaymentClient.charge_card(customer_id, amount_cents, currency)` is the client the service used before the migration. It does no input validation beyond rejecting non-positive amounts, and it reports results as a loosely structured dictionary (`ok`, `tx_id`, `amount`, `error`, and so on). Nothing in the application uses it anymore. It stays in the repository so the migration can be audited for backwards compatibility, and it will be removed later.

## Migration notes

`BillingService.process_invoice` keeps the same return keys, the same `EUR` default currency, upper-case currencies, and the same `Payment failed: invalid_amount` error. Two things changed:

- Transaction IDs now start with `pay_` instead of `legacy_`.
- An empty currency is now rejected with `Payment failed: invalid_currency`. The legacy client accepted it.

## Setup

Requires Python 3.9 or newer.

```sh
python3 -m venv .venv
.venv/bin/pip install fastapi uvicorn httpx pytest
```

`httpx` is needed by FastAPI's `TestClient` in the API tests.

## Running the API

```sh
.venv/bin/uvicorn app.api:app --reload
```

The server listens on http://127.0.0.1:8000, and interactive API docs are at http://127.0.0.1:8000/docs.

```sh
curl -X POST http://127.0.0.1:8000/invoices \
  -H "Content-Type: application/json" \
  -d '{"customer_id": "cus_123", "amount_cents": 2500, "currency": "eur"}'
```

```json
{"invoice_status": "paid", "transaction_id": "pay_1a2b3c4d", "charged_amount": 2500, "currency": "EUR"}
```

## Using the service from Python

```python
from app.billing_service import BillingService

service = BillingService()
result = service.process_invoice("cus_123", 2500, "eur")
print(result["transaction_id"], result["charged_amount"], result["currency"])
```

## Running the tests

```sh
.venv/bin/pytest
```

- `tests/test_api.py` covers a successful charge (200), the default currency, an invalid amount (400), an empty currency (400), repeated requests with an idempotency key, and reusing a key with different parameters (400).
- `tests/test_billing.py` covers request validation, the gateway receipt and transaction IDs, the billing service's return format and error messages, injecting a custom gateway, skipping the gateway when validation fails, and idempotency (cached responses, key conflicts, empty keys, failed calls and concurrent retries).
