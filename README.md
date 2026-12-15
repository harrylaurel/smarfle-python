# Smarfle Python client

The official Python client for the [Smarfle API](https://www.smarfle.com/docs/api). Read and write customers, jobs, invoices and services, and verify webhooks, for home service businesses that run on [Smarfle](https://www.smarfle.com).

It uses only the Python standard library and works on Python 3.8 and newer.

```bash
pip install smarfle
```

## Get an API key

In Smarfle, open Company Settings, then Integrations, then API, and create a key. Keys start with `smk_`. Reads and webhooks are free, and each write costs $0.003 from your usage balance.

Keep the key on your server. Pass it to the client or set the `SMARFLE_API_KEY` environment variable.

## Quick start

```python
from smarfle import Smarfle

smarfle = Smarfle()  # reads SMARFLE_API_KEY

me = smarfle.account.get()
print(me["business"]["name"])

for customer in smarfle.customers.list_all(status="active"):
    print(customer["id"], customer["first_name"], customer["email"])
```

## Customers

```python
customer = smarfle.customers.create(
    first_name="Jane",
    last_name="Rivera",
    email="jane@example.com",
    phone="+15125550100",
    address_street="1832 S Congress Ave",
    address_city="Austin",
    address_state="TX",
    address_zip="78704",
)

smarfle.customers.update(customer["id"], notes="Gate code 1234")

page = smarfle.customers.list(q="rivera", limit=50)
print(page["data"], page["has_more"], page["next_cursor"])
```

## Jobs

`jobs.request` creates a job with status `requested`, the same as an online booking. The office schedules it in Smarfle, and the API never texts or emails the customer.

```python
job = smarfle.jobs.request(
    customer_id=customer["id"],
    title="Quarterly pest control",
    preferred_date="2027-01-12",
    preferred_time="09:30",
    reference="order-1042",
)

for job in smarfle.jobs.list_all(status="scheduled", scheduled_from="2027-01-01", scheduled_to="2027-01-31"):
    print(job["id"], job["title"], job["scheduled_date"])
```

## Invoices and services

```python
unpaid = smarfle.invoices.list(status="sent")
invoice = smarfle.invoices.get("inv_id")

for service in smarfle.services.list_all(active=True):
    print(service["name"], service["price"])
```

## Webhooks

Create a webhook once and store the secret it returns. It is shown only at creation.

```python
hook = smarfle.webhooks.create(
    url="https://example.com/smarfle/webhook",
    events=["invoice.paid", "work_order.status_changed", "client.created"],
)
secret = hook["secret"]
```

Check every delivery with the raw request body, before you parse the JSON.

```python
from smarfle import verify_webhook_signature

# Flask example
@app.post("/smarfle/webhook")
def smarfle_webhook():
    raw = request.get_data()
    if not verify_webhook_signature(raw, request.headers.get("X-Webhook-Signature"), SECRET):
        return "bad signature", 401
    event = request.get_json()
    ...
    return "", 204
```

Events are `client.created`, `client.updated`, `work_order.created`, `work_order.status_changed`, `invoice.created`, `invoice.sent`, `invoice.paid`, `estimate.created`, `estimate.sent`, `estimate.accepted`, `estimate.rejected` and `estimate.converted`.

## Errors

Every failed call raises `SmarfleError` with the HTTP status, a stable code and a message.

```python
from smarfle import SmarfleError

try:
    smarfle.customers.create(first_name="Jane", email="jane@example.com")
except SmarfleError as e:
    if e.code == "conflict":
        print("Already exists:", e.existing_id)
    elif e.code == "rate_limited":
        print("Wait", e.retry_after, "seconds")
    else:
        raise
```

Codes are `unauthorized`, `forbidden`, `plan_required`, `account_inactive`, `not_found`, `invalid_request`, `conflict`, `rate_limited`, `server_error`, and `network_error` when Smarfle could not be reached.

## Options

```python
Smarfle(
    api_key="smk_...",                              # default: SMARFLE_API_KEY
    base_url="https://www.smarfle.com/api/v1",      # default
    timeout=30.0,                                   # seconds
)
```

## Links

- API guide: https://www.smarfle.com/docs/api
- OpenAPI spec: https://www.smarfle.com/api/v1/openapi.json
- JavaScript and TypeScript client: https://www.npmjs.com/package/smarfle
- Smarfle: https://www.smarfle.com

## License

MIT
